# Changelog

## 1.2.3 · 2026-12-19

- Fix workflow evaluation for escaped Windows paths and native command arguments, including reads that trigger a later skill.
- Recognize a complete skill read when a subsequent command fails. Retain the original batch exit code in `skill_read_exit_codes` and keep command success counts unchanged.
- Reject misleading evidence such as path mentions, fallback copies and incomplete reads from failed batches. Add regression tests for these cases.
- This release changes evaluation only. Installed prompts, skills, agents and profile settings are unchanged.

## 1.2.2 · 2026-12-19

- Support the compact skill catalog in Codex 0.176 and later. Compatibility checks verify each isolated skill's name and resolved location even when descriptions are absent or truncated.
- Update High-fidelity routing to use skill names when the native catalog omits descriptions.
- Add regression tests for missing skills, incorrect file locators, and both catalog formats. Validate against Codex `0.179.0-alpha.5.1`.
- Restore the reusable tag-based release workflow with two Python versions on Windows, Linux, and macOS.

## 1.2.1 · 2026-12-09

- Focus High-fidelity verification on the normal entry point, the failing input, and a nearby control. Reuse applicable evidence from current tests.
- Give authorized workers bounded assignments and use their receipts to avoid repeating the same checks. Keep the parent check distinct.
- Document the experimental Desktop comparison that informed these changes, including the timing and token trade-offs.

## 1.2.0 · 2026-12-08

- Route High-fidelity tasks to skills and authorized custom roles using ordinary requests and newly observed needs. Restore relevant workflow guidance and incomplete checks when work resumes.
- Add workflow evaluations that distinguish advertised skills, observed skill reads, child role metadata, and task outcomes.

## 1.1.1 · 2026-12-08

- Discover the active Codex Desktop backend, registered installations, and managed runtimes from ordinary shells. Report the selected executable path, source, and version in doctor.

## 1.1.0 · 2026-12-08

- Added the High-fidelity profile with a global workflow and six optional skills covering change scope, delivery, review, coordination, planning, and continuity.
- Audited the underlying Claude Code prompt components against native Codex and the existing compact profiles. Expanded the mapped upstream inputs at the reviewed revision.
- Added a three-way decision evaluation with pinned Autonomous 1.0.1, reproducible fixtures, observable action traces, and blinded scoring.
- Recorded the local pilot's results and limits in the [evaluation guide](docs/evaluation.md).

## 1.0.1 · 2026-12-08

- Route Autonomous engineering guidance through global `AGENTS.md` so desktop chats with per-session developer instructions can load it. Keep a short reference in `developer_instructions` when core is selected.
- Added an isolated regression check for client-supplied developer instructions.

## 1.0.0 · 2026-12-08

- Added four profiles, composable role and skill components, global engineering guidance, and opt-in prompt experiments.
- Added a portable manager with isolated Codex compatibility probes, targeted backups, recovery, repair, and rollback.
- Pinned the initial Claude Code prompt and Codex source reviews and added a diff-first upstream update workflow.
- Added seven paired evaluation tasks, installer regression tests, and a cross-platform CI and release workflow.
