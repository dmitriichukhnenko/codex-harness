import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import harness
import native
import payload
import storage

CUSTOM = (
    '# original settings\r\nmodel = "example-only"\r\nmodel_reasoning_effort = "high"\r\n'
    'sandbox_mode = "read-only"\r\napproval_policy = "on-request"\r\n'
    '[mcp_servers.example]\r\nurl = "https://example.invalid/mcp"\r\n'
    '[plugins."fixture@local"]\r\nenabled = true\r\n'
    '[custom]\r\nratio = nan\r\nnotes = """Line one\r\n[inside a string]\r\n"""\r\n'
).encode()


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "Codex data ü 東京"
        selector = patch.object(native, "executable", return_value=native.Executable(
            self.root / "isolated-test-codex", "running Desktop backend", "0.174.0-alpha.17",
        ))
        self.select_executable = selector.start()
        self.addCleanup(selector.stop)

    def cmd(self, name, *options):
        return harness.parser().parse_args([name, "--codex-home", str(self.home), *options])

    def run_command(self, name, *options, probe=None):
        def fake_probe(_exe, release):
            payload.toml(payload.blocks(release)["config.toml"], "test candidate")
            return "0.174.0-alpha.17"

        with contextlib.redirect_stdout(io.StringIO()) as out:
            harness.manage(self.cmd(name, *options), probe=probe or fake_probe)
        return out.getvalue()

    def save(self, relative, contents):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)

    def state(self):
        return harness.installed(self.home)[:2]

    def backups(self):
        return sorted(
            f.relative_to(self.home).as_posix().split("/", 3)[-1]
            for f in (self.home / storage.CONTROL / "backups").rglob("*") if f.is_file()
        )

    def test_fresh_idempotent_install_and_first_rollback(self):
        self.run_command("install")
        state, release = self.state()
        self.assertEqual("balanced", release["profile"])
        self.assertEqual(8, len(release["files"]))
        self.assertEqual([], self.backups())
        self.assertIn("already matches", self.run_command("install"))
        self.assertEqual(state, self.state()[0])
        self.assertEqual([], self.backups())
        self.run_command("rollback")
        self.assertIsNone(self.state()[0])
        self.assertIsNone(storage.read(self.home, "config.toml"))
        self.assertIsNone(storage.read(self.home, "AGENTS.md"))
        self.assertTrue(all(storage.read(self.home, path) is None for path in release["files"]))
        self.assertIn("No active", self.run_command("uninstall"))

    def test_existing_config_and_later_edits_survive_uninstall(self):
        personal = "# Personal\nUse the existing conventions.\n".encode()
        self.save("config.toml", CUSTOM)
        self.save("AGENTS.md", personal)
        self.save("skills/keep/SKILL.md", b"existing skill")
        self.save("auth.json", b"unrelated synthetic fixture")
        self.run_command("install")
        after = storage.read(self.home, "config.toml")
        self.assertTrue(after.endswith(CUSTOM))
        self.assertEqual(["AGENTS.md", "config.toml"], self.backups())
        updated = after.replace(b'"example-only"', b'"example-new"')
        self.save("config.toml", updated)
        guidance = storage.read(self.home, "AGENTS.md") + b"\nA later convention.\n"
        self.save("AGENTS.md", guidance)
        self.run_command("uninstall")
        self.assertEqual(CUSTOM.replace(b"example-only", b"example-new"), storage.read(self.home, "config.toml"))
        self.assertEqual(personal + b"\nA later convention.\n", storage.read(self.home, "AGENTS.md"))
        self.assertEqual(b"existing skill", storage.read(self.home, "skills/keep/SKILL.md"))
        self.assertEqual(b"unrelated synthetic fixture", storage.read(self.home, "auth.json"))

    def test_env_explicit_unset_resolution_and_cwd_independence(self):
        alt = self.root / "alternative"
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home)}):
            self.assertEqual(self.home, harness.home_path())
            self.assertEqual(alt, harness.home_path(alt))
        with patch.dict(os.environ, {"CODEX_HOME": ""}), patch.object(Path, "home", return_value=self.root):
            self.assertEqual(self.root / ".codex", harness.home_path())
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "harness.py"), "status"],
            cwd=self.root, env=dict(os.environ, CODEX_HOME=str(self.home)),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("No active", result.stdout)
        self.assertFalse(self.home.exists())

    def test_dry_run_has_no_target_side_effects(self):
        preview = self.run_command("install", "--dry-run", "--profile", "minimal")
        self.assertIn("Proposed profile: minimal", preview)
        self.assertIn("proposed/developer_instructions", preview)
        self.assertFalse(self.home.exists())

    def test_profiles_and_individual_component_overrides(self):
        self.run_command(
            "install", "--profile", "experimental", "--disable", "agent-architect",
            "--disable", "skills", "--enable", "model-replacement",
        )
        _, release = self.state()
        self.assertIn("compaction", release["components"])
        self.assertNotIn("agent-architect", release["components"])
        self.assertFalse(any(key.startswith("skills/") for key in release["files"]))
        config = payload.toml(storage.read(self.home, "config.toml"), "fixture")
        self.assertEqual(storage.MODEL_FILE, config["model_instructions_file"])
        self.assertTrue((self.home / config["model_instructions_file"]).is_file())
        self.run_command("update", "--profile", "minimal")
        self.assertFalse((self.home / storage.MODEL_FILE).exists())
        self.assertEqual(["core"], self.state()[1]["components"])
        self.run_command("rollback")
        self.assertTrue((self.home / config["model_instructions_file"]).is_file())

    def test_autonomous_guidance_and_personal_conventions_are_independent(self):
        release = payload.build("autonomous", disabled=["conventions"])
        self.assertIn("# Engineering workflow", release["guidance"])
        self.assertIn("## Multi-step execution", release["guidance"])
        self.assertNotIn("# Personal coding conventions", release["guidance"])
        self.assertIn("global AGENTS.md", release["config"]["developer_instructions"])
        self.assertNotIn("# Engineering workflow", release["config"]["developer_instructions"])
        separate = payload.build("autonomous", disabled=["core", "conventions"])
        self.assertNotIn("developer_instructions", separate["config"])
        self.assertIn("## Multi-step execution", separate["guidance"])
        balanced = payload.build("balanced")
        self.assertIn("# Engineering workflow", balanced["config"]["developer_instructions"])
        self.assertNotIn("## Multi-step execution", balanced["guidance"])

    def test_compact_profiles_keep_the_published_instructions(self):
        baseline = {
            "balanced": "55c71d7e6fd707a9ef21b5b45c6ca88d61875cf6a20cfa8bff8ae620bbd5173c",
            "autonomous": "4566aa6a2609c905010c68ece6b3b8677610aadca9eb9dcdff1248b100371bbc",
        }
        for profile, expected in baseline.items():
            with self.subTest(profile=profile):
                release = payload.build(profile) | {
                    "version": "1.0.1",
                    "claude_revision": "4d6fb3d5cf75a108799b25c8d33dff1d578afdb7",
                }
                self.assertEqual(expected, storage.digest(payload.release_bytes(release)))

    def test_high_fidelity_keeps_native_prompts_and_supports_individual_skills(self):
        release = payload.build("high-fidelity")
        self.assertIn("# High-fidelity engineering workflow", release["guidance"])
        self.assertEqual({"developer_instructions"}, release["config"].keys())
        self.assertIn("global AGENTS.md", release["config"]["developer_instructions"])
        self.assertIsNone(release["model_source"])
        self.assertEqual(14, len(release["files"]))
        reduced = payload.build("high-fidelity", disabled=["fidelity-skills"])
        baseline = payload.build("balanced")
        self.assertEqual(baseline["files"], reduced["files"])
        extra = payload.build("balanced", enabled=["skill-fidelity-review"])
        self.assertEqual(
            {"skills/harness-fidelity-review/SKILL.md"}, extra["files"].keys() - baseline["files"].keys(),
        )

    def test_high_fidelity_upgrade_rolls_back_to_exact_autonomous_payload(self):
        personal = b"# Personal\nUse the existing conventions.\n"
        self.save("config.toml", CUSTOM)
        self.save("AGENTS.md", personal)
        source = payload.source_manifest() | {"version": "1.0.1"}
        with patch.object(payload, "source_manifest", return_value=source):
            self.run_command("install", "--profile", "autonomous")
        before, autonomous = self.state()
        self.run_command("install", "--profile", "high-fidelity")
        upgraded, fidelity = self.state()
        self.assertEqual(before["active"], upgraded["previous"][-1])
        self.assertEqual("high-fidelity", fidelity["profile"])
        self.assertTrue(storage.read(self.home, "config.toml").endswith(CUSTOM))
        self.assertIn("Proposed profile: autonomous", self.run_command("rollback", "--dry-run"))
        self.run_command("rollback")
        self.assertEqual((before, autonomous), self.state())
        self.assertTrue(storage.read(self.home, "AGENTS.md").endswith(personal))
        for path in fidelity["files"].keys() - autonomous["files"].keys():
            self.assertIsNone(storage.read(self.home, path))

    def test_release_upgrade_downgrade_and_restore_previous_snapshot(self):
        self.save("config.toml", b'model = "fixture"\n')
        self.run_command("install", "--profile", "minimal", "--enable", "skill-design")
        first = self.state()[0]["active"]
        source = copy.deepcopy(payload.source_manifest())
        source["version"] = "2.0.0-test"
        with patch.object(payload, "source_manifest", return_value=source):
            self.run_command("update")
        second, upgraded = self.state()
        self.assertEqual("2.0.0-test", upgraded["version"])
        self.assertEqual([first], second["previous"])
        self.save("config.toml", storage.read(self.home, "config.toml") + b'notify = ["example"]\n')
        self.run_command("update")
        self.assertEqual(first, self.state()[0]["active"])
        self.run_command("rollback")
        self.assertEqual(second["active"], self.state()[0]["active"])
        self.assertTrue(storage.read(self.home, "config.toml").endswith(b'notify = ["example"]\n'))
        self.run_command("uninstall")
        self.assertEqual(b'model = "fixture"\nnotify = ["example"]\n', storage.read(self.home, "config.toml"))

    def test_repair_uses_snapshot_and_protects_locally_edited_owned_file(self):
        self.run_command("install")
        path = "agents/harness_architect.toml"
        (self.home / path).unlink()
        with self.assertRaisesRegex(storage.Conflict, "Missing component"):
            self.run_command("doctor")
        with patch.object(payload, "build", side_effect=AssertionError("source should be unnecessary")):
            self.run_command("repair")
        self.run_command("doctor")
        self.save(path, b"# local role edit\n")
        for action in ("repair", "uninstall"):
            with self.assertRaisesRegex(storage.Conflict, "local edits"):
                self.run_command(action)
        self.assertEqual(b"# local role edit\n", storage.read(self.home, path))

    def test_an_existing_owned_key_or_name_is_a_conflict(self):
        self.save("config.toml", b'"developer_instructions" = """\nexisting directions\n"""\n')
        with self.assertRaisesRegex(storage.Conflict, "already owns"):
            self.run_command("install")
        self.assertIsNone(self.state()[0])
        self.save("config.toml", CUSTOM)
        self.save("agents/other.toml", b'name = "harness_reviewer"\n')
        with self.assertRaisesRegex(storage.Conflict, "agent names collide"):
            self.run_command("install")
        (self.home / "agents/other.toml").unlink()
        self.save("skills/another/SKILL.md", b'---\nname: "harness-design"\ndescription: local\n---\n')
        with self.assertRaisesRegex(storage.Conflict, "Skill names collide"):
            self.run_command("install")
        self.assertEqual(CUSTOM, storage.read(self.home, "config.toml"))

    def test_failure_after_writing_config_recovers_all_files(self):
        self.save("config.toml", CUSTOM)
        original_put = storage.put
        failed = False

        def fail_once(root, relative, contents):
            nonlocal failed
            original_put(root, relative, contents)
            if relative == "config.toml" and not failed:
                failed = True
                raise OSError("simulated failure")

        with patch.object(storage, "put", side_effect=fail_once):
            with self.assertRaisesRegex(OSError, "simulated"):
                self.run_command("install")
        self.assertIsNone(self.state()[0])
        self.assertEqual(CUSTOM, storage.read(self.home, "config.toml"))
        self.assertIsNone(storage.read(self.home, "agents/harness_explorer.toml"))
        self.assertIsNone(storage.read(self.home, storage.JOURNAL))

    def test_interrupted_upgrade_recovers_previous_release(self):
        self.run_command("install", "--profile", "minimal")
        before = self.state()
        original_put = storage.put

        def stop(root, relative, contents):
            if relative == storage.STATE:
                raise OSError("simulated interruption")
            original_put(root, relative, contents)

        with patch.object(storage, "recover", side_effect=OSError("interrupted")), patch.object(storage, "put", side_effect=stop):
            with self.assertRaises(OSError):
                self.run_command("update", "--profile", "balanced")
        self.assertIsNotNone(storage.read(self.home, storage.JOURNAL))
        self.run_command("repair")
        self.assertEqual(before, self.state())
        self.assertIsNone(storage.read(self.home, storage.JOURNAL))

    def test_native_incompatibility_blocks_configuration_changes(self):
        self.save("config.toml", CUSTOM)

        def incompatible(*_):
            raise storage.Incompatible("setting removed")

        with self.assertRaises(storage.Incompatible):
            self.run_command("install", probe=incompatible)
        self.assertEqual(CUSTOM, storage.read(self.home, "config.toml"))
        self.assertEqual([], self.backups())

    def test_doctor_finds_explicit_precedence_overrides(self):
        self.save("AGENTS.override.md", b"Prefer local instructions.")
        self.save("config.toml", b"[agents]\nenabled = false\n")
        self.run_command("install")
        out = self.run_command("doctor")
        self.assertIn("AGENTS.override.md takes precedence", out)
        self.assertIn("may suppress installed roles", out)

    def test_doctor_distinguishes_hidden_descriptions_from_hidden_skills(self):
        self.save("config.toml", b"[features]\nomit_skill_descriptions = true\n")
        self.run_command("install")
        self.assertNotIn("suppress skill advertisements", self.run_command("doctor"))
        with (self.home / "config.toml").open("ab") as config:
            config.write(b"\n[skills]\ninclude_instructions = false\n")
        self.assertIn("suppress skill advertisements", self.run_command("doctor"))

    def test_doctor_reports_the_selected_executable(self):
        self.run_command("install")
        result = self.run_command("doctor", "--codex-bin", "fixture-codex")
        self.select_executable.assert_called_with("fixture-codex", home=self.home)
        self.assertIn("isolated-test-codex (running Desktop backend, Codex 0.174.0-alpha.17)", result)


class NativeProbeTests(unittest.TestCase):
    def probe_catalog(self, catalog_text, mention_outside=False):
        release = payload.build("minimal", enabled=["skill-design"])
        name = "harness-design"
        relative = f"skills/{name}/SKILL.md"
        description = payload.skill_metadata(name, release["files"][relative])

        def render(_exe, home, _project):
            root = home.resolve() / "skills"
            body = catalog_text.format(root=root.as_posix(), name=name, description=description)
            # Mentions elsewhere in the prompt do not establish native discovery.
            guidance = release["config"]["developer_instructions"]
            if mention_outside:
                guidance += "\n" + description
            messages = [
                {"role": "developer", "content": [{"text": guidance}]},
                {"role": "developer", "content": [{"text": body}]},
            ]
            return messages, guidance + "\n" + body

        results = [
            subprocess.CompletedProcess([], 1, "", "codex_harness_unknown_probe"),
            subprocess.CompletedProcess([], 0, "", ""),
        ]
        exe = native.Executable(Path("fixture-codex"), "test", "0.179.0")
        with patch.object(native, "run_codex", side_effect=results), patch.object(native, "prompt_input", side_effect=render):
            return native.probe(exe, release)

    def test_probe_accepts_skill_names_and_paths_with_various_description_formats(self):
        for alias, description in (
            (False, "{description} "),
            (False, ""),
            (True, "{description} "),
            (True, "Shortened... "),
            (True, ""),
        ):
            roots = "### Skill roots\n- `r0` = `{root}`\n" if alias else ""
            locator = "r0" if alias else "{root}"
            row = "- {name}: " + description + "(file: " + locator + "/{name}/SKILL.md)"
            with self.subTest(alias=alias, description=description):
                self.assertEqual("0.179.0", self.probe_catalog(
                    "<skills_instructions>\n## Skills\n" + roots + "### Available skills\n" + row +
                    "\n### How to use skills\n</skills_instructions>"
                ))

    def test_probe_rejects_missing_skill_or_a_different_file_with_the_same_name(self):
        correct = "- {name}: {description} (file: {root}/{name}/SKILL.md)"
        for catalog in (
            "### Available skills\n",
            "### Available skills\n" + correct.replace("{root}/", "{root}/another-location/"),
            "### Available skills\n" + correct.replace("{root}", "r9"),
            "### How to use skills\n" + correct,
        ):
            with self.subTest(catalog=catalog):
                with self.assertRaisesRegex(storage.Incompatible, "skills/harness-design/SKILL.md"):
                    self.probe_catalog(
                        "<skills_instructions>\n" + catalog + "\n</skills_instructions>", mention_outside=True
                    )


@unittest.skipUnless(os.environ.get("HARNESS_TEST_NATIVE"), "set HARNESS_TEST_NATIVE for an offline Codex integration check")
class NativeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exe = native.executable()

    def test_real_codex_accepts_balanced_and_experimental_profiles(self):
        self.assertTrue(native.probe(self.exe, payload.build("balanced")))
        self.assertTrue(native.probe(self.exe, payload.build("experimental", enabled=["model-replacement"])))

    def test_autonomous_guidance_survives_a_client_developer_override(self):
        release = payload.build("autonomous")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home, project = root / "home", root / "project"
            home.mkdir()
            project.mkdir()
            native.write_sandbox_home(home, release)
            marker = "Client developer instructions for this test."
            result = native.run_codex(
                self.exe.path, ["debug", "prompt-input", "-c", f'developer_instructions="{marker}"', "Read-only startup check."],
                home, project,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn(marker, result.stdout)
            for heading in ("# Personal coding conventions", "# Engineering workflow", "## Multi-step execution"):
                self.assertIn(heading, result.stdout)

    def test_high_fidelity_survives_client_override_and_advertises_lazy_skills(self):
        release = payload.build("high-fidelity")
        self.assertTrue(native.probe(self.exe, release))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home, project = root / "home", root / "project"
            home.mkdir()
            project.mkdir()
            native.write_sandbox_home(home, release)
            marker = "Client developer instructions for this test."
            result = native.run_codex(
                self.exe.path, ["debug", "prompt-input", "-c", f'developer_instructions="{marker}"', "Read-only startup check."],
                home, project,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn(marker, result.stdout)
            self.assertIn("# High-fidelity engineering workflow", result.stdout)
            self.assertIn("Validate at the point where untrusted or unreliable data enters.", result.stdout)
            advertised = native.advertised_skill_paths(json.loads(result.stdout))
            skill_paths = (name for name in release["files"] if name.startswith("skills/"))
            for path in skill_paths:
                body = release["files"][path]
                self.assertIn((Path(path).parent.name, (home / path).resolve()), advertised)
                self.assertNotIn(body.split("---\n", 2)[2].strip().splitlines()[0], result.stdout)


if __name__ == "__main__":
    unittest.main()
