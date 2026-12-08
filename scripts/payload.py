"""Build original prompt modules into a portable versioned release."""

import codecs
import json
import re
import tomllib
from pathlib import Path

from storage import COMPONENT_FILE, MODEL_FILE, Conflict, HarnessError, json_bytes

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "prompts"
MANIFEST = ROOT / "manifest.json"
CONFIG_KEYS = {"developer_instructions", "compact_prompt", "model_instructions_file"}
BEGIN = "# BEGIN Codex Harness managed block"
END = "# END Codex Harness managed block"
PROFILE_NAMES = ("minimal", "balanced", "autonomous", "experimental", "high-fidelity")
BASE_COMPONENTS = {"core", "conventions", "autonomous", "fidelity", "compaction", "model-replacement"}


def text(path):
    return path.read_text(encoding="utf-8").strip() + "\n"


def source_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def catalog():
    agents = {
        "agent-" + path.stem.removeprefix("harness_"): path
        for path in (PROMPTS / "agents").glob("harness_*.toml")
    }
    skills = {
        "skill-" + path.parent.name.removeprefix("harness-"): path
        for path in (PROMPTS / "skills").glob("harness-*/SKILL.md")
    }
    return agents, skills


def build(profile, enabled=(), disabled=(), model_source=None, previous=None):
    agents, skills = catalog()
    fidelity_skills = {key for key in skills if key.startswith("skill-fidelity-")}
    compact_skills = set(skills) - fidelity_skills
    groups = {"agents": set(agents), "skills": compact_skills, "fidelity-skills": fidelity_skills}
    balanced = {"core", "conventions", *agents, *compact_skills}
    profiles = {
        "minimal": {"core"},
        "balanced": balanced,
        "autonomous": balanced | {"autonomous"},
        "experimental": balanced | {"compaction"},
        "high-fidelity": {"fidelity", "conventions", *agents, *skills},
    }
    if profile is None and previous:
        profile = previous["profile"]
        selection = set(previous["components"])
    else:
        profile = profile or "balanced"
        selection = profiles[profile].copy()

    def expand(values, old=()):
        result = set()
        for value in values:
            if value not in {*BASE_COMPONENTS, *agents, *skills, *groups, *old}:
                raise HarnessError(f"Unknown component: {value}")
            result.update(groups.get(value, {value}))
        return result

    on, off = expand(enabled), expand(disabled, previous["components"] if previous else ())
    if model_source is not None:
        on.add("model-replacement")
    if on & off:
        raise Conflict("Components both enabled and disabled: " + ", ".join(sorted(on & off)))
    selection = (selection | on) - off
    missing = selection - BASE_COMPONENTS - agents.keys() - skills.keys()
    if missing:
        raise Conflict("Installed selections are missing from this source. Select a profile or disable: " + ", ".join(sorted(missing)))
    if not selection:
        raise HarnessError("Select at least one component. Use uninstall to remove the harness.")

    config = {}
    guidance = []
    if "conventions" in selection:
        guidance.append(text(PROMPTS / "global-agents.md"))
    if "core" in selection:
        workflow = text(PROMPTS / "developer.md")
        if {"autonomous", "fidelity"} & selection:
            guidance.append(workflow)
            workflow = text(PROMPTS / "global-workflow-reference.md")
        config["developer_instructions"] = workflow.strip()
    if "autonomous" in selection:
        guidance.append(text(PROMPTS / "autonomous.md"))
    if "fidelity" in selection:
        guidance.append(text(PROMPTS / "fidelity.md"))
        config.setdefault("developer_instructions", text(PROMPTS / "global-workflow-reference.md").strip())
    if "compaction" in selection:
        config["compact_prompt"] = text(PROMPTS / "compaction.md").strip()
    files = {}
    for name in sorted(selection & agents.keys()):
        path = agents[name]
        contents = text(path)
        spec = toml(contents.encode(), path.name)
        if set(spec) != {"name", "description", "developer_instructions"} or spec.get("name") != path.stem:
            raise HarnessError(f"Invalid role fields in {path.name}")
        if any(not isinstance(value, str) or not value.strip() for value in spec.values()):
            raise HarnessError(f"Empty or invalid role field in {path.name}")
        files[f"agents/{path.name}"] = contents
    for name in sorted(selection & skills.keys()):
        path = skills[name]
        contents = text(path)
        skill_metadata(path.parent.name, contents)
        files[f"skills/{path.parent.name}/SKILL.md"] = contents

    if "model-replacement" in selection:
        previous_model = previous.get("model_source") if previous else None
        supplied = model_source or previous_model or "prompts/experimental/base-instructions.md"
        path = (ROOT / supplied).resolve()
        if not path.is_relative_to(PROMPTS) or path.suffix.lower() != ".md" or not path.is_file():
            raise HarnessError("Model instructions must be a reviewed Markdown file under prompts/.")
        files[MODEL_FILE] = text(path)
        if not files[MODEL_FILE].strip():
            raise HarnessError("Model instructions are empty.")
        model_source = path.relative_to(ROOT).as_posix()
    manifest = source_manifest()
    return {
        "schema": 1,
        "version": manifest["version"],
        "claude_revision": manifest["claude_code"]["revision"],
        "profile": profile,
        "components": sorted(selection),
        "model_source": model_source if "model-replacement" in selection else None,
        "config": config,
        "guidance": "\n".join(guidance),
        "files": files,
    }


def skill_metadata(name, contents):
    frontmatter = re.match(r"\A---\nname: ([a-z0-9-]+)\ndescription: ([^\n]+)\n---\n", contents)
    if not frontmatter or frontmatter[1] != name:
        raise HarnessError(f"Invalid metadata for skill {name}.")
    return frontmatter[2]


def validate_release(release):
    try:
        valid = (
            release["schema"] == 1
            and release["profile"] in PROFILE_NAMES
            and isinstance(release["components"], list)
            and isinstance(release["guidance"], str)
            and set(release["config"]) <= (CONFIG_KEYS - {"model_instructions_file"})
            and all(isinstance(value, str) and value.strip() for value in release["config"].values())
            and all(COMPONENT_FILE.fullmatch(path) and isinstance(body, str) for path, body in release["files"].items())
        )
    except (AttributeError, KeyError, TypeError):
        valid = False
    if not valid:
        raise Conflict("The saved harness release has an invalid schema.")
    return release


def configuration(release):
    values = release["config"].copy()
    if MODEL_FILE in release["files"]:
        values["model_instructions_file"] = MODEL_FILE
    return values


def toml(raw, label):
    try:
        return tomllib.loads((raw or b"").decode("utf-8-sig"))
    except (UnicodeError, tomllib.TOMLDecodeError) as error:
        position = getattr(error, "lineno", None)
        where = f" near line {position}" if position else ""
        raise Conflict(f"Invalid UTF-8 TOML in {label}{where}.") from None


def root_toml(values):
    """Serialize our schema of top-level TOML strings without reformatting user TOML."""
    if not all(re.fullmatch(r"[a-z_]+", key) and isinstance(value, str) for key, value in values.items()):
        raise HarnessError("Unexpected value in the harness configuration schema.")
    # JSON basic strings and TOML basic strings share the escapes emitted here.
    # TOML requires DEL to be escaped. Keep Unicode as UTF-8, including non-BMP characters.
    lines = []
    for key, value in values.items():
        quoted = json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
        lines.append(f"{key} = {quoted}\n")
    encoded = "".join(lines).encode()
    if toml(encoded, "generated configuration") != values:
        raise HarnessError("Generated configuration failed its TOML round trip.")
    return encoded


def block(contents, markdown=False):
    if not contents:
        return b""
    begin, end = (f"<!-- {BEGIN} -->", f"<!-- {END} -->") if markdown else (BEGIN, END)
    return begin.encode() + b"\n" + contents.rstrip(b"\n") + b"\n" + end.encode() + b"\n\n"


def blocks(release):
    if release is None:
        return {"config.toml": b"", "AGENTS.md": b""}
    return {
        # Sorted keys make this byte-stable when rebuilding a saved release.
        "config.toml": block(root_toml(dict(sorted(configuration(release).items())))),
        "AGENTS.md": block(release["guidance"].encode(), markdown=True),
    }


def split_bom(raw):
    return (codecs.BOM_UTF8, raw[3:]) if raw.startswith(codecs.BOM_UTF8) else (b"", raw)


def remove_block(raw, owned, name):
    bom, remainder = split_bom(raw)
    if owned:
        for candidate in (owned, owned.replace(b"\n", b"\r\n")):
            if remainder.startswith(candidate):
                tail = remainder[len(candidate):]
                if BEGIN.encode() not in tail and END.encode() not in tail:
                    return bom + tail, True
    if BEGIN.encode() in remainder or END.encode() in remainder:
        raise Conflict(f"{name} has an edited, duplicate, or displaced managed block. Reconcile it before continuing.")
    return raw, False


def add_block(raw, owned):
    bom, remainder = split_bom(raw)
    first_newline = remainder.find(b"\n")
    if first_newline > 0 and remainder[first_newline - 1:first_newline] == b"\r":
        owned = owned.replace(b"\n", b"\r\n")
    return bom + owned + remainder


def release_bytes(release):
    return json_bytes(validate_release(release))
