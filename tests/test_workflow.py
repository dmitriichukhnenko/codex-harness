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
