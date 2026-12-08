"""Find Codex executables without changing the host environment."""

import os
import subprocess
from pathlib import Path


def env_path(name):
    value = os.path.expandvars(os.environ.get(name, "").strip().strip('"'))
    try:
        return Path(value).expanduser() if value else None
    except RuntimeError:
        return None


def named_paths(value, system):
    """Resolve an explicit path or a command name from explicit PATH entries."""
    name = os.path.expandvars(value.strip().strip('"'))
    if not name:
        return
    try:
        path = Path(name).expanduser()
    except RuntimeError:
        return
    if path.is_absolute() or os.path.dirname(name):
        yield path
        return
    extensions = ("",)
    if system == "Windows" and not path.suffix:
        pathext = os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD"
        extensions = tuple(suffix.strip() for suffix in pathext.lower().split(";") if suffix.strip())
    for entry in os.get_exec_path():
        entry = Path(os.path.expandvars(entry.strip('"')))
        if entry.is_absolute():
            for extension in extensions:
                yield entry / (path.name + extension)


def command_lines(command):
    try:
        result = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True,
            encoding="utf-8", errors="replace", timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    return result.stdout.splitlines() if result.returncode == 0 else []


def windows_lines(script):
    system_root = env_path("SystemRoot") or env_path("WINDIR")
    if not system_root:
        return []
    shell = system_root / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return command_lines([
        str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
        "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); " + script,
    ])


def linux_process_paths(proc=Path("/proc")):
    try:
        for process in proc.iterdir():
            if not process.name.isdecimal():
                continue
            try:
                if process.stat().st_uid == os.getuid() and (process / "comm").read_text(
                    encoding="utf-8", errors="replace",
                ).strip() == "codex":
                    yield (process / "exe").readlink()
            except OSError:
                continue
    except OSError:
        return


def process_paths(system):
    if system == "Windows":
        paths = windows_lines(
            "Get-Process -Name codex -ErrorAction SilentlyContinue | "
            "Sort-Object StartTime -Descending | ForEach-Object { if ($_.Path) { $_.Path } }"
        )
    elif system == "Darwin":
        paths = command_lines(["/bin/ps", "-xww", "-o", "comm="])
    elif system == "Linux":
        yield from linux_process_paths()
        return
    else:
        return
    for line in paths:
        path = Path(line.strip())
        if path.is_absolute():
            yield path


def bundle_layout(path, system):
    parts = tuple(part.casefold() for part in path.parts)
    if system == "Windows":
        return len(parts) >= 4 and (
            parts[-4].startswith("openai.codex_") and parts[-3:] == ("app", "resources", "codex.exe")
        )
    if system == "Darwin":
        codex_bundle = len(parts) >= 4 and parts[-4].endswith(".app") and parts[-3:] == (
            "contents", "resources", "codex",
        )
        chatgpt_bundle = parts[-6:] == ("resources", "codex-cli", "codexcli.app", "contents", "macos", "codex")
        return codex_bundle or chatgpt_bundle
    return False


def managed_roots(home):
    return (home / "packages/app-server-daemon", home / "packages/standalone")


def running_backends(system, home, binary):
    local = env_path("LOCALAPPDATA") if system == "Windows" else None
    relocated = local / "OpenAI/Codex/bin" if local else None
    roots = managed_roots(home)
    bundled = []
    cached = []
    managed = []
    for path in process_paths(system):
        if path.name.casefold() != binary:
            continue
        if bundle_layout(path, system):
            bundled.append((path, "running Desktop backend"))
        elif relocated is not None and path.is_relative_to(relocated):
            cached.append((path, "running Desktop backend"))
        elif any(path.is_relative_to(root) for root in roots):
            managed.append((path, "running managed Codex backend"))
    yield from bundled
    yield from cached
    yield from managed


def desktop_bundles(system, binary):
    if system == "Windows":
        for root in windows_lines(
            "Get-AppxPackage -Name 'OpenAI.Codex' -ErrorAction SilentlyContinue | "
            "Sort-Object Version -Descending | Select-Object -ExpandProperty InstallLocation"
        ):
            location = Path(root.strip())
            if location.is_absolute():
                yield location / "app/resources" / binary, "registered Desktop package"
        program_files = env_path("ProgramW6432") or env_path("ProgramFiles")
        if program_files:
            for root in recent_directories(program_files / "WindowsApps", "OpenAI.Codex_*"):
                yield root / "app/resources" / binary, "installed Desktop package"
    elif system == "Darwin":
        for parent in (Path("/Applications"), Path.home() / "Applications"):
            yield parent / "Codex.app/Contents/Resources" / binary, "Desktop app bundle"
            yield parent / "ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS" / binary, "Desktop app bundle"


def recent_directories(parent, pattern="*"):
    directories = []
    try:
        for path in parent.glob(pattern):
            try:
                if path.is_dir():
                    directories.append((path.stat().st_mtime, path))
            except OSError:
                continue
    except OSError:
        pass
    return [path for _, path in sorted(directories, reverse=True)]


def cache_paths(home, system, binary):
    roots = managed_roots(home)
    for root in roots:
        for relative in ("current/bin", "current"):
            yield root / relative / binary, "selected Codex runtime"
    local = env_path("LOCALAPPDATA")
    if system == "Windows" and local is not None:
        cache = local / "OpenAI/Codex/bin"
        yield cache / binary, "Desktop runtime cache"
        for root in recent_directories(cache):
            yield root / binary, "Desktop runtime cache"
    for root in roots:
        for release in recent_directories(root / "releases"):
            yield release / "bin" / binary, "Codex runtime cache"
            yield release / binary, "Codex runtime cache"


def automatic_paths(system, home):
    binary = "codex.exe" if system == "Windows" else "codex"
    # A running bundled or relocated backend can survive an app update, so use
    # the process image before consulting environment hints or on-disk caches.
    yield from running_backends(system, home, binary)
    desktop_cli = os.environ.get("CODEX_CLI_PATH", "").strip()
    if desktop_cli:
        yield from ((path, "CODEX_CLI_PATH") for path in named_paths(desktop_cli, system))
    yield from ((path, "PATH") for path in named_paths("codex", system))
    yield from desktop_bundles(system, binary)
    configured = env_path("CODEX_INSTALL_DIR")
    if configured is not None and configured.is_absolute():
        yield configured / binary, "CODEX_INSTALL_DIR"
    local = env_path("LOCALAPPDATA")
    if system == "Windows":
        if local is not None:
            yield local / "Programs/OpenAI/Codex/bin" / binary, "default Codex CLI directory"
    else:
        yield Path.home() / ".local/bin" / binary, "default Codex CLI directory"
    yield from cache_paths(home, system, binary)
