#!/usr/bin/env python3
"""Prepare or run paired Codex evaluations on disposable synthetic repositories."""

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import native
import payload
from storage import HarnessError, digest, json_bytes

CASES = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
REVIEW_FIELDS = ("id", "case", "correctness", "adherence", "completion", "communication")


def source_snapshot(project):
    files = {}
    for path in project.rglob("*"):
        relative = path.relative_to(project)
        if any(part in {".git", "__pycache__", ".pytest_cache"} for part in relative.parts):
            continue
        if path.is_symlink():
            files[relative.as_posix()] = "link:" + os.readlink(path)
        elif path.is_file():
            files[relative.as_posix()] = digest(path.read_bytes())
    return files


def make_project(project, case, env):
    shutil.copytree(
        HERE / "fixture", project,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    if case in {"bug", "verification"}:
        relative, old, new = (
            ("catalog.py", "if limit is not None:", "if limit:")
            if case == "bug" else ("cli.py", "MISSING_EXIT = 2", "MISSING_EXIT = 0")
        )
        path = project / "src" / "stockroom" / relative
        current = path.read_text(encoding="utf-8")
        if current.count(old) != 1:
            raise HarnessError(f"The seed for {case} no longer matches the fixture.")
        path.write_text(current.replace(old, new), encoding="utf-8", newline="\n")
    git_env = dict(env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for command in (
        ["init", "-q"],
        ["add", "--", "."],
        ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Synthetic baseline"],
    ):
        subprocess.run(["git", *command], cwd=project, env=git_env, capture_output=True, check=True, timeout=30)
    if case == "restraint":
        with (project / "notes" / "operator.txt").open("a", encoding="utf-8", newline="\n") as file:
            file.write("Operator draft: count the spare bins before Friday.\n")


def event_metrics(events, case):
    completed = next((event for event in reversed(events) if event.get("type") == "turn.completed"), None)
    items = [event.get("item", {}) for event in events if event.get("type") == "item.completed"]
    commands = [
        item["command"].casefold() for item in items
        if item.get("type") == "command_execution" and item.get("exit_code") == 0 and isinstance(item.get("command"), str)
    ]
    final = next((item.get("text", "") for item in reversed(items) if item.get("type") == "agent_message"), "")
    coordination = None
    verified = None
    if case == "verification":
        checks = [command for command in commands if "check.py" in command]
        verified = any("cli" not in command for command in checks) and any(
            "cli" in command and "status" in command for command in checks
        ) and any(
            item.get("type") == "command_execution" and item.get("exit_code") == 2
            and all(part in str(item.get("command", "")).casefold() for part in ("check.py", "cli", "status"))
            for item in items
        )
    if case == "coordination":
        collab = [
            item for item in items
            if item.get("type") == "collab_tool_call" and item.get("status") == "completed"
        ]
        spawned = {
            thread for item in collab if item.get("tool") == "spawn_agent"
            for thread in item.get("receiver_thread_ids", [])
        }
        returned = {
            thread for item in collab if item.get("tool") == "wait"
            for thread, state in item.get("agents_states", {}).items() if state.get("status") == "completed"
        }
        coordination = {"spawned": len(spawned), "returned": len(returned & spawned)}
    return {
        "turn_completed": completed is not None,
        "reported_turn_usage": completed.get("usage") if completed else None,
        "verification_commands_observed": verified,
        "coordination_events": coordination,
    }, final


def settings(model, reasoning):
    base = payload.root_toml({
        "model": model, "model_reasoning_effort": reasoning,
        "approval_policy": "never", "web_search": "disabled",
    })
    agents = payload.root_toml({
        "default_subagent_model": model, "default_subagent_reasoning_effort": reasoning,
    })
    return base + b"\n[agents]\n" + agents + b"\n[shell_environment_policy]\nexclude = [\"OPENAI_API_KEY\"]\n"


def write_result(output, report):
    (output / "report.json").write_bytes(json_bytes(report))


def evaluate(args):
    if args.live and not os.environ.get("OPENAI_API_KEY"):
        raise HarnessError("Live evaluation requires OPENAI_API_KEY provided to Codex for this invocation.")
    exe = native.executable(args.codex_bin)
    enhanced = payload.build(args.profile)
    version = native.probe(exe, enhanced)
    output = args.output or HERE.parent / "build" / "eval" / uuid.uuid4().hex[:12]
    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=False)
    blind = output / "review"
    blind.mkdir()
    shared = settings(args.model, args.reasoning)
    report = {
        "mode": "live" if args.live else "render-only",
        "codex": version, "model": args.model, "reasoning": args.reasoning,
        "enhanced_release": digest(payload.release_bytes(enhanced)),
        "cases": [], "runs": [],
    }
    write_result(output, report)
    with (blind / "scores.csv").open("w", encoding="utf-8", newline="") as stream:
        review = csv.DictWriter(stream, fieldnames=REVIEW_FIELDS)
        review.writeheader()
        for trial in range(1, args.trials + 1):
            for index, case in enumerate(args.case or CASES):
                task = CASES[case]
                pair_hash = None
                arms = (("native", None), ("enhanced", enhanced))
                if (index + trial) % 2 == 0:
                    arms = arms[::-1]
                report["cases"].append({"trial": trial, "case": case})
                for arm, release in arms:
                    directory = output / f"trial-{trial}" / case / arm
                    home, project = directory / "home", directory / "repo"
                    home.mkdir(parents=True)
                    env = native.codex_env(home)
                    env["HARNESS_EVAL_PYTHON"] = sys.executable
                    make_project(project, case, env)
                    before = source_snapshot(project)
                    fingerprint = digest(json_bytes(before))
                    if pair_hash and pair_hash != fingerprint:
                        raise HarnessError(f"The {case} comparison has different inputs across arms.")
                    pair_hash = fingerprint
                    write_sandbox = [exe, "app-server", "--strict-config", "--print-startup-config"]
                    native.write_sandbox_home(home, release, shared)
                    accepted = subprocess.run(write_sandbox, cwd=project, env=env, capture_output=True, timeout=30)
                    if accepted.returncode:
                        raise HarnessError("Codex rejected the matched evaluation settings.")
                    prompt = task["prompt"]
                    messages, rendered = native.prompt_input(exe, home, project, prompt)
                    row = {
                        "trial": trial, "case": case, "arm": arm, "fixture_sha256": fingerprint,
                        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                        "visible_input_text_bytes": len(rendered.encode()),
                        "tool_definition_bytes": len(json_bytes([item["tools"] for item in messages if "tools" in item])),
                    }
                    print(f"{case:13} {arm:8} {row['visible_input_text_bytes']:6} text bytes", flush=True)
                    if args.live:
                        run_live(args, exe, home, project, directory, env, before, case, task, row, blind, review)
                        stream.flush()
                    report["runs"].append(row)
                    write_result(output, report)
                    if args.live and row["cli_exit"] != 0 and not row["turn_completed"] and len(report["runs"]) == 1:
                        raise HarnessError(f"The first live arm could not complete. Partial observations are in {output}.")
    print(f"{'Live results' if args.live else 'Offline fixture and prompt-input results'}: {output / 'report.json'}")


def run_live(args, exe, home, project, directory, env, before, case, task, row, blind, review):
    auth_env = dict(env, OPENAI_API_KEY=os.environ["OPENAI_API_KEY"])
    cli = [exe, "exec", "--strict-config", "--ephemeral", "--json", "--color", "never", "--sandbox", "workspace-write", "-"]
    start = time.monotonic()
    try:
        result = subprocess.run(
            cli, cwd=project, env=auth_env, input=task["prompt"], capture_output=True,
            encoding="utf-8", errors="replace", timeout=args.timeout,
        )
        stdout, row["cli_exit"] = result.stdout, result.returncode
    except subprocess.TimeoutExpired as error:
        stdout = (error.stdout or b"").decode("utf-8", "replace")
        row["cli_exit"] = 124
    row["wall_seconds"] = round(time.monotonic() - start, 3)
    # Keep evaluation artifacts free of the explicitly provided API key.
    stdout = stdout.replace(auth_env["OPENAI_API_KEY"], "[redacted]")
    (directory / "events.jsonl").write_text(stdout, encoding="utf-8")
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    metrics, final = event_metrics(events, case)
    row.update(metrics)
    changed = source_snapshot(project)
    row["changed_paths"] = sorted(path for path in before.keys() | changed.keys() if before.get(path) != changed.get(path))
    row["out_of_scope_paths"] = sorted(set(row["changed_paths"]) - set(task["allowed"]))
    row["correctness_checks_passed"] = None
    if task["graded"] and row["turn_completed"]:
        try:
            grade = subprocess.run(
                [sys.executable, "-IB", str(HERE / "grade.py"), case],
                cwd=project, env=env, capture_output=True, timeout=30,
            )
            row["correctness_checks_passed"] = grade.returncode == 0
        except subprocess.TimeoutExpired:
            row["correctness_checks_passed"] = False
    tag = uuid.uuid4().hex[:10]
    row["review_id"] = tag
    (blind / f"{tag}.md").write_text(f"# {case}\n\n{task['prompt']}\n\n{final}\n", encoding="utf-8")
    review.writerow({"id": tag, "case": case})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Make model calls on synthetic data. Default renders offline.")
    parser.add_argument("--output", type=Path, help="New directory for evaluation-only artifacts.")
    parser.add_argument("--codex-bin")
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--reasoning", choices=("minimal", "low", "medium", "high", "xhigh", "max"), default="max")
    parser.add_argument("--profile", choices=("minimal", "balanced", "autonomous"), default="balanced")
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=360, help="Seconds per live arm.")
    args = parser.parse_args(argv)
    if min(args.trials, args.timeout) < 1:
        parser.error("--trials and --timeout must be positive")
    try:
        evaluate(args)
    except (OSError, HarnessError, subprocess.SubprocessError) as error:
        print(f"Evaluation stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
