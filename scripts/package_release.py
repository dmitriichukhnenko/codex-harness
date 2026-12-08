#!/usr/bin/env python3
"""Package only authored source and documentation for a portable release."""

import argparse
import re
import stat
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from payload import ROOT, source_manifest
from storage import HarnessError, digest

ROOT_FILES = (
    ".gitattributes", ".gitignore", "AGENTS.md", "README.md", "CHANGELOG.md", "LICENSE",
    "CONTRIBUTING.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md", "manifest.json", "harness.sh",
    "build.ps1", "doctor.ps1", "install.ps1", "rollback.ps1", "test.ps1", "update.ps1",
    "upstream/README.md",
)
SOURCE_DIRS = ("prompts", "scripts", "docs", "tests", "evaluation", ".github/workflows")
SOURCE_SUFFIXES = {".json", ".md", ".ps1", ".py", ".toml", ".txt", ".yml"}


def sources():
    paths = [ROOT / path for path in ROOT_FILES]
    for folder in SOURCE_DIRS:
        paths.extend(path for path in (ROOT / folder).rglob("*") if path.suffix in SOURCE_SUFFIXES and path.is_file())
    for path in sorted(paths, key=lambda item: item.relative_to(ROOT).as_posix()):
        relative = path.relative_to(ROOT)
        if not path.resolve().is_relative_to(ROOT) or any(
            candidate.is_symlink() or getattr(candidate.lstat(), "st_file_attributes", 0) & 0x400
            for candidate in (path, *[parent for parent in path.parents if parent != ROOT and parent.is_relative_to(ROOT)])
        ):
            raise HarnessError(f"Unexpected link in release input: {relative.as_posix()}")
        yield path, relative.as_posix()


def package(output, tag=None):
    version = source_manifest()["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or tag not in {None, f"v{version}"}:
        raise HarnessError("The release tag must match the version in manifest.json.")
    inputs = list(sources())
    name = f"codex-harness-{version}"
    output.mkdir(parents=True, exist_ok=True)
    archive_path = output / f"{name}.zip"
    with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
        for path, relative in inputs:
            info = ZipInfo(f"{name}/{relative}", date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            mode = 0o755 if relative.endswith(".sh") else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)
    checksum = output / f"{name}.sha256"
    checksum.write_text(f"{digest(archive_path.read_bytes())}  {archive_path.name}\n", encoding="ascii", newline="\n")
    return archive_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "release")
    parser.add_argument("--tag")
    args = parser.parse_args()
    try:
        print(package(args.output, args.tag))
    except (OSError, HarnessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
