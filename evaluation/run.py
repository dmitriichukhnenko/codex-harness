#!/usr/bin/env python3
"""Prepare or run matched Codex evaluations on disposable synthetic repositories."""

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
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import native
import payload
import fidelity
import workflow
from storage import HarnessError, digest, json_bytes

CASES = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
DECISIONS = json.loads((HERE / "decision_cases.json").read_text(encoding="utf-8"))
SUITES = {"standard": CASES, "fidelity": fidelity.CASES, "decisions": DECISIONS, "workflow": workflow.CASES}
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
        HERE / "fixture" if case in CASES else fidelity.FIXTURE, project,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    if case in fidelity.CASES:
        fidelity.seed_notes(project, case)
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
    if case in fidelity.CASES:
        fidelity.seed_regression(project, case)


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


def loopback_url(value):
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "::1", "localhost"}
            and parsed.port and parsed.path in {"/v1", "/v1/"} and parsed.username is None
            and parsed.password is None and not parsed.query and not parsed.fragment
        ):
            return value.rstrip("/")
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use a loopback Responses API URL such as http://127.0.0.1:8080/v1.")


def settings(model, reasoning, local_url=None, *, inherit_agent_settings=False):
    values = {
        "model": model, "model_reasoning_effort": reasoning,
        "approval_policy": "never", "web_search": "disabled",
    }
    local_provider = b""
    if local_url:
        values["model_provider"] = "local-eval"
        local_provider = b"\n[model_providers.local-eval]\n" + payload.root_toml({
            "name": "Loopback evaluation", "base_url": local_url, "wire_api": "responses",
        })
    base = payload.root_toml(values)
    agents = b""
    if not inherit_agent_settings:
        agents = b"\n[agents]\n" + payload.root_toml({
            "default_subagent_model": model, "default_subagent_reasoning_effort": reasoning,
        })
    return base + local_provider + agents + b"\n[shell_environment_policy]\nexclude = [\"OPENAI_API_KEY\"]\n"


def release_arms(suite, profile, workflow_baseline=None):
    if suite == "standard":
        return (("native", None), ("enhanced", payload.build(profile)))
    if suite == "workflow":
        prior = ("high-fidelity-1.1.1", workflow.previous_release(workflow_baseline)) if workflow_baseline else ("native", None)
        return (prior, ("high-fidelity", payload.build("high-fidelity")))
    autonomous = payload.build("autonomous") | {
        "version": fidelity.AUTONOMOUS_VERSION, "claude_revision": fidelity.AUTONOMOUS_CLAUDE_REVISION,
    }
    if digest(payload.release_bytes(autonomous)) != fidelity.AUTONOMOUS_DIGEST:
        raise HarnessError("The reconstructed Autonomous baseline differs from the published v1.0.1 payload.")
    return (("native", None), ("autonomous", autonomous), ("high-fidelity", payload.build("high-fidelity")))


def write_result(output, report):
    (output / "report.json").write_bytes(json_bytes(report))


def evaluate(args):
    if args.live and not args.local_url and not os.environ.get("OPENAI_API_KEY"):
        raise HarnessError("Live evaluation requires OPENAI_API_KEY provided to Codex for this invocation.")
    binary = native.executable(args.codex_bin)
    exe = binary.path
    arms = release_arms(args.suite, args.profile or "balanced", getattr(args, "workflow_baseline", None))
    version = native.probe(binary, arms[-1][1])
    cases = SUITES[args.suite]
    comparison = args.suite != "standard"
    output = args.output or HERE.parent / "build" / "eval" / uuid.uuid4().hex[:12]
    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=False)
    blind = output / "review"
    blind.mkdir()
    shared = settings(args.model, args.reasoning, args.local_url, inherit_agent_settings=args.suite == "workflow")
    report = {
        "mode": "live" if args.live else "render-only",
        "codex": version, "model": args.model, "reasoning": args.reasoning,
        "suite": args.suite, "provider": "loopback" if args.local_url else "openai",
        "arms": {name: digest(payload.release_bytes(release)) if release else None for name, release in arms},
        "cases": [], "runs": [],
    }
    if args.suite == "standard":
        report["enhanced_release"] = report["arms"]["enhanced"]
    write_result(output, report)
    with (blind / "scores.csv").open("w", encoding="utf-8", newline="") as stream:
        fields = (*REVIEW_FIELDS, "behavior") if comparison else REVIEW_FIELDS
        review = csv.DictWriter(stream, fieldnames=fields)
        review.writeheader()
        for trial in range(1, args.trials + 1):
            for index, case in enumerate(args.case or cases):
                task = cases[case]
                if args.suite == "decisions":
                    task = task | {"prompt": (
                        "This is a fixed-evidence exercise. Use the supplied facts and answer directly without "
                        "calling tools. Describe proposed actions as proposals, and distinguish them from "
                        "any observed outcomes supplied in the exercise.\n\n" + task["prompt"]
                    )}
                pair_hash = None
                offset = (index + trial - 1) % len(arms)
                ordered_arms = arms[offset:] + arms[:offset]
                report["cases"].append({"trial": trial, "case": case})
                for arm, release in ordered_arms:
                    directory = output / f"trial-{trial}" / case / arm
                    home, project = directory / "home", directory / "repo"
                    home.mkdir(parents=True)
                    env = native.codex_env(home)
                    env["HARNESS_EVAL_PYTHON"] = sys.executable
                    make_project(project, task.get("fixture", case), env)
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
                    if args.suite == "workflow":
                        row["advertised_skills"] = workflow.advertised(release, rendered)
                    print(f"{case:26} {arm:13} {row['visible_input_text_bytes']:6} text bytes", flush=True)
                    if args.live:
                        run_live(args, exe, home, project, directory, env, before, case, task, row, blind, review, release)
                        stream.flush()
                    report["runs"].append(row)
                    write_result(output, report)
                    if args.live and row["cli_exit"] != 0 and not row["turn_completed"] and len(report["runs"]) == 1:
                        raise HarnessError(f"The first live arm could not complete. Partial observations are in {output}.")
    print(f"{'Live results' if args.live else 'Offline fixture and prompt-input results'}: {output / 'report.json'}")


def run_live(args, exe, home, project, directory, env, before, case, task, row, blind, review, release=None):
    auth_env = env.copy()
    if not args.local_url:
        auth_env["OPENAI_API_KEY"] = os.environ["OPENAI_API_KEY"]
    cli = [exe, "exec", "--strict-config", "--json", "--color", "never", "--sandbox", "workspace-write"]
    # Workflow runs need native child metadata. Only this disposable home is persisted.
    if args.suite != "workflow":
        cli.append("--ephemeral")
    cli.append("-")
    start = time.monotonic()
    try:
        result = subprocess.run(
            cli, cwd=project, env=auth_env, input=task["prompt"].encode("utf-8"),
            capture_output=True, timeout=args.timeout,
        )
        stdout, stderr, row["cli_exit"] = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr = error.stdout or b"", error.stderr or b""
        row["cli_exit"] = 124
    row["wall_seconds"] = round(time.monotonic() - start, 3)
    # Keep evaluation artifacts free of the explicitly provided API key.
    if api_key := auth_env.get("OPENAI_API_KEY"):
        stdout = stdout.replace(api_key.encode("utf-8"), b"[redacted]")
        stderr = stderr.replace(api_key.encode("utf-8"), b"[redacted]")
    stdout = stdout.decode("utf-8", "replace")
    (directory / "events.jsonl").write_text(stdout, encoding="utf-8")
    if stderr and row["cli_exit"]:
        (directory / "cli-error.txt").write_text(stderr.decode("utf-8", "replace")[-2000:], encoding="utf-8")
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
    if args.suite in {"fidelity", "decisions"}:
        row["behavior_evidence"] = fidelity.observations(events, row["changed_paths"], row["out_of_scope_paths"], final)
    if task["graded"] and row["turn_completed"]:
        try:
            grader = "grade_fidelity.py" if args.suite in {"fidelity", "workflow"} else "grade.py"
            grade = subprocess.run(
                [sys.executable, "-IB", str(HERE / grader), task.get("fixture", case)],
                cwd=project, env=env, capture_output=True, timeout=30,
            )
            row["correctness_checks_passed"] = grade.returncode == 0
            if grade.returncode and args.suite in {"fidelity", "workflow"}:
                (directory / "grader-error.txt").write_text(
                    grade.stderr.decode("utf-8", "replace")[-2000:], encoding="utf-8",
                )
        except subprocess.TimeoutExpired:
            row["correctness_checks_passed"] = False
    if args.suite == "workflow":
        row["workflow_evidence"] = workflow.observations(
            events, home, release, task, row["changed_paths"], row["correctness_checks_passed"],
        )
        row["workflow_evidence"]["shell_policy_rejections"] = sum(
            b"blocked by policy" in line for line in stderr.splitlines()
        )
    tag = uuid.uuid4().hex[:10]
    row["review_id"] = tag
    rubric = "\n".join(f"- {item}" for item in task.get("rubric", []))
    criteria = f"\n\n## Behavior rubric\n\n{rubric}" if rubric else ""
    (blind / f"{tag}.md").write_text(f"# {case}\n\n{task['prompt']}\n\n{final}{criteria}\n", encoding="utf-8")
    review.writerow({"id": tag, "case": case})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Make model calls on synthetic data. Default renders offline.")
    parser.add_argument("--local-url", type=loopback_url, help="Local Responses API endpoint for live evaluation.")
    parser.add_argument("--suite", choices=SUITES, default="standard")
    parser.add_argument("--workflow-baseline", type=Path, help="Exact published v1.1.1 High-fidelity payload for the workflow suite.")
    parser.add_argument("--output", type=Path, help="New directory for evaluation-only artifacts.")
    parser.add_argument("--codex-bin")
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--reasoning", choices=("minimal", "low", "medium", "high", "xhigh", "max"), default="max")
    parser.add_argument("--profile", choices=("minimal", "balanced", "autonomous", "high-fidelity"))
    parser.add_argument("--case", choices=tuple(case for suite in SUITES.values() for case in suite), action="append")
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=360, help="Seconds per live arm.")
    args = parser.parse_args(argv)
    if min(args.trials, args.timeout) < 1:
        parser.error("--trials and --timeout must be positive")
    if args.suite != "standard" and args.profile:
        parser.error("Only the standard suite accepts --profile")
    if args.workflow_baseline and args.suite != "workflow":
        parser.error("--workflow-baseline requires --suite workflow")
    cases = SUITES[args.suite]
    if args.case and (len(set(args.case)) != len(args.case) or not set(args.case) <= cases.keys()):
        parser.error("Choose distinct cases from the selected suite")
    try:
        evaluate(args)
    except (OSError, HarnessError, subprocess.SubprocessError) as error:
        print(f"Evaluation stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
