# Architecture

The harness is an additive layer in Codex home. The installed files are self-contained and use native discovery. Once installed, Codex can load them when the source checkout moves or is removed.

| Layer | Authored source | Installed representation |
| --- | --- | --- |
| Engineering workflow | `prompts/developer.md` | Root `developer_instructions` by default. With Autonomous, the workflow goes in global `AGENTS.md` and the setting points to it. |
| Complex-task extension | `prompts/autonomous.md` | Managed guidance in global `AGENTS.md` |
| High-fidelity workflow | `prompts/fidelity.md` | Managed guidance in global `AGENTS.md`, referenced by `developer_instructions` |
| Personal conventions | `prompts/global-agents.md` | Managed section in global `AGENTS.md` |
| Named agents | `prompts/agents/` | `agents/harness_*.toml` |
| Optional workflows | `prompts/skills/` | `skills/harness-*/SKILL.md` |
| Optional compaction | `prompts/compaction.md` | Root `compact_prompt` when selected |
| Optional model replacement | Reviewed Markdown under `prompts/` | Relative `model_instructions_file` referring to the installed copy |

The agents inherit parent model, reasoning, and security settings. Their read-only roles are instructions for behavior. The active sandbox and approval configuration enforce the actual permission boundary. Codex advertises role descriptions and skill metadata. Full role and skill instructions load when used. High-fidelity uses six additional skills for decision procedures and worked examples. Its always-loaded workflow carries the criteria needed for everyday decisions. Balanced and Autonomous retain their compact workflows and skill catalogs. See the [component audit](semantic-audit.md).

## Automatic workflow selection

High-fidelity checks the available skills at intake, at a change of work phase, and when recovering from a handoff or reduced context. A relevant procedure is read from the native catalog when it would change the work. Routine edits and lookups stay inline.

The compact design skill helps choose an unsettled approach. The fidelity planning skill helps order delivery and prove the agreed behavior at its real entry point. The compact diagnosis skill finds the cause of an unexplained fault. The fidelity change skill applies to a concrete edit that crosses a contract or owns a compatibility decision. The compact review skill covers a focused diff review. The fidelity review skill covers findings that require confirmation, refutation, or a decision about uncertainty.

The main workflow matches authorized delegation to the actual question. Explorers trace code paths, architects compare designs, debuggers reproduce faults, implementers own bounded edits, and reviewers independently verify changes. The parent still checks the integrated result. The resume procedure preserves workflow choices, observed evidence, and outstanding checks, and asks the next session to recover missing skill instructions from its current catalog.

## Ownership and writes

Python's TOML parser reads the existing configuration and validates the proposed document. The serializer emits a typed set of owned top-level strings. It places these values in a delimited section at the start of the file, before any user TOML tables. All original bytes remain in place after that section, including comments and line endings. Settings with user-owned names trigger a conflict. The global Markdown document follows the same ownership pattern.

The installation manifest records the active release, previous releases, applicable original-file presence, and last validated CLI version. Each release snapshot contains the owned texts and selected components, with a content hash that identifies the exact payload. Repair and rollback can read those snapshots without rebuilding from the current source.

A lock serializes harness operations. The installer checks the preflight contents before each write. Each file is replaced atomically using a temporary file in the same directory. The transaction journal and targeted backups allow recovery after a partial operation, and recovery stops if it encounters an outside edit. Separate Codex processes can still read files between individual replacements. Run upgrades between sessions where practical.

## Native tools and hooks

Planning uses Codex's current planning tools when available and keeps the task's requested mode. Delegation uses the current runtime's subagent tools where authorized. Verification runs the program or tests through their normal entry points. The profiles install zero hook commands because a universal stop gate would confuse valid exceptions and read-only tasks with incomplete work. Projects can keep their existing native hooks.

Versioning tracks the public source pins in `manifest.json`, the released instructions in source control, and the active Codex CLI observation in each installed manifest. The updater never installs an upstream clone or executes its content.
