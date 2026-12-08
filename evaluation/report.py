"""Summarize paired results and optional blinded reviewer scores."""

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--review", type=Path, help="Filled review/scores.csv.")
    args = parser.parse_args()
    results = json.loads((args.directory / "report.json").read_text(encoding="utf-8"))
    manual = {}
    if args.review:
        with args.review.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                manual[row["id"]] = {
                    key: int(row[key]) for key in ("correctness", "adherence", "completion", "communication")
                    if row[key].strip()
                }
                if any(value not in {0, 1, 2} for value in manual[row["id"]].values()):
                    parser.error("Reviewer scores must be 0, 1, or 2.")
    print(f"{results['mode']} · {results['codex']} · {results['model']} · {results['reasoning']}")
    print("| Arm | Runs | Mean visible text bytes | Mean tool-definition bytes | Successful CLI turns | Grader passes | Out-of-scope paths | Mean reported input tokens | Human correctness / adherence / completion / communication |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    expected = {(entry["trial"], entry["case"]) for entry in results["cases"]}
    counts = {}
    for arm in ("native", "enhanced"):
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


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
