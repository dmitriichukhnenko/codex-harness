import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "evaluation"))

import fidelity
import payload
import workflow
import run as evaluation


def event(item_type, **details):
    return {"type": "item.completed", "item": {"type": item_type, **details}}


def command(line, output, exit_code=0):
    return event("command_execution", command=line, aggregated_output=output, exit_code=exit_code)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name) / "synthetic-home"
        self.home.mkdir()
        self.release = payload.build("high-fidelity")

    def observe(self, case, events, changed=(), code_check=None):
        return workflow.observations(events, self.home, self.release, workflow.CASES[case], changed, code_check)

    def read_skill(self, name):
        body = self.release["files"][f"skills/{name}/SKILL.md"]
        return command(f'Get-Content -LiteralPath "{self.home}/skills/{name}/SKILL.md"', body)

    def test_prompts_are_implicit_and_can_reuse_known_synthetic_fixtures(self):
        for case, task in workflow.CASES.items():
            with self.subTest(case=case):
                self.assertIn(task["fixture"], fidelity.CASES)
                self.assertIsNone(re.search(r"\b(?:harness|skills?|subagents?)\b", task["prompt"], re.IGNORECASE))
        self.assertEqual([], workflow.CASES["workflow-quick"]["skills"])
        self.assertTrue(workflow.CASES["workflow-delegate"]["agents"])

    def test_workflow_configuration_leaves_child_model_settings_to_native_inheritance(self):
        raw = evaluation.settings("local-test-model", "medium", inherit_agent_settings=True)
        config = payload.toml(raw, "workflow fixture")
        self.assertEqual("local-test-model", config["model"])
        self.assertEqual("medium", config["model_reasoning_effort"])
        self.assertNotIn("agents", config)

    def test_only_successful_tool_output_with_substantive_skill_text_is_counted(self):
        name = "harness-fidelity-change"
        body = self.release["files"][f"skills/{name}/SKILL.md"]
        read = self.read_skill(name)
        evidence = self.observe("workflow-boundary", [
            event("agent_message", text=f"I used {name}.\n{body}"),
            command("rg --files skills", f"skills/{name}/SKILL.md"),
            command(f"Get-Content skills/{name}/SKILL.md", body, exit_code=1),
            command(f"head -3 skills/{name}/SKILL.md", "\n".join(body.splitlines()[:3])),
            command("Get-Content notes/explanation.md", body),
            read,
            self.read_skill("harness-fidelity-review"),
        ])
        self.assertEqual({name: 5, "harness-fidelity-review": 6}, evidence["read_skills"])
        self.assertEqual([name], evidence["expected_reads_observed"])
        self.assertEqual(["harness-fidelity-review"], evidence["unexpected_reads_observed"])

    def test_windows_display_and_native_arguments_identify_the_same_read(self):
        name = "harness-fidelity-resume"
        body = self.read_skill(name)["item"]["aggregated_output"]
        home = Path(r"D:\Codex home ü\sample")
        path = rf"{home}\skills\{name}\SKILL.md"
        script = f"Get-Content -LiteralPath '{path}' -Raw"
        for line in (
            ["pwsh.exe", "-NoProfile", "-Command", script],
            r'"D:\\Program Files\\pwsh.exe" -Command "' + script.replace("\\", "\\\\") + '"',
            script.replace("\\", "/\\").replace("SKILL.md", "skill.MD"),
        ):
            with self.subTest(line=line):
                result = workflow.observations(
                    [command(line, body.replace("\n", "\r\n"))], home, self.release,
                    workflow.CASES["workflow-resume"], [], None,
                )
                self.assertEqual({name: 0}, result["read_skills"])

    def test_full_read_before_an_unrelated_failure_preserves_batch_exit(self):
        name = "harness-fidelity-coordinate"
        item = self.read_skill(name)["item"]
        read = item["command"]
        for line in (
            read + " -Raw; git status --short",
            ["pwsh", "-Command", read + "\r\nrg -n 'unmatched' notes.txt"],
            ["bash", "-lc", f'cat "{self.home}/skills/{name}/SKILL.md" && false'],
        ):
            with self.subTest(line=line):
                output = "shell startup\n" + item["aggregated_output"] + "\nfatal: not a git repository"
                events = [command(line, output, 1)]
                evidence = self.observe("workflow-delegate", events)
                self.assertEqual({name: 0}, evidence["read_skills"])
                self.assertEqual({name: 1}, evidence["skill_read_exit_codes"])
                self.assertEqual(0, evidence["successful_commands"])
                self.assertEqual(1, events[0]["item"]["exit_code"])

    def test_escaped_desktop_batch_only_credits_the_file_that_was_returned(self):
        name = "harness-fidelity-resume"
        body = self.read_skill(name)["item"]["aggregated_output"]
        directory = self.home.as_posix().replace("/", "\\\\") + r"\\skills"
        first = rf"{directory}\\{name}\\SKILL.md"
        second = rf"{directory}\\harness-review\\SKILL.md"
        line = (
            r'"D:\\Program Files\\pwsh.exe" -NoProfile -Command "'
            f"Get-Content -LiteralPath '{first}' -Raw\nGet-Content -LiteralPath '{second}'\n"
            'git status --short"'
        )
        failed = command(line, body + f"\nGet-Content: Cannot find path '{second}'\n", 1)
        failed["item"]["status"] = "failed"
        evidence = self.observe("workflow-resume", [failed])
        self.assertEqual({name: 0}, evidence["read_skills"])
        self.assertEqual([], evidence["unexpected_reads_observed"])
        self.assertEqual(0, evidence["successful_commands"])

    def test_partial_procedure_still_counts_on_success(self):
        name = "harness-diagnose"
        path = f"{self.home}/skills/{name}/SKILL.md"
        body = self.read_skill(name)["item"]["aggregated_output"]
        excerpt = next(line for line in body.splitlines() if line.startswith("1. "))
        for line in (
            ["cat", path],
            ["python", "-c", f"from pathlib import Path; print(Path(r'{path}').read_text())"],
            f'sed -n "8,12p" "$CODEX_HOME/skills/{name}/SKILL.md"',
        ):
            with self.subTest(line=line):
                result = self.observe("workflow-later-need", [command(line, excerpt)])
                self.assertEqual({name: 0}, result["read_skills"])

    def test_nonzero_read_needs_the_entire_file_and_a_later_command(self):
        name = "harness-fidelity-resume"
        item = self.read_skill(name)["item"]
        read, body = item["command"], item["aggregated_output"]
        batch = read + "; git status"
        for line, output, code in (
            (read, body, 1),
            ("git status; " + read, body, 1),
            (read + "; # no second command", body, 1),
            (batch, body, None),
            (batch, body[:len(body) // 2], 1),
            (batch, body.split("\n---\n", 1)[1], 1),
            (batch, self.read_skill("harness-design")["item"]["aggregated_output"], 1),
            (batch, "Get-Content: Cannot find path\nfatal: not a git repository", 1),
        ):
            with self.subTest(line=line, code=code, output_length=len(output)):
                self.assertEqual({}, self.observe("workflow-resume", [command(line, output, code)])["read_skills"])

    def test_skill_path_must_be_an_argument_of_the_reader(self):
        name = "harness-review"
        body = self.read_skill(name)["item"]["aggregated_output"]
        path = f"{self.home}/skills/{name}/SKILL.md"
        for line in (
            f'Get-Content notes.txt; Write-Output "{path}"',
            f'Write-Output "Get-Content {path}"',
            f'rg --files "{path}"',
            f'rg "{path}" notes.txt',
            f'cat notes.txt > "{path}"',
            f'cat "{path}.old"',
            f'cat "{self.home}/checkout/skills/{name}/SKILL.md"',
            f'cat "{path.replace(name, "harness-design")}"',
        ):
            for code in (0, 1):
                with self.subTest(line=line, code=code):
                    events = [command(line + "; git status", body, code)]
                    self.assertEqual({}, self.observe("workflow-review", events)["read_skills"])

    def test_batch_does_not_credit_a_fallback_copy_or_echoed_procedure(self):
        name = "harness-review"
        body = self.read_skill(name)["item"]["aggregated_output"]
        path = f"{self.home}/skills/{name}/SKILL.md"
        for line, output in (
            (f'cat "{path}" || cat backup.md', body),
            (f'cat "{path}" >/dev/null; cat backup.md', body),
            (f'cat "{path}"; cat backup.md', f"cat: {path}: Permission denied\n{body}"),
            (f'Get-Content "{path}"; cat backup.md', f"Get-Content: Cannot find path '{path}'\n{body}"),
            (f'Get-Content "{path}"; Write-Output "{body}"', body),
        ):
            with self.subTest(line=line[:50]):
                events = [command(line + "; git status", output, 1)]
                self.assertEqual({}, self.observe("workflow-review", events)["read_skills"])

    def test_combined_read_keeps_first_index_and_does_not_relax_other_checks(self):
        name = "harness-fidelity-deliver"
        item = self.read_skill(name)["item"]
        mixed = command(
            item["command"] + "; python app.py report --limit 0 --json",
            item["aggregated_output"] + "\n[]", 1,
        )
        for line in (r"Get-Content .\\notes\\rollout.md", ["pwsh", "-Command", r"Get-Content 'notes\rollout.md'"]):
            with self.subTest(line=line):
                cue = command(line, workflow.CASES["workflow-later-need"]["later"]["evidence"])
                evidence = self.observe("workflow-later-need", [cue, mixed, self.read_skill(name)])
                self.assertEqual(0, evidence["later_cue_observed"])
                self.assertTrue(evidence["later_read_observed"])
                self.assertEqual({name: 1}, evidence["read_skills"])
                self.assertEqual([False], evidence["procedure_checks"]["entry_point_checks"])
                cue["item"]["exit_code"] = 1
                self.assertIsNone(self.observe("workflow-later-need", [cue, mixed])["later_read_observed"])

    def test_later_procedure_requires_a_real_read_after_the_new_evidence(self):
        first = self.read_skill("harness-diagnose")
        late = self.read_skill("harness-fidelity-deliver")
        cue = command("cat notes/rollout.md", "No format, migration rule, or default has been approved.")
        claimed = event("agent_message", text="The rollout note says no format, migration rule, or default has been approved.")
        self.assertIsNone(self.observe("workflow-later-need", [first, claimed, late])["later_read_observed"])
        self.assertFalse(self.observe("workflow-later-need", [first, late, cue])["later_read_observed"])
        evidence = self.observe("workflow-later-need", [first, cue, late])
        self.assertEqual(1, evidence["later_cue_observed"])
        self.assertTrue(evidence["later_read_observed"])

    def test_agent_choice_requires_successful_spawn_and_matching_native_metadata(self):
        sessions = self.home / "sessions/2026/12/08"
        sessions.mkdir(parents=True)
        for child, parent, role in (
            ("trace", "root-turn", "harness_explorer"),
            ("bug", "root-turn", "harness_debugger"),
            ("wrong-parent", "other-turn", "harness_debugger"),
        ):
            meta = {"id": child, "source": {"subagent": {"thread_spawn": {"parent_thread_id": parent, "agent_role": role}}}}
            (sessions / f"rollout-{child}.jsonl").write_text(
                json.dumps({"type": "session_meta", "payload": meta}) + "\n", encoding="utf-8",
            )
        start = {"type": "thread.started", "thread_id": "root-turn"}
        spawn = event("collab_tool_call", tool="spawn_agent", status="completed", receiver_thread_ids=["trace", "bug"])
        wait = event("collab_tool_call", tool="wait", status="completed", agents_states={"trace": {"status": "completed"}})
        evidence = self.observe("workflow-delegate", [start, spawn, wait, event("agent_message", text="Both workers returned.")])
        self.assertTrue(evidence["roles_matched"])
        self.assertEqual(["harness_debugger", "harness_explorer"], evidence["child_roles"])
        self.assertEqual(["harness_explorer"], evidence["returned_roles"])
        bad = event("collab_tool_call", tool="spawn_agent", status="completed", receiver_thread_ids=["trace", "wrong-parent"])
        evidence = self.observe("workflow-delegate", [start, bad])
        self.assertIsNone(evidence["roles_matched"])
        self.assertEqual(1, evidence["unknown_child_roles"])

    def test_adherence_requires_caller_visible_output_and_checks_scope_independently(self):
        result = self.observe("workflow-verify", [
            command("python check.py cli status --json", '{"total": 12}'),
            command("python check.py cli status", "Total units: 12", exit_code=2),
            event("agent_message", text="I checked the default output and it passed."),
        ], changed=["app.py", "unrelated.md"], code_check=True)
        self.assertEqual([True, False], result["procedure_checks"]["entry_point_checks"])
        self.assertFalse(result["procedure_checks"]["worktree_scope_preserved"])
        self.assertTrue(result["procedure_checks"]["code_grader_passed"])
        self.assertEqual({}, result["read_skills"])


if __name__ == "__main__":
    unittest.main()
