"""Review public Git objects as text. Never execute or install upstream contents."""

import difflib
import json
import os
import re
import subprocess

import payload
from storage import Conflict, HarnessError, atomic_write, digest, json_bytes

COMMIT = r"[0-9a-f]{40}"
REMOTE = "https://github.com/Piebald-AI/claude-code-system-prompts.git"
CHECKOUT = payload.ROOT / "upstream" / "claude-code-system-prompts"
REPORTS = payload.ROOT / "build" / "upstream-review"


def git(*arguments, checkout=CHECKOUT, required=True):
    env = os.environ.copy()
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never", GIT_NO_REPLACE_OBJECTS="1")
    command = [
        "git", "-C", str(checkout), "-c", "credential.helper=", "-c", "core.quotepath=false",
        *arguments,
    ]
    try:
        result = subprocess.run(command, env=env, capture_output=True, timeout=120, check=False)
    except subprocess.TimeoutExpired:
        raise HarnessError("The upstream Git operation timed out.") from None
    if result.returncode and required:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise HarnessError(f"Git {arguments[0]} failed. " + (detail[-1] if detail else ""))
    return result.stdout if result.returncode == 0 else None


def identity(value):
    if not isinstance(value, str) or re.fullmatch(COMMIT, value) is None:
        raise HarnessError("Provide the full 40-character lowercase Git commit ID.")
    return value


def local_hashes(entries):
    paths = sorted({path for values in entries.values() for path in values})
    result = {}
    for path in paths:
        candidate = (payload.ROOT / path).resolve()
        if not candidate.is_relative_to(payload.PROMPTS):
            raise HarnessError("A local mapping path escapes prompts/.")
        result[path] = digest(candidate.read_text(encoding="utf-8").encode()) if candidate.is_file() else None
    return result


def ensure_source(metadata, offline):
    if metadata["repository"] != REMOTE or metadata["branch"] != "main":
        raise HarnessError("Unknown prompt upstream. Review the remote configuration before fetching.")
    baseline = identity(metadata["revision"])
    if not (CHECKOUT / ".git").exists():
        if offline:
            raise HarnessError("The upstream checkout is missing. Run update --upstream to initialize it.")
        CHECKOUT.parent.mkdir(parents=True, exist_ok=True)
        git("init", "--quiet", str(CHECKOUT), checkout=CHECKOUT.parent)
    if not git("rev-parse", "--verify", f"{baseline}^{{commit}}", required=False):
        if offline:
            raise HarnessError("The reviewed upstream commit is unavailable in the local checkout.")
        git("fetch", "--no-tags", "--no-recurse-submodules", "--depth", "1", REMOTE, baseline)
    return baseline


def mapped_diff(baseline, candidate, entries, changed, all_hashes, reviewed_hashes):
    summary = [f"Reviewed {baseline}", f"Candidate {candidate}", ""]
    unified = []
    for path, state in changed.items():
        if not path.startswith("system-prompts/"):
            continue
        filename = path.removeprefix("system-prompts/")
        if filename not in entries:
            continue
        local = ", ".join(entries[filename])
        overlaps = [module for module in entries[filename] if all_hashes.get(module) != reviewed_hashes.get(module)]
        if overlaps:
            status = "potential conflict with changed local modules: " + ", ".join(overlaps)
        elif state in {"A", "D"}:
            status = "mapped input added or removed; review mapping"
        else:
            status = "review behavior against " + local
        summary.append(f"- {state} {filename} — {status}")
        old = git("show", f"{baseline}:{path}", required=False) or b""
        new = git("show", f"{candidate}:{path}", required=False) or b""
        unified.extend(difflib.unified_diff(
            old.decode("utf-8", "replace").splitlines(), new.decode("utf-8", "replace").splitlines(),
            fromfile=f"reviewed/{path}", tofile=f"candidate/{path}", lineterm="",
        ))
    if len(summary) == 3:
        summary.append("No mapped research component changed.")
    return "\n".join(summary) + "\n", "\n".join(unified) + "\n"


def update(args):
    manifest = payload.source_manifest()
    metadata = manifest["claude_code"]
    if args.candidate and args.record_review:
        raise HarnessError("Choose either --candidate or --record-review.")
    if args.dry_run and not (args.candidate or args.record_review):
        print(f"Would fetch the public {metadata['branch']} branch and write a review below build/upstream-review/.")
        return
    baseline = ensure_source(metadata, bool(args.candidate or args.record_review))
    if args.record_review:
        candidate = identity(args.record_review)
        draft = REPORTS / candidate / "review.json"
        if not draft.is_file():
            raise Conflict("Preview this exact candidate before recording it as reviewed.")
        review = json.loads(draft.read_text(encoding="utf-8"))
        if review != {"baseline": baseline, "candidate": candidate}:
            raise Conflict("The reviewed baseline changed. Generate a new candidate diff.")
        git("rev-parse", "--verify", f"{candidate}^{{commit}}")
        metadata["revision"] = candidate
        metadata["reviewed_local_sha256"] = local_hashes(metadata["components"])
        if not args.dry_run:
            atomic_write(payload.MANIFEST, json_bytes(manifest))
        print(f"{'Would record' if args.dry_run else 'Recorded'} {candidate} as reviewed in manifest.json.")
        return
    if args.candidate:
        candidate = identity(args.candidate)
        git("rev-parse", "--verify", f"{candidate}^{{commit}}")
    else:
        git("fetch", "--no-tags", "--no-recurse-submodules", "--depth", "1", REMOTE, "refs/heads/main")
        candidate = identity(git("rev-parse", "FETCH_HEAD").decode().strip())
    if baseline == candidate:
        print("The checked upstream revision matches the reviewed pin.")
        return
    raw = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-status", "-z", baseline, candidate)
    fields = raw.decode("utf-8", "replace").rstrip("\0").split("\0") if raw else []
    changed = {path: state for state, path in zip(fields[::2], fields[1::2])}
    fingerprints = local_hashes(metadata["components"])
    summary, diff = mapped_diff(baseline, candidate, metadata["components"], changed, fingerprints, metadata["reviewed_local_sha256"])
    if args.dry_run:
        print(summary)
        print(diff)
        return
    output = REPORTS / candidate
    inventory = "\n".join(f"{state}\t{path}" for path, state in changed.items())
    atomic_write(output / "summary.md", summary.encode())
    atomic_write(output / "mapped.diff", diff.encode())
    atomic_write(output / "inventory.txt", (inventory + "\n").encode())
    atomic_write(output / "review.json", json_bytes({"baseline": baseline, "candidate": candidate}))
    print(summary)
    print(f"Review files: {output}")
