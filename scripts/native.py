"""Compatibility probes against an isolated, credential-free Codex home."""

import json
import os
import platform
import re
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import discovery
from payload import blocks, root_toml, skill_metadata, toml
from storage import Incompatible

STARTUP_CONFIG = ("app-server", "--strict-config", "--print-startup-config")
VERSION = re.compile(r"^codex(?:-cli)?[ \t]+([0-9][0-9a-zA-Z.+-]*)[ \t]*$", re.MULTILINE)


@dataclass(frozen=True)
class Executable:
    path: Path
    method: str
    version: str

    def __str__(self):
        return f"{self.path} ({self.method}, Codex {self.version})"


@contextmanager
def isolated_home():
    with tempfile.TemporaryDirectory(prefix="codex-harness probe \u00fc-") as directory:
        root = Path(directory)
        home, project = root / "home", root / "project"
        home.mkdir()
        project.mkdir()
        yield home, project


def executable(value=None, *, home=None):
    system = platform.system()
    home = home or discovery.env_path("CODEX_HOME") or Path.home() / ".codex"
    override = value
    method = "--codex-bin"
    if override is None:
        override = os.environ.get("CODEX_HARNESS_CODEX_BIN", "").strip() or None
        method = "CODEX_HARNESS_CODEX_BIN"
    if override is None:
        candidates = discovery.automatic_paths(system, home)
    else:
        candidates = ((path, method) for path in discovery.named_paths(str(override), system))

    checked = set()
    failures = []
    with isolated_home() as (probe_home, project):
        write_sandbox_home(probe_home, None)
        for path, source in candidates:
            try:
                # Keep the invocation path for CLI launchers that resolve helpers
                # relative to their own location.
                if not path.is_file():
                    continue
                path = path.absolute()
            except (OSError, ValueError):
                continue
            if path in checked:
                continue
            checked.add(path)
            try:
                return Executable(path, source, executable_version(path, probe_home, project))
            except Incompatible as error:
                failures.append(f"{path} ({error})")

    if override is not None:
        message = f"Could not use the Codex executable selected by {method}."
    else:
        message = "No usable Codex executable found. Start Codex Desktop, install the CLI, or specify --codex-bin."
    if failures:
        message += " Checked " + ", ".join(failures[:3]) + "."
    raise Incompatible(message)


def executable_version(exe, home, project):
    result = run_codex(exe, ["--version"], home, project, timeout=5)
    version = VERSION.search(result.stdout)
    if result.returncode or version is None:
        raise Incompatible("unrecognized Codex version")
    startup = run_codex(exe, STARTUP_CONFIG, home, project, timeout=10)
    if startup.returncode:
        raise Incompatible("isolated app-server startup failed")
    return version[1]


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


def advertised_skill_paths(messages):
    """Find local skill entries in the native catalog, with or without descriptions."""
    advertised = set()
    for message in messages:
        if message.get("role") != "developer":
            continue
        for item in message.get("content") or []:
            text = item.get("text", "")
            if not isinstance(text, str):
                continue
            for catalog in re.findall(r"<skills_instructions>(.*?)</skills_instructions>", text, re.DOTALL):
                roots = {}
                section = ""
                for line in catalog.splitlines():
                    if line.startswith("### "):
                        section = line
                    if section == "### Skill roots":
                        root = re.fullmatch(r"- `(r[0-9]+)` = `(.+)`", line)
                        if root:
                            roots[root[1]] = Path(root[2])
                    elif section == "### Available skills":
                        entry = re.fullmatch(r"- (harness-[a-z0-9-]+):.*\(file: (.+)\)", line)
                        if entry:
                            path = Path(entry[2])
                            if not path.is_absolute() and path.parts and path.parts[0] in roots:
                                path = roots[path.parts[0]].joinpath(*path.parts[1:])
                            if path.is_absolute():
                                advertised.add((entry[1], path.resolve()))
    return advertised


def probe(exe, release):
    with isolated_home() as (home, project):
        (home / "config.toml").write_bytes(
            root_toml({"cli_auth_credentials_store": "file", "codex_harness_unknown_probe": "invalid"})
        )
        negative = run_codex(exe.path, STARTUP_CONFIG, home, project)
        if not negative.returncode or "codex_harness_unknown_probe" not in (negative.stdout + negative.stderr):
            raise Incompatible("The installed CLI could not prove that strict configuration rejects unknown keys.")
        write_sandbox_home(home, release)
        positive = run_codex(exe.path, STARTUP_CONFIG, home, project)
        if positive.returncode:
            raise Incompatible("The installed CLI rejected the isolated harness configuration in strict mode.")
        messages, rendered = prompt_input(exe.path, home, project)
        if release:
            expectations = []
            advertised = advertised_skill_paths(messages)
            missing_skills = set()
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
                    skill_metadata(name, body)
                    if (name, (home / path).resolve()) not in advertised:
                        missing_skills.add(path)
            absent = sorted(missing_skills | {label for label, fragment in expectations if fragment not in rendered})
            if absent:
                raise Incompatible("Codex did not discover expected isolated components: " + ", ".join(absent))
        return exe.version
