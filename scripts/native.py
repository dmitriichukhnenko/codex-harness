"""Compatibility probes against an isolated, credential-free Codex home."""

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from payload import blocks, root_toml, skill_metadata, toml
from storage import Incompatible


def executable(value=None):
    found = shutil.which(value or "codex")
    if not found:
        raise Incompatible("Codex CLI was not found. Put it on PATH or specify --codex-bin.")
    return str(Path(found).resolve())


def codex_env(home):
    # Forced to an empty file-based credential store inside the probe home.
    # Pass only OS basics, leaving out credential, service and app overrides.
    system_keys = (
        "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR",
        "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH",
        "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
        "LANG", "LC_ALL", "TERM", "SHELL",
    )
    env = {key: os.environ[key] for key in system_keys if key in os.environ}
    env["CODEX_HOME"] = str(home)
    return env


def run_codex(exe, arguments, home, cwd, env=None, timeout=30):
    try:
        return subprocess.run(
            [exe, *arguments],
            cwd=cwd,
            env=codex_env(home) if env is None else env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Incompatible(f"Codex could not complete {arguments[0]} ({type(error).__name__}).") from None


def write_sandbox_home(home, release, shared_config=None):
    blocks_by_path = blocks(release)
    config = blocks_by_path["config.toml"] + root_toml({"cli_auth_credentials_store": "file"})
    (home / "config.toml").write_bytes(config + (shared_config or b""))
    if blocks_by_path["AGENTS.md"]:
        (home / "AGENTS.md").write_bytes(blocks_by_path["AGENTS.md"])
    if release:
        for path, body in release["files"].items():
            target = home / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body.encode())


def prompt_input(exe, home, project, prompt="Codex Harness compatibility probe."):
    out = run_codex(exe, ["debug", "prompt-input", prompt], home, project)
    if out.returncode:
        raise Incompatible("The installed CLI could not render isolated prompt input. Check Codex release compatibility.")
    try:
        content = json.loads(out.stdout)
        if not isinstance(content, list):
            raise ValueError
        parts = [
            item["text"] for message in content if isinstance(message.get("content"), list)
            for item in message["content"] if isinstance(item.get("text"), str)
        ]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Incompatible("The installed CLI changed its prompt-input format.") from None
    return content, "\n".join(parts)


def probe(exe, release):
    with tempfile.TemporaryDirectory(prefix="codex-harness probe \u00fc-") as directory:
        root = Path(directory)
        home, project = root / "home", root / "project"
        home.mkdir()
        project.mkdir()
        version = run_codex(exe, ["--version"], home, project)
        match = re.search(r"\bcodex(?:-cli)?\s+([0-9][0-9a-zA-Z.+-]*)", version.stdout)
        if version.returncode or match is None:
            raise Incompatible("The installed CLI did not report a recognizable Codex version.")
        command = ["app-server", "--strict-config", "--print-startup-config"]
        (home / "config.toml").write_bytes(
            root_toml({"cli_auth_credentials_store": "file", "codex_harness_unknown_probe": "invalid"})
        )
        negative = run_codex(exe, command, home, project)
        if not negative.returncode or "codex_harness_unknown_probe" not in (negative.stdout + negative.stderr):
            raise Incompatible("The installed CLI could not prove that strict configuration rejects unknown keys.")
        write_sandbox_home(home, release)
        positive = run_codex(exe, command, home, project)
        if positive.returncode:
            raise Incompatible("The installed CLI rejected the isolated harness configuration in strict mode.")
        messages, rendered = prompt_input(exe, home, project)
        if release:
            expectations = []
            catalog = json.dumps([message.get("tools", []) for message in messages], ensure_ascii=False)
            if developer := release["config"].get("developer_instructions"):
                expectations.append(("developer_instructions", developer))
            if guidance := release["guidance"].strip():
                expectations.append(("AGENTS.md", guidance))
            for path, body in release["files"].items():
                if path.startswith("agents/"):
                    agent = toml(body.encode(), path)
                    for field in ("name", "description"):
                        if agent[field] not in catalog:
                            expectations.append((path, agent[field]))
                if path.startswith("skills/"):
                    name = Path(path).parent.name
                    expectations.append((path, skill_metadata(name, body)))
            absent = sorted({label for label, fragment in expectations if fragment not in rendered})
            if absent:
                raise Incompatible("Codex did not discover expected isolated components: " + ", ".join(absent))
        return match[1]
