#!/usr/bin/env python3
"""Install and manage the Codex Harness without altering bundled Codex files."""

import argparse
import difflib
import os
import platform
import re
import sys
from contextlib import nullcontext
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("Codex Harness requires Python 3.11 or newer.")

import native
import payload
from storage import (
    CONTROL, JOURNAL, MANAGED_DOCS, SHA256, STATE, Change, Conflict, HarnessError,
    Incompatible, checked_path, digest, json_bytes, load_json, locked, read, recover, transact,
)


def home_path(override=None):
    configured = override or os.environ.get("CODEX_HOME") or Path.home() / ".codex"
    return Path(configured).expanduser().resolve()


def snapshot_path(revision):
    if not isinstance(revision, str) or re.fullmatch(SHA256, revision) is None:
        raise Conflict("The installed manifest contains an invalid release ID.")
    return f"{CONTROL}/releases/{revision}.json"


def load_release(home, revision):
    raw = read(home, snapshot_path(revision))
    if raw is None or digest(raw) != revision:
        raise Conflict(f"Harness release {revision[:12]} is missing or damaged.")
    return payload.validate_release(load_json(raw, "saved harness release"))


def installed(home):
    raw = read(home, STATE)
    if raw is None:
        return None, None, raw
    state = load_json(raw, "installed manifest")
    try:
        valid = (
            state["schema"] == 1
            and isinstance(state["previous"], list)
            and isinstance(state["codex_version"], str)
            and set(state["original_existence"]) <= set(MANAGED_DOCS)
            and all(type(value) is bool for value in state["original_existence"].values())
        )
    except (AttributeError, KeyError, TypeError):
        valid = False
    if not valid or "active" not in state:
        raise Conflict("The installed harness manifest has an unsupported schema.")
    for revision in state["previous"]:
        snapshot_path(revision)
    return state, load_release(home, state["active"]), raw


def check_collision(config, release):
    if release is None:
        return
    keys = set(payload.configuration(release))
    overlap = set(config) & keys
    if "compact_prompt" in keys and "experimental_compact_prompt_file" in config:
        overlap.add("experimental_compact_prompt_file")
    if overlap:
        raise Conflict("User configuration already owns these settings: " + ", ".join(sorted(overlap)))


def role_names(release):
    if release is None:
        return set()
    return {Path(path).stem for path in release["files"] if path.startswith("agents/")}


def external_agent_collisions(home, config, current, desired):
    names = role_names(desired)
    if not names:
        return []
    aliases = config.get("agents", {})
    collisions = [f"[agents.{name}]" for name in sorted(names & aliases.keys())] if isinstance(aliases, dict) else []
    role_dir = checked_path(home, "agents")
    owned = set(current["files"]) if current else set()
    if role_dir.is_dir():
        for path in sorted(role_dir.glob("*.toml")):
            relative = f"agents/{path.name}"
            if relative in owned or path.is_symlink() or not path.is_file():
                continue
            try:
                # Codex identifies roles by TOML name even when the filename differs.
                name = payload.toml(path.read_bytes(), "agent metadata").get("name")
            except Conflict:
                continue
            if isinstance(name, str) and name in names:
                collisions.append(relative)
    return collisions


def external_skill_collisions(home, current, desired):
    if not desired:
        return []
    names = {Path(path).parent.name for path in desired["files"] if path.startswith("skills/")}
    if not names:
        return []
    skill_dir = checked_path(home, "skills")
    owned = set(current["files"]) if current else set()
    collisions = []
    if skill_dir.is_dir():
        for folder in sorted(skill_dir.iterdir()):
            if folder.name.startswith(".") or folder.is_symlink() or not folder.is_dir():
                continue
            relative = f"skills/{folder.name}/SKILL.md"
            path = folder / "SKILL.md"
            if relative in owned or folder.name in names or path.is_symlink() or not path.is_file():
                continue
            with path.open(encoding="utf-8-sig", errors="replace") as stream:
                if stream.readline(16).strip() != "---":
                    continue
                for line in stream:
                    if line.strip() == "---":
                        break
                    name = re.fullmatch(r"""name:\s*['"]?([a-z0-9-]+)['"]?\s*""", line)
                    if name:
                        if name[1] in names:
                            collisions.append(relative)
                        break
    return collisions


def prepare_changes(home, state, current, desired):
    prior_blocks, next_blocks = payload.blocks(current), payload.blocks(desired)
    documents, presence = [], {}
    base_config = {}
    for name in MANAGED_DOCS:
        before = read(home, name)
        base, found = payload.remove_block(before or b"", prior_blocks[name], name)
        base_existed = before is not None
        if found:
            if state is None or name not in state["original_existence"]:
                raise Conflict(f"Missing original ownership record for {name}.")
            base_existed = state["original_existence"][name]
        if name == "config.toml":
            base_config = payload.toml(base, name)
            check_collision(base_config, desired)
        if next_blocks[name]:
            if name == "AGENTS.md":
                try:
                    base.decode("utf-8-sig")
                except UnicodeError:
                    raise Conflict("Global AGENTS.md must use UTF-8 before conventions can be added.") from None
            presence[name] = base_existed
            after = payload.add_block(base, next_blocks[name])
            if name == "config.toml":
                extra = payload.configuration(desired)
                parsed = payload.toml(after, name)
                original_values = {key: value for key, value in parsed.items() if key not in extra}
                if repr(original_values) != repr(base_config) or any(parsed.get(key) != value for key, value in extra.items()):
                    raise Conflict("The proposed configuration would change unrelated TOML values.")
        else:
            after = base if base or base_existed else None
        documents.append(Change(name, before, after))

    collisions = external_agent_collisions(home, base_config, current, desired)
    if collisions:
        raise Conflict("Custom agent names collide with: " + ", ".join(collisions))
    collisions = external_skill_collisions(home, current, desired)
    if collisions:
        raise Conflict("Skill names collide with: " + ", ".join(collisions))
    old_files = current["files"] if current else {}
    new_files = desired["files"] if desired else {}
    writes, removals = [], []
    for path in sorted(old_files.keys() | new_files.keys()):
        before = read(home, path)
        old = old_files[path].encode() if path in old_files else None
        if before is not None and before != old:
            raise Conflict(f"{path} exists outside expected ownership or has local edits.")
        if path in new_files:
            writes.append(Change(path, before, new_files[path].encode()))
        elif before is not None:
            removals.append(Change(path, before, None))
    return [*writes, *documents, *removals], presence


def render_diffs(changes, current, desired):
    left, right = payload.blocks(current), payload.blocks(desired)
    for change in changes:
        if change.before == change.after or change.path.startswith(CONTROL) and change.path.endswith(".json"):
            continue
        print(f"{'Create' if change.before is None else 'Remove' if change.after is None else 'Update'} {change.path}")
        old, new = (
            (left[change.path], right[change.path]) if change.path in MANAGED_DOCS
            else (change.before or b"", change.after or b"")
        )
        if change.path == "config.toml":
            before, after = payload.toml(old, change.path), payload.toml(new, change.path)
            for key in sorted(before.keys() | after.keys()):
                for line in difflib.unified_diff(
                    before.get(key, "").splitlines(), after.get(key, "").splitlines(),
                    fromfile=f"installed/{key}", tofile=f"proposed/{key}", lineterm="",
                ):
                    print(line)
            continue
        diff = difflib.unified_diff(
            old.decode().splitlines(), new.decode().splitlines(),
            fromfile=f"installed/{change.path}", tofile=f"proposed/{change.path}", lineterm="",
        )
        for line in diff:
            print(line)


def warnings_for(home, release, project=None):
    if release is None:
        return []
    config = payload.toml(read(home, "config.toml"), "config.toml")
    features = config.get("features", {})
    agents = config.get("agents", {})
    skills = config.get("skills", {})
    components = release["components"]
    keys = payload.configuration(release)
    warnings = []
    if not all(isinstance(table, dict) for table in (features, agents, skills)):
        return ["A user features, agents, or skills setting is a value where Codex expects a table."]
    override = home / "AGENTS.override.md"
    if release["guidance"] and override.is_file() and override.stat().st_size:
        warnings.append("Global AGENTS.override.md takes precedence over the installed global guidance.")
    if role_names(release) and not features.get("multi_agent_v2", False) and (
        agents.get("enabled") is False or features.get("multi_agent") is False
    ):
        warnings.append("The user's multi-agent configuration may suppress installed roles.")
    if any(name.startswith("skill-") for name in components):
        if features.get("omit_skill_descriptions") or skills.get("include_instructions") is False:
            warnings.append("The user's skill settings suppress skill advertisements.")
        for entry in skills.get("config", []) if isinstance(skills.get("config", []), list) else []:
            if isinstance(entry, dict) and entry.get("enabled") is False and "harness-" in str(entry.get("path", "")):
                warnings.append("A user skill entry disables a harness-named skill.")
    if "model_instructions_file" in config and "model_instructions_file" not in keys:
        warnings.append("The user config selects a model instruction replacement.")
    if "compact_prompt" not in keys and {"compact_prompt", "experimental_compact_prompt_file"} & config.keys():
        warnings.append("The user config selects custom compaction.")
    if project:
        project_file = Path(project).expanduser().resolve() / ".codex" / "config.toml"
        if project_file.is_file():
            project_config = payload.toml(project_file.read_bytes(), "project .codex/config.toml")
            overlap = sorted(payload.CONFIG_KEYS & project_config.keys())
            if overlap:
                warnings.append("Selected project config may override instruction keys: " + ", ".join(overlap))
    return warnings


def verify(home, state, release, probe, exe, project):
    problems = []
    if read(home, JOURNAL) is not None:
        problems.append("An interrupted transaction needs repair.")
    config = payload.toml(read(home, "config.toml"), "config.toml")
    managed = payload.blocks(release)
    for name in MANAGED_DOCS:
        try:
            _, found = payload.remove_block(read(home, name) or b"", managed[name], name)
            if managed[name] and not found:
                problems.append(f"Managed block missing from {name}.")
        except Conflict as error:
            problems.append(str(error))
    if release:
        for path, body in release["files"].items():
            actual = read(home, path)
            if actual != body.encode():
                problems.append(f"{'Missing' if actual is None else 'Modified'} component {path}.")
        for key, value in payload.configuration(release).items():
            if config.get(key) != value:
                problems.append(f"Installed setting disagrees with the manifest: {key}")
        problems.extend(
            "Custom agent name collision in " + path
            for path in external_agent_collisions(home, config, release, release)
        )
        problems.extend(
            "Skill name collision in " + path
            for path in external_skill_collisions(home, release, release)
        )
        for revision in state["previous"]:
            load_release(home, revision)
    version = probe(exe, release)
    tested = payload.source_manifest()["codex"]["version"]
    print(f"Codex CLI {version} on {platform.system()}. Isolated strict config and discovery probe passed.")
    if version != tested:
        print(f"Notice: Release research and certification snapshot uses Codex {tested}.")
    if state and state["codex_version"] != version:
        print(f"Notice: Installed manifest last recorded Codex {state['codex_version']}.")
    print(f"Global TOML parses. Verified {len(release['files']) if release else 0} component paths against the installed manifest.")
    for warning in warnings_for(home, release, project):
        print("Warning: " + warning)
    if problems:
        raise Conflict("\n".join(problems))


def print_status(home, state, current):
    print(f"Codex home: {home}")
    if not state:
        print("No active harness installation.")
        return
    print(f"Harness {current['version']} ({current['profile']}). Last validated Codex {state['codex_version']}.")
    print("Components: " + ", ".join(current["components"]))
    print("Reviewed Claude Code prompt revision: " + current["claude_revision"])
    print(f"Saved rollback steps: {len(state['previous']) + 1}")


def manage(args, probe=native.probe):
    home = home_path(args.codex_home)
    command = args.command
    if command in {"doctor", "status"}:
        state, current, _ = installed(home)
        print_status(home, state, current)
        if command == "doctor":
            exe = native.executable(args.codex_bin, home=home)
            print(f"Codex executable: {exe}")
            verify(home, state, current, probe, exe, args.project)
        elif read(home, JOURNAL):
            print("Warning: An interrupted transaction needs repair.")
        return

    with nullcontext() if args.dry_run else locked(home):
        has_pending = read(home, JOURNAL) is not None
        if has_pending and args.dry_run:
            raise Conflict("An interrupted transaction needs repair before a dry run can show the change.")
        if has_pending:
            recover(home)
            print("Recovered the interrupted harness transaction.")
        state, current, raw_state = installed(home)
        desired = None
        previous = list(state["previous"]) if state else []
        is_install = command in {"install", "update", "repair"}
        if is_install:
            if command == "repair" and state is None and has_pending:
                print("Recovered to the previous uninstalled state.")
                return
            if state is None and (command == "update" or command == "repair" and not has_pending):
                raise HarnessError("No active harness installation. Run install first.")
            if command == "repair" and current:
                # The saved release gives repair the exact bytes even after the source moves forward.
                desired = current
            else:
                desired = payload.build(args.profile, args.enable, args.disable, args.model_instructions, current)
        elif command == "rollback" and previous:
            desired = load_release(home, previous.pop())

        if current is None and desired is None:
            print("No active harness installation.")
            return
        changes, presence = prepare_changes(home, state, current, desired)
        if desired:
            exe = native.executable(args.codex_bin, home=home)
            print(f"Codex executable: {exe}")
            version = probe(exe, desired)
            snapshot = payload.release_bytes(desired)
            revision = digest(snapshot)
            path = snapshot_path(revision)
            prior_snapshot = read(home, path)
            if prior_snapshot is not None and prior_snapshot != snapshot:
                raise Conflict(f"Saved release {revision[:12]} has unexpected content.")
            changes.insert(0, Change(path, prior_snapshot, snapshot))
            if is_install and state and state["active"] != revision:
                previous.append(state["active"])
            next_state = json_bytes({
                "schema": 1, "active": revision, "previous": previous,
                "original_existence": presence, "codex_version": version,
            })
        else:
            next_state = None
        changes.append(Change(STATE, raw_state, next_state))
        if args.dry_run:
            print(f"Dry run for {home}")
            print(f"Proposed profile: {desired['profile']}" if desired else "Proposed removal of the active layer.")
            render_diffs(changes, current, desired)
            return
        if all(change.before == change.after for change in changes):
            print("The installed harness already matches the requested release.")
        else:
            backup = transact(home, changes)
            if desired:
                print(f"Harness {desired['version']} ({desired['profile']}) active in {home}. Validated with Codex {version}.")
            else:
                print(f"Harness removed from {home}.")
            if backup:
                print(f"Backups of changed files: {home / backup}")
        for warning in warnings_for(home, desired):
            print("Warning: " + warning)


def build_artifact(args):
    release = payload.build(args.profile, args.enable, args.disable, args.model_instructions)
    raw = payload.release_bytes(release)
    dst = payload.ROOT / "build" / "payload" / digest(raw)[:16]
    if not args.dry_run:
        dst.mkdir(parents=True, exist_ok=True)
        (dst / "release.json").write_bytes(raw)
    print(f"Built {release['profile']} payload ({len(raw)} bytes): {dst / 'release.json'}")


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument("--version", action="version", version=payload.source_manifest()["version"])
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("install", "uninstall", "update", "rollback", "repair", "doctor", "status", "build"):
        command = commands.add_parser(name)
        command.add_argument("--codex-home", type=Path, help="Override CODEX_HOME for this invocation.")
        command.add_argument("--codex-bin", help="Path to the Codex executable, or name on PATH.")
        command.add_argument("--dry-run", action="store_true", help="Preview without writing to the installation target.")
        command.add_argument("--non-interactive", action="store_true", help="All operations already run without prompts.")
        command.set_defaults(profile=None, enable=[], disable=[], model_instructions=None)
        if name in {"install", "update", "build"}:
            command.add_argument("--profile", choices=payload.PROFILE_NAMES, type=str.lower)
            command.add_argument("--enable", action="append", default=[], metavar="COMPONENT")
            command.add_argument("--disable", action="append", default=[], metavar="COMPONENT")
            command.add_argument("--model-instructions", help="Reviewed Markdown file under the source prompts/ directory.")
        if name == "doctor":
            command.add_argument("--project", type=Path, help="Check a selected project's explicit instruction overrides.")
        if name == "update":
            command.add_argument("--upstream", action="store_true", help="Fetch and review public prompt changes, independently of installation.")
            command.add_argument("--candidate", help="Review this already-fetched revision.")
            command.add_argument("--record-review", help="Record a previously previewed upstream revision as reviewed.")
    return root


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        if args.command == "build":
            build_artifact(args)
        elif args.command == "update" and (args.upstream or args.candidate or args.record_review):
            from upstream_updates import update

            if args.profile or args.enable or args.disable or args.model_instructions:
                raise HarnessError("Run upstream review and installation changes in separate commands.")
            update(args)
        else:
            manage(args)
        return 0
    except Conflict as error:
        print(f"Harness conflict: {error}", file=sys.stderr)
        return 3
    except Incompatible as error:
        print(f"Codex compatibility check failed: {error}", file=sys.stderr)
        return 4
    except (HarnessError, OSError, UnicodeError, ValueError) as error:
        print(f"Harness error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    # Keep paths and diagnostics printable under redirected output in all supported shells.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
