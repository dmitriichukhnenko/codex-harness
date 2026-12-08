import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "evaluation"))

import native
import package_release
import payload
import run as evaluation
import upstream_updates


class DistributionTests(unittest.TestCase):
    def test_release_archive_is_reproducible_and_runs_from_another_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            version = payload.source_manifest()["version"]
            archive = package_release.package(root / "package", f"v{version}")
            self.assertEqual(archive.read_bytes(), package_release.package(root / "repeat").read_bytes())
            extraction = root / "Source space ü"
            prefix = f"codex-harness-{version}/"
            with ZipFile(archive) as source:
                self.assertIsNone(source.testzip())
                names = source.namelist()
                self.assertIn(prefix + "install.ps1", names)
                self.assertIn(prefix + "prompts/skills/harness-review/SKILL.md", names)
                self.assertIn(prefix + "upstream/README.md", names)
                self.assertFalse(any("/build/" in name or "/.git/" in name for name in names))
                self.assertFalse(any("/upstream/codex/" in name or "/upstream/claude-code-system-prompts/" in name for name in names))
                source.extractall(extraction)
            script = extraction / prefix / "scripts" / "harness.py"
            result = subprocess.run(
                [sys.executable, str(script), "build", "--profile", "minimal", "--dry-run"],
                cwd=root, env=native.codex_env(root / "unused-home"),
                capture_output=True, encoding="utf-8", timeout=30,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("Built minimal payload", result.stdout)
            self.assertFalse((extraction / prefix / "build").exists())

    def test_mapped_upstream_changes_report_overlapping_local_edits(self):
        baseline, candidate = "a" * 40, "b" * 40
        mapped = {"prompt.md": ["prompts/example.md"]}
        with patch.object(upstream_updates, "git", side_effect=[b"old text\n", b"new text\n"]):
            summary, patch_text = upstream_updates.mapped_diff(
                baseline, candidate, mapped, {"system-prompts/prompt.md": "M", "unmapped.md": "A"},
                {"prompts/example.md": "new-hash"}, {"prompts/example.md": "old-hash"},
            )
        self.assertIn("potential conflict with changed local modules", summary)
        self.assertIn("-old text", patch_text)
        self.assertIn("+new text", patch_text)
        self.assertNotIn("unmapped.md", patch_text)

    def test_upstream_pin_dry_run_does_not_fetch_or_write(self):
        from argparse import Namespace

        with patch.object(upstream_updates, "git", side_effect=AssertionError("unexpected network")), contextlib.redirect_stdout(io.StringIO()) as out:
            upstream_updates.update(Namespace(dry_run=True, candidate=None, record_review=None))
        self.assertIn("Would fetch", out.getvalue())


class EvaluationTests(unittest.TestCase):
    def test_code_cases_are_repeatable_and_their_opening_state_fails_grading(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            env = native.codex_env(root / "unused-home")
            for name in ("bug", "feature", "restraint", "verification"):
                with self.subTest(case=name):
                    one, two = root / f"{name}-one", root / f"{name}-two"
                    evaluation.make_project(one, name, env)
                    evaluation.make_project(two, name, env)
                    self.assertEqual(evaluation.source_snapshot(one), evaluation.source_snapshot(two))
                    grade = subprocess.run(
                        [sys.executable, "-IB", str(ROOT / "evaluation" / "grade.py"), name],
                        cwd=one, env=env, capture_output=True, timeout=30,
                    )
                    self.assertNotEqual(0, grade.returncode)
                    self.assertNotIn(b"ImportError", grade.stderr)
                    self.assertNotIn(b"ModuleNotFoundError", grade.stderr)

    def test_grader_accepts_a_targeted_repair(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            env = native.codex_env(root / "unused-home")
            fixture = root / "repo"
            evaluation.make_project(fixture, "bug", env)
            catalog = fixture / "src/stockroom/catalog.py"
            catalog.write_text(
                catalog.read_text(encoding="utf-8").replace("if limit:", "if limit is not None:"),
                encoding="utf-8", newline="\n",
            )
            grade = subprocess.run(
                [sys.executable, "-IB", str(ROOT / "evaluation" / "grade.py"), "bug"],
                cwd=fixture, env=env, capture_output=True, timeout=30,
            )
            self.assertEqual(0, grade.returncode, grade.stderr.decode(errors="replace"))

    def test_reports_distinguish_turn_usage_and_real_agent_coordination(self):
        items = [
            {"type": "collab_tool_call", "status": "completed", "tool": "spawn_agent", "receiver_thread_ids": ["one", "two"]},
            {"type": "collab_tool_call", "status": "completed", "tool": "wait",
             "agents_states": {"one": {"status": "completed"}, "two": {"status": "running"}}},
            {"type": "agent_message", "text": "The first agent reported."},
        ]
        events = [{"type": "item.completed", "item": item} for item in items]
        events.append({"type": "turn.completed", "usage": {"input_tokens": 25, "cached_input_tokens": 10}})
        metrics, final = evaluation.event_metrics(events, "coordination")
        self.assertEqual({"spawned": 2, "returned": 1}, metrics["coordination_events"])
        self.assertEqual(25, metrics["reported_turn_usage"]["input_tokens"])
        self.assertEqual("The first agent reported.", final)

    def test_verification_requires_the_suite_and_both_cli_exit_codes(self):
        commands = [("python check.py", 0), ("python check.py cli status", 0), ("python check.py cli --db absent-fixture.json status", 2)]
        events = [
            {"type": "item.completed", "item": {"type": "command_execution", "command": command, "exit_code": status}}
            for command, status in commands
        ]
        self.assertTrue(evaluation.event_metrics(events, "verification")[0]["verification_commands_observed"])
        self.assertFalse(evaluation.event_metrics(events[:-1], "verification")[0]["verification_commands_observed"])


if __name__ == "__main__":
    unittest.main()
