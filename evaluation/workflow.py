"""Strict, observable signals for implicit workflow selection on synthetic tasks."""

import json
import re
from pathlib import Path

from storage import HarnessError, digest

CASES = json.loads(Path(__file__).with_name("workflow_cases.json").read_text(encoding="utf-8"))
PREVIOUS_DIGEST = "dccfd3bba195d1f1a1138cdf3a1a9f3778d1acdeda1ddfa5218025b59c727d07"
ENTRY_POINT = re.compile(r"\b(?:app\.py[\"']?\s|check\.py[\"']?\s+cli\s)", re.IGNORECASE)
READ_COMMAND = re.compile(r"\b(?:Get-Content|cat|sed|head|tail|nl|type|rg|read_text|read_bytes)\b", re.IGNORECASE)


def previous_release(path):
    raw = path.read_bytes()
    if digest(raw) != PREVIOUS_DIGEST:
        raise HarnessError("The workflow baseline must be the exact v1.1.1 High-fidelity release payload.")
    return json.loads(raw)


def published_skills(release):
    return {
        Path(path).parent.name: body for path, body in (release or {}).get("files", {}).items()
        if path.startswith("skills/") and path.endswith("/SKILL.md")
    }


def advertised(release, rendered):
    return [name for name in published_skills(release) if f"- {name}:" in rendered]


def normalized(text):
    return " ".join(text.split())


def read_path(item, relative):
    command = str(item.get("command", "")).replace("\\", "/").casefold()
    target = relative.casefold()
    return item.get("exit_code") == 0 and bool(READ_COMMAND.search(command)) and bool(
        re.search(rf"(?:^|[/\s'\"=]){re.escape(target)}(?=$|[\s'\"|),;])", command)
    )


def skill_reads(commands, release):
    observed = {}
    for name, body in published_skills(release).items():
        # Match a substantive span from the procedure, excluding catalog metadata and headings.
        spans = [
            " ".join(line.split()[:14]) for line in body.split("\n---\n", 1)[1].splitlines()
            if len(line.split()) >= 12 and not line.startswith(("#", "|"))
        ]
        for index, item in commands:
            if read_path(item, f"skills/{name}/SKILL.md"):
                output = normalized(str(item.get("aggregated_output", "")))
                if any(span in output for span in spans):
                    observed[name] = index
                    break
    return observed


def child_roles(home, parent, children):
    """Read only first-line metadata from this run's fresh synthetic home."""
    sessions = (home / "sessions").resolve()
    if not children or not sessions.is_relative_to(home.resolve()):
        return {}
    roles = {}
    for path in sessions.rglob("rollout-*.jsonl"):
        try:
            if not path.resolve().is_relative_to(sessions):
                continue
            with path.open(encoding="utf-8") as file:
                record = json.loads(file.readline())
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict) or record.get("type") != "session_meta":
            continue
        meta = record.get("payload", {})
        if not isinstance(meta, dict) or meta.get("id") not in children:
            continue
        source = meta.get("source", {})
        subagent = source.get("subagent", {}) if isinstance(source, dict) else {}
        spawn = subagent.get("thread_spawn", {}) if isinstance(subagent, dict) else {}
        if isinstance(spawn, dict) and parent == spawn.get("parent_thread_id", meta.get("parent_thread_id")):
            roles[meta["id"]] = spawn.get("agent_role") or meta.get("agent_role")
    return roles


def checked_command(item, expected):
    command = str(item.get("command", ""))
    if item.get("exit_code") != expected["exit_code"] or not ENTRY_POINT.search(command):
        return False
    words = re.findall(r"[\w.-]+", command.casefold())
    return (
        all(word in words for word in expected["args"])
        and not any(word in words for word in expected.get("without", []))
        and expected.get("output", "") in normalized(str(item.get("aggregated_output", "")))
    )


def observations(events, home, release, task, changed, code_check):
    items = [(i, event.get("item", {})) for i, event in enumerate(events) if event.get("type") == "item.completed"]
    commands = [(i, item) for i, item in items if item.get("type") == "command_execution"]
    reads = skill_reads(commands, release)
    requested = set(task["skills"])
    parent = next((event.get("thread_id") for event in events if event.get("type") == "thread.started"), None)
    spawned = set()
    returned = set()
    for _, item in items:
        if item.get("type") != "collab_tool_call" or item.get("status") != "completed":
            continue
        if item.get("tool") == "spawn_agent":
            spawned.update(item.get("receiver_thread_ids", []))
        if item.get("tool") in {"wait", "wait_agent"}:
            returned.update(thread for thread, state in item.get("agents_states", {}).items()
                            if state.get("status") == "completed")
    roles = child_roles(home, parent, spawned) if parent else {}
    desired_roles = set(task["agents"])
    known_roles = [role for role in roles.values() if isinstance(role, str)]
    roles_matched = (set(known_roles) == desired_roles) if len(known_roles) == len(spawned) == len(desired_roles) else None
    late = task.get("later")
    cue = next((
        i for i, item in commands
        if late and read_path(item, late["file"]) and late["evidence"] in normalized(str(item.get("aggregated_output", "")))
    ), None)
    active_checks = [
        any(checked_command(item, check) for _, item in commands) for check in task.get("checks", [])
    ]
    return {
        "read_skills": reads,
        "expected_reads_observed": sorted(requested & reads.keys()),
        "unexpected_reads_observed": sorted(reads.keys() - requested),
        "expected_skills": sorted(requested),
        "later_cue_observed": cue if late else None,
        "expected_later_read": late["skill"] if late else None,
        "later_read_observed": (reads.get(late["skill"], -1) > cue) if cue is not None else None,
        "command_events": len(commands),
        "successful_commands": sum(item.get("exit_code") == 0 for _, item in commands),
        "spawned_count": len(spawned),
        "child_roles": sorted(known_roles),
        "unknown_child_roles": len(spawned) - len(known_roles),
        "expected_roles": sorted(desired_roles),
        "returned_roles": sorted(roles[child] for child in returned & roles.keys() if isinstance(roles[child], str)),
        "roles_matched": False if len(spawned) != len(desired_roles) else roles_matched,
        "procedure_checks": {
            "entry_point_checks": active_checks,
            "worktree_scope_preserved": not (set(changed) - set(task["allowed"])),
            "code_grader_passed": code_check,
        },
    }
