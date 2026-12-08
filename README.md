# Codex Harness

Codex Harness adds a small global engineering workflow, focused subagents, and optional skills to OpenAI Codex. It uses Codex configuration and leaves the application, model, and permission settings intact.

## Quick start

Requirements are Python 3.11+ and a local Codex CLI or Codex Desktop installation. Use Git for upstream research and evaluation. From a cloned or extracted release, run one command.

| Shell | Install |
| --- | --- |
| PowerShell | `./install.ps1` |
| Bash on Linux, macOS, or WSL | `bash ./harness.sh install` |
| Any shell with Python 3.11+ | `python scripts/harness.py install` |

Balanced is the default. Start a fresh Codex session after installation and run `python scripts/harness.py doctor` to check the installation. The management commands locate the repository from the script path, so you can also invoke them by absolute path.

## Profiles

| Profile | Included by default |
| --- | --- |
| Minimal | Core developer instructions |
| Balanced | Core, global conventions, five roles, three skills |
| Autonomous | Balanced plus execution and delegation guidance for complex work |
| High-fidelity | Detailed engineering decisions in global `AGENTS.md`, five roles, and nine progressively loaded skills |
| Experimental | Balanced plus custom compaction. Model replacement requires explicit opt-in. |

Choose a profile with `--profile` or PowerShell `-Profile`. Use `--enable` and `--disable` to change individual components. For example, `bash ./harness.sh update --disable agent-implementer --dry-run` previews an installed profile with that role removed.

## Management

| Command | Purpose |
| --- | --- |
| `install` | Install or reconcile the requested profile |
| `update` | Apply the checked-out harness source to an existing installation |
| `update --upstream` | Fetch public prompt changes for manual review |
| `repair` | Restore missing files from the active release snapshot |
| `rollback` | Restore the previous installed release, or remove the first installation |
| `uninstall` | Remove the active layer and preserve unrelated edits |
| `doctor` | Check installed integrity and test compatibility with the current Codex binary |
| `status` | Show the active release, profile, and recorded versions |
| `build` | Build a standalone release payload in the checkout |

The home lookup order is `--codex-home`, `CODEX_HOME`, then the current user's `.codex` directory. The manager can find Codex Desktop from an external shell. Use `--codex-bin` to select a particular CLI. Doctor reports the discovered path, method, and version. Add `--dry-run` for a preview. Commands run without input prompts and accept `--non-interactive` for scripts. [Executable discovery](docs/compatibility.md#executable-discovery)

See the [installation and upgrade guide](docs/installation.md), [architecture](docs/architecture.md), [compatibility](docs/compatibility.md), [semantic fidelity audit](docs/semantic-audit.md), and [evaluation guide](docs/evaluation.md).

Run `python scripts/package_release.py` to build a source ZIP and SHA-256 checksum under `build/release/`.

Licensed under [MIT](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for the public research sources.
