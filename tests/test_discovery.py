import contextlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import discovery
import native
import storage


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.home = self.root / "Codex home ü 東京"
        self.local = self.root / "Local AppData"
        self.running = []
        self.packages = []
        self.versions = {}
        self.broken_startup = set()
        self.probes = []
        self.enterContext(patch.dict(os.environ, {"PATH": "", "LOCALAPPDATA": str(self.local)}, clear=True))
        self.enterContext(patch.object(Path, "home", return_value=self.root / "user"))
        self.enterContext(patch.object(discovery, "process_paths", side_effect=lambda _: iter(self.running)))
        self.enterContext(patch.object(discovery, "windows_lines", side_effect=lambda _: self.packages))
        self.enterContext(patch.object(native, "run_codex", side_effect=self.probe_cli))

    def file(self, relative, version="0.174.0-alpha.17"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        self.versions[path] = version
        return path

    def probe_cli(self, path, args, home, project, **kwargs):
        self.probes.append((path, tuple(args)))
        self.assertNotEqual(self.home, home)
        self.assertEqual('cli_auth_credentials_store = "file"\n', (home / "config.toml").read_text(encoding="utf-8"))
        self.assertTrue(project.is_dir())
        if args == ["--version"]:
            version = self.versions[path]
            return subprocess.CompletedProcess(args, 0, f"codex-cli {version}\n", "")
        self.assertEqual(native.STARTUP_CONFIG, args)
        return subprocess.CompletedProcess(args, int(path in self.broken_startup), "", "")

    def select(self, value=None, *, system="Windows", home=None):
        with patch.object(native.platform, "system", return_value=system):
            return native.executable(value, home=home or self.home)

    def test_explicit_path_takes_precedence_over_the_environment_and_running_backend(self):
        self.running.append(self.file("OpenAI.Codex_new/app/resources/codex.exe"))
        override = self.file("overrides ü 東京/codex.exe", version="0.175.0")
        os.environ["CODEX_HARNESS_CODEX_BIN"] = str(self.file("alternate/codex.exe"))

        selected = self.select(str(override))

        self.assertEqual(native.Executable(override, "--codex-bin", "0.175.0"), selected)
        self.assertEqual({override}, {path for path, _ in self.probes})

    def test_explicit_command_name_is_resolved_from_path(self):
        override = self.file("bin with spaces/custom-codex.exe")
        os.environ.update(PATH=str(override.parent), PATHEXT=".EXE")
        selected = self.select("custom-codex")
        self.assertEqual((override, "--codex-bin"), (selected.path, selected.method))

    def test_explicit_environment_override_can_select_a_different_binary(self):
        override = self.file("override/codex.exe")
        self.running.append(self.file("OpenAI.Codex_new/app/resources/codex.exe"))
        os.environ["CODEX_HARNESS_CODEX_BIN"] = str(override)
        selected = self.select()
        self.assertEqual((override, "CODEX_HARNESS_CODEX_BIN"), (selected.path, selected.method))

    def test_broken_explicit_override_does_not_fall_back_to_desktop(self):
        self.running.append(self.file("OpenAI.Codex_new/app/resources/codex.exe"))
        self.assertRaisesRegex(storage.Incompatible, "--codex-bin", self.select, str(self.root / "missing.exe"))
        os.environ["CODEX_HARNESS_CODEX_BIN"] = str(self.root / "missing.exe")
        self.assertRaisesRegex(storage.Incompatible, "CODEX_HARNESS_CODEX_BIN", self.select)
        self.assertFalse(self.probes)

    def test_running_desktop_bundle_wins_over_stale_path_hint_and_relocated_cache(self):
        stale = self.file("Local AppData/OpenAI/Codex/bin/0123456789abcdef/codex.exe", version="0.162.0")
        active = self.file("WindowsApps/OpenAI.Codex_new/app/resources/codex.exe")
        gui = self.file("WindowsApps/OpenAI.Codex_new/app/Codex.exe")
        self.running.extend((stale, gui, active))
        os.environ.update(PATH=str(stale.parent), CODEX_CLI_PATH=str(stale))

        selected = self.select()

        self.assertEqual((active, "running Desktop backend"), (selected.path, selected.method))
        self.assertEqual({active}, {path for path, _ in self.probes})

    def test_invalid_cli_hint_and_unusable_path_candidate_allow_next_path_entry(self):
        wrong = self.file("wrong/codex.exe", version="unrelated")
        unusable = self.file("broken/codex.exe")
        good = self.file("npm shims/codex.cmd")
        self.broken_startup.add(unusable)
        os.environ.update(
            PATH=os.pathsep.join(map(str, (unusable.parent, good.parent))),
            PATHEXT=".EXE;.CMD",
            CODEX_CLI_PATH=str(wrong),
        )

        selected = self.select()

        self.assertEqual((good, "PATH"), (selected.path, selected.method))
        self.assertEqual([wrong, unusable, unusable, good, good], [path for path, _ in self.probes])

    def test_desktop_cli_environment_hint_without_a_running_backend(self):
        binary = self.file("runtime/codex.exe")
        os.environ["CODEX_CLI_PATH"] = str(binary)
        selected = self.select()
        self.assertEqual((binary, "CODEX_CLI_PATH"), (selected.path, selected.method))

    def test_registered_app_package_works_without_a_running_backend_or_path(self):
        binary = self.file("WindowsApps/OpenAI.Codex_current/app/resources/codex.exe")
        self.packages.append(str(binary.parents[2]))
        selected = self.select()
        self.assertEqual((binary, "registered Desktop package"), (selected.path, selected.method))

    def test_windows_package_directory_is_a_fallback_when_registration_is_unavailable(self):
        binary = self.file("Program Files/WindowsApps/OpenAI.Codex_current/app/resources/codex.exe")
        os.environ["ProgramFiles"] = str(self.root / "Program Files")
        selected = self.select()
        self.assertEqual((binary, "installed Desktop package"), (selected.path, selected.method))

    def test_win_runtime_cache_is_a_last_resort(self):
        binary = self.file("Local AppData/OpenAI/Codex/bin/0123456789abcdef/codex.exe")
        selected = self.select()
        self.assertEqual((binary, "Desktop runtime cache"), (selected.path, selected.method))

    def test_running_macos_bundle_is_discovered_without_starting_the_gui(self):
        gui = self.file("Applications/Codex.app/Contents/MacOS/Codex")
        binary = self.file("Applications/Codex.app/Contents/Resources/codex")
        self.running.extend((gui, binary))
        selected = self.select(system="Darwin")
        self.assertEqual((binary, "running Desktop backend"), (selected.path, selected.method))
        self.assertEqual({binary}, {path for path, _ in self.probes})

    def test_macos_user_app_bundle_works_with_the_app_closed(self):
        binary = self.file("user/Applications/Codex.app/Contents/Resources/codex")
        # Keep the system bundle lookup isolated from the test host.
        with patch.object(Path, "is_file", autospec=True, side_effect=lambda path: path == binary):
            selected = self.select(system="Darwin")
        self.assertEqual((binary, "Desktop app bundle"), (selected.path, selected.method))

    def test_linux_cli_uses_install_directory_or_selected_runtime_in_the_requested_home(self):
        binary = self.file("custom install/codex")
        os.environ["CODEX_INSTALL_DIR"] = str(binary.parent)
        selected = self.select(system="Linux")
        self.assertEqual((binary, "CODEX_INSTALL_DIR"), (selected.path, selected.method))

        os.environ.pop("CODEX_INSTALL_DIR")
        active = self.file("alternate home/packages/app-server-daemon/current/bin/codex")
        self.file("alternate home/packages/app-server-daemon/releases/0.165.0/bin/codex", version="0.165.0")
        selected = self.select(system="Linux", home=self.root / "alternate home")
        self.assertEqual((active, "selected Codex runtime"), (selected.path, selected.method))

    def test_codex_home_environment_selects_managed_daemon_on_linux(self):
        home = self.root / "alternate home"
        os.environ["CODEX_HOME"] = str(home)
        binary = self.file("alternate home/packages/app-server-daemon/releases/0.165.0/bin/codex")
        self.running.append(binary)
        with patch.object(native.platform, "system", return_value="Linux"):
            selected = native.executable()
        self.assertEqual((binary, "running managed Codex backend"), (selected.path, selected.method))

    def test_does_not_search_the_working_directory_for_an_implicit_executable(self):
        self.file("codex")
        os.environ["PATH"] = os.pathsep.join(("", "."))
        with contextlib.chdir(self.root):
            self.assertRaisesRegex(storage.Incompatible, "No usable Codex executable", self.select, system="Linux")
        self.assertFalse(self.probes)


if __name__ == "__main__":
    unittest.main()
