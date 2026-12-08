"""Summarize matched results and optional blinded reviewer scores."""

import argparse
import csv
import json
import sys
from pathlib import Path
from statistics import mean


def fraction(results):
    values = [value for value in results if value is not None]
    return f"{sum(values)}/{len(values)}" if values else "—"


def average(results):
    values = [value for value in results if value is not None]
    return f"{mean(values):.1f}" if values else "—"


def report_workflow(results, arms, manual):
    print("\n| Case | Arm | Advertised skills | Expected skill reads | Other skill reads | Later read | Roles matched | CLI checks | Mean commands | Shell policy rejections | Behavior score (0–2) |")
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for case in dict.fromkeys(entry["case"] for entry in results["cases"]):
        for arm in arms:
            rows = [row for row in results["runs"] if row["case"] == case and row["arm"] == arm]
            evidence = [row["workflow_evidence"] for row in rows if "workflow_evidence" in row]
            expected_reads = sum(len(item["expected_skills"]) for item in evidence)
            actual_reads = sum(len(item["expected_reads_observed"]) for item in evidence)
            values = [
                case, arm, average(len(row["advertised_skills"]) for row in rows),
                f"{actual_reads}/{expected_reads}" if expected_reads else "—",
                average(len(item["unexpected_reads_observed"]) for item in evidence),
                fraction(item["later_read_observed"] for item in evidence),
                fraction(item["roles_matched"] for item in evidence if item["expected_roles"]),
                fraction(check for item in evidence for check in item["procedure_checks"]["entry_point_checks"]),
                average(item["command_events"] for item in evidence),
                sum(item.get("shell_policy_rejections", 0) for item in evidence) if evidence else "—",
                average(manual.get(row.get("review_id"), {}).get("behavior") for row in rows),
            ]
            print("| " + " | ".join(values) + " |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--review", type=Path, help="Filled review/scores.csv.")
    args = parser.parse_args()
    results = json.loads((args.directory / "report.json").read_text(encoding="utf-8"))
    comparison = results.get("suite") in {"fidelity", "decisions"}
    arms = ("native", "autonomous", "high-fidelity") if comparison else ("native", "enhanced")
    if results.get("suite") == "workflow":
        prior = "high-fidelity-1.1.1" if "high-fidelity-1.1.1" in results["arms"] else "native"
        arms = (prior, "high-fidelity")
    manual = {}
    if args.review:
        with args.review.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                manual[row["id"]] = {
                    key: int(row[key])
                    for key in ("correctness", "adherence", "completion", "communication", "behavior")
                    if row.get(key, "").strip()
                }
                if any(value not in {0, 1, 2} for value in manual[row["id"]].values()):
                    parser.error("Reviewer scores must be 0, 1, or 2.")
    print(f"{results['mode']} · {results['codex']} · {results['model']} · {results['reasoning']}")
    print("| Arm | Runs | Mean visible text bytes | Mean tool-definition bytes | Successful CLI turns | Grader passes | Out-of-scope paths | Mean reported input tokens | Human correctness / adherence / completion / communication |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    expected = {(entry["trial"], entry["case"]) for entry in results["cases"]}
    counts = {}
    for arm in arms:
        rows = [row for row in results["runs"] if row["arm"] == arm]
        scored = [manual.get(row.get("review_id"), {}) for row in rows]
        counts[arm] = {(row["trial"], row["case"]) for row in rows}
        human = " / ".join(
            average(row.get(key) for row in scored)
            for key in ("correctness", "adherence", "completion", "communication")
        )
        metrics = [
            arm, len(rows), average(row["visible_input_text_bytes"] for row in rows),
            average(row["tool_definition_bytes"] for row in rows),
            fraction(row["turn_completed"] and row.get("cli_exit") == 0 if "turn_completed" in row else None for row in rows),
            fraction(row.get("correctness_checks_passed") for row in rows),
            sum(len(row.get("out_of_scope_paths", [])) for row in rows) if results["mode"] == "live" else "—",
            average((row.get("reported_turn_usage") or {}).get("input_tokens") for row in rows), human,
        ]
        print("| " + " | ".join(map(str, metrics)) + " |")
    if any(seen != expected for seen in counts.values()):
        print("At least one comparison arm is incomplete.")
    if results.get("suite") == "workflow":
        report_workflow(results, arms, manual)
    if comparison and results["mode"] == "live":
        print("\n| Case | Arm | Grader passes | Unchanged tree | Mean commands | Mean direct CLI calls | Mean observed spawns / completed reports | Behavior score (0–2) |")
        print("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for case in dict.fromkeys(entry["case"] for entry in results["cases"]):
            for arm in arms:
                rows = [row for row in results["runs"] if row["case"] == case and row["arm"] == arm]
                evidence = [row["behavior_evidence"] for row in rows if row.get("turn_completed") and "behavior_evidence" in row]
                judged = [manual.get(row.get("review_id"), {}).get("behavior") for row in rows]
                values = [
                    case, arm, fraction(row.get("correctness_checks_passed") for row in rows),
                    fraction(item["worktree_unchanged"] for item in evidence),
                    average(item["commands"] for item in evidence),
                    average(len(item["cli_invocations"]) for item in evidence),
                    average(item["observed_spawn_calls"] for item in evidence) + " / "
                    + average(item["observed_completed_child_reports"] for item in evidence),
                    average(judged),
                ]
                print("| " + " | ".join(values) + " |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
