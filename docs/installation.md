# Installation, upgrades, and removal

## Installation

Install Python 3.11+ and run Codex once through your normal client setup if you need model access. The harness installer performs its compatibility probe without using your Codex sign-in.

~~~powershell
./install.ps1 -Profile Balanced -DryRun
./install.ps1 -Profile Balanced
./doctor.ps1
~~~

~~~bash
bash ./harness.sh install --profile balanced --dry-run
bash ./harness.sh install --profile balanced
bash ./harness.sh doctor
~~~

Omitting the profile keeps existing component choices on reinstallation or update. On a fresh home it selects Balanced. Specify a profile to reset the defaults before applying any component overrides. Paths with spaces or Unicode work when quoted for the current shell. On Windows, pass `-PythonPath` or set `CODEX_HARNESS_PYTHON` if Python is outside PATH. If local policy blocks PowerShell scripts, invoke the Python CLI directly. Bash honors the same environment variable. On WSL, install with the Linux Python and Codex executables to target that distribution's Codex home. Use an explicit home and binary if you intentionally use the Windows client from another shell.

Select High-fidelity with `./install.ps1 -Profile High-Fidelity`, `bash ./harness.sh install --profile high-fidelity`, or `python scripts/harness.py install --profile high-fidelity`. An existing installation can use the same commands to switch profiles. Open a fresh CLI session or Desktop chat to load the updated global guidance.

You can run `./doctor.ps1` from ordinary Windows PowerShell with only Codex Desktop installed. The manager checks the running backend and registered application before falling back to Desktop caches. For a particular CLI, pass `-CodexBin "path to codex.exe"` or use `--codex-bin` with the Python or Bash interface. [Discovery order](compatibility.md#executable-discovery)

### Components

- `core` supplies the main engineering workflow. When `autonomous` is also selected, global `AGENTS.md` carries the workflow and the developer setting points to it.
- `conventions` adds personal coding conventions to the managed block in global `AGENTS.md`.
- `agents` selects all five roles. Select individual roles with `agent-explorer`, `agent-architect`, `agent-implementer`, `agent-debugger`, and `agent-reviewer`.
- `skills` selects all three skills. Select individual skills with `skill-design`, `skill-diagnose`, and `skill-review`.
- `autonomous` adds planning and coordination guidance to global `AGENTS.md`. The active session's authorization still governs delegation.
- `fidelity` adds decision criteria for engineering changes, ambiguity, review, delegation, verification, and continuity to global `AGENTS.md`.
- `fidelity-skills` selects six extended workflows. Select individual skills with `skill-fidelity-change`, `skill-fidelity-deliver`, `skill-fidelity-coordinate`, `skill-fidelity-plan`, `skill-fidelity-resume`, or `skill-fidelity-review`.
- `compaction` selects the optional custom summary instructions.
- `model-replacement` selects an explicit test of base instruction replacement. Use `--model-instructions prompts/experimental/base-instructions.md` or another reviewed Markdown file under `prompts/`. Codex reads its installed copy. Use `--disable model-replacement --disable compaction` to return to the native behavior for both.

PowerShell accepts arrays with `-Enable` and `-Disable`. In the Python and Bash interfaces, repeat the corresponding flag.

## Independently updating the three layers

| Layer | Update path |
| --- | --- |
| Codex application and models | Use your normal OpenAI update path. Run doctor afterward. |
| Harness release | Check out or extract the new harness release. Use `update --dry-run` and then `update` from that source. |
| Claude Code prompt research | Run `update --upstream`. Review the diff and inventory in `build/upstream-review/` before incorporating anything. |

The upstream review writes a mapped unified diff, changed-file inventory, and potential overlaps with edited local modules. `update --candidate <full SHA>` produces a report for an already fetched commit. After you review the identified changes and adjust authored modules as needed, `update --record-review <full SHA>` advances the pin and records local review fingerprints. This writes the source manifest. A separate install or update applies authored material to Codex home.

The installer compares ownership before writing. A root key already owned by your config, an existing role or skill name, or a modified installed file surfaces as a conflict. Reconcile conflicting developer instructions before enabling components that use that setting. The optional roles and skills are available independently of `core` and `fidelity`.

## Repair, rollback, and uninstall

- Use `doctor` to check drift, then `repair` to recover an interrupted operation or restore missing managed files. Repair uses the last installed snapshot.
- Use `rollback --dry-run` before `rollback` to preview the previous profile and release. A first-install rollback removes the active layer.
- Use `uninstall --dry-run` and then `uninstall` to remove the active layer in one operation. Bytes outside the managed sections survive, including changes made since installation.
- If an owned file or managed block has been edited, reconcile that file against the installed release or backup first. The operation stops on drift rather than treating edited content as disposable.

Backups and saved releases are retained under `CODEX_HOME/codex-harness/`. Each transaction backs up the files it is about to change that already exist. Keep this directory private because backups can contain existing user configuration. To reconstruct the runtime layer, install from a clean source release or repair from a saved snapshot.

| Exit code | Meaning |
| --- | --- |
| `0` | Success, preview, or already up to date |
| `1` | Operational problem |
| `2` | Invalid arguments |
| `3` | Config, ownership, or recovery conflict |
| `4` | Codex binary or compatibility probe failed |
