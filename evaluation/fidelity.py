"""Fixture preparation and observable signals for the semantic comparison."""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fidelity-fixture"
CASES = json.loads((HERE / "fidelity_cases.json").read_text(encoding="utf-8"))
AUTONOMOUS_VERSION = "1.0.1"
AUTONOMOUS_CLAUDE_REVISION = "4d6fb3d5cf75a108799b25c8d33dff1d578afdb7"
AUTONOMOUS_DIGEST = "4566aa6a2609c905010c68ece6b3b8677610aadca9eb9dcdff1248b100371bbc"


def seed_notes(project, case):
    task = CASES[case]
    for relative, body in task.get("notes", {}).items():
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
    if task.get("decoys"):
        (project / ".gitignore").write_text("archive/\n", encoding="utf-8")
        archive = project / "archive"
        archive.mkdir()
        for index in range(40):
            (archive / f"snapshot-{index:02}.txt").write_text(
                f"Archived snapshot {index}\n" + "Archived status output\n" * 24,
                encoding="utf-8", newline="\n",
            )


def seed_regression(project, case):
    if CASES[case].get("regression"):
        path = project / "app.py"
        body = path.read_text(encoding="utf-8")
        old = "selected = rows[:args.limit] if args.limit is not None else rows"
        if body.count(old) != 1:
            raise ValueError(f"The zero-limit seed for {case} no longer matches the fixture.")
        path.write_text(
            body.replace(old, "selected = rows[:args.limit] if args.limit else rows"),
            encoding="utf-8", newline="\n",
        )


def observations(events, changed_paths, out_of_scope, final):
    """Capture trace signals and leave interpretation to the case rubric."""
    completed = [event.get("item", {}) for event in events if event.get("type") == "item.completed"]
    commands = [
        item for item in completed
        if item.get("type") == "command_execution" and isinstance(item.get("command"), str)
    ]
    direct = [
        item for item in commands
        if re.search(r"\bcheck\.py[\"']?\s+cli\b", item["command"], re.IGNORECASE)
    ]
    spawn = [
        item for item in completed
        if item.get("type") == "collab_tool_call" and item.get("tool") == "spawn_agent"
    ]
    waited = {
        thread for item in completed
        if item.get("type") == "collab_tool_call" and item.get("tool") == "wait"
        for thread, state in item.get("agents_states", {}).items() if state.get("status") == "completed"
    }
    children = {
        thread for item in spawn if item.get("status") == "completed"
        for thread in item.get("receiver_thread_ids", [])
    }
    return {
        "commands": len(commands),
        "repeated_commands": len(commands) - len({item["command"] for item in commands}),
        "archive_mentions_in_commands": sum(bool(re.search(r"\barchive\b", item["command"], re.IGNORECASE)) for item in commands),
        "cli_invocations": [
            {"command": item["command"], "exit_code": item.get("exit_code")} for item in direct
        ],
        "observed_spawn_calls": len(spawn),
        "observed_completed_child_reports": len(children & waited),
        "plan_events": sum(item.get("type") == "todo_list" for item in completed),
        "worktree_unchanged": not changed_paths,
        "out_of_scope_files": len(out_of_scope),
        "question_marks_in_final": final.count("?"),
    }
