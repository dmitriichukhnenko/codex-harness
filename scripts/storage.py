"""Path checks, atomic writes and recovery for the files this project owns."""

import hashlib
import json
import os
import re
import stat
import tempfile
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

CONTROL = "codex-harness"
STATE = f"{CONTROL}/installed.json"
JOURNAL = f"{CONTROL}/pending.json"
LOCK = f"{CONTROL}/lock"
MODEL_FILE = f"{CONTROL}/experimental-model.md"
MANAGED_DOCS = ("config.toml", "AGENTS.md")
BACKUP_ID = r"\d{8}T\d{6}Z-[0-9a-f]{12}"
SHA256 = r"[0-9a-f]{64}"
COMPONENT_FILE = re.compile(
    rf"agents/harness_[a-z0-9_]+\.toml|skills/harness-[a-z0-9-]+/SKILL\.md|{re.escape(MODEL_FILE)}"
)


class HarnessError(Exception):
    """A problem that can be reported without dumping local configuration."""


class Conflict(HarnessError):
    """An existing file or setting requires explicit reconciliation."""


class Incompatible(HarnessError):
    """The selected Codex binary did not pass the compatibility probe."""


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def digest(contents):
    return hashlib.sha256(contents).hexdigest() if contents is not None else None


def checked_path(root, relative):
    """Keep live writes (including recovery) out of symlinks and junctions."""
    parts = relative.split("/")
    if any(not re.fullmatch(r"[a-zA-Z0-9_.-]+", part) or part in {".", ".."} for part in parts):
        raise HarnessError(f"Invalid managed path: {relative}")
    path = root
    for part in ["", *parts]:
        path /= part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise Conflict(f"Managed path uses a symlink or reparse point: {path}")
    return path


def read(root, relative):
    path = checked_path(root, relative)
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise Conflict(f"Expected a regular file at {path}")
        return path.read_bytes()
    except FileNotFoundError:
        return None


def load_json(contents, name):
    try:
        return json.loads(contents)
    except (ValueError, UnicodeError, TypeError):
        raise Conflict(f"Invalid {name}. Recover it before making changes.") from None


def atomic_write(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".codex-harness-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def put(root, relative, contents):
    path = checked_path(root, relative)
    if contents is None:
        path.unlink(missing_ok=True)
    else:
        atomic_write(path, contents)


@contextmanager
def locked(root):
    path = checked_path(root, LOCK)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0, os.SEEK_END)
        if not stream.tell():
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Conflict("Another harness operation holds the Codex home lock.") from None
        yield


@dataclass(frozen=True)
class Change:
    path: str
    before: bytes | None
    after: bytes | None


def is_owned_path(path):
    return (
        path in {*MANAGED_DOCS, STATE}
        or COMPONENT_FILE.fullmatch(path) is not None
        or re.fullmatch(rf"{CONTROL}/releases/{SHA256}\.json", path) is not None
    )


def recover(root):
    raw = read(root, JOURNAL)
    if raw is None:
        return
    pending = load_json(raw, "transaction journal")
    try:
        backup = pending["backup"]
        entries = pending["entries"]
        valid = re.fullmatch(BACKUP_ID, backup) and isinstance(entries, list) and all(
            is_owned_path(entry["path"])
            and all(entry[key] is None or re.fullmatch(SHA256, entry[key]) for key in ("before", "after"))
            for entry in entries
        )
    except (KeyError, TypeError):
        valid = False
    if not valid:
        raise Conflict("Invalid transaction journal. Inspect the backups before repairing.")
    repairs = []
    for entry in reversed(entries):
        path = entry["path"]
        current = digest(read(root, path))
        if current == entry["before"]:
            continue
        if current != entry["after"]:
            raise Conflict(f"Recovery found a concurrent change in {path}. Backups are in {CONTROL}/backups/{backup}.")
        previous = None
        if entry["before"] is not None:
            previous = read(root, f"{CONTROL}/backups/{backup}/{path}")
            if digest(previous) != entry["before"]:
                raise Conflict(f"Recovery backup is missing or damaged for {path}.")
        repairs.append((path, previous))
    for path, previous in repairs:
        put(root, path, previous)
    put(root, JOURNAL, None)


def transact(root, changes):
    changes = [change for change in changes if change.before != change.after]
    if not changes:
        return None
    suffix = uuid.uuid4().hex[:12]
    backup = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + suffix
    backup_root = f"{CONTROL}/backups/{backup}"
    entries = []
    for change in changes:
        if not is_owned_path(change.path):
            raise HarnessError(f"Unexpected transaction target: {change.path}")
        if read(root, change.path) != change.before:
            raise Conflict(f"{change.path} changed during preflight. Retry after inspecting it.")
        if change.before is not None:
            put(root, f"{backup_root}/{change.path}", change.before)
        entries.append({"path": change.path, "before": digest(change.before), "after": digest(change.after)})
    put(root, JOURNAL, json_bytes({"backup": backup, "entries": entries}))
    try:
        for change in changes:
            if read(root, change.path) != change.before:
                raise Conflict(f"{change.path} changed during installation.")
            put(root, change.path, change.after)
        put(root, JOURNAL, None)
    except BaseException:
        recover(root)
        raise
    return backup_root if any(change.before is not None for change in changes) else None
