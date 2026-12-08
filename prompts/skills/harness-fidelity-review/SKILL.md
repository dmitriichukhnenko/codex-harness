---
name: harness-fidelity-review
description: Review change candidates with confirmed, plausible, and refuted evidence states, especially for uncertain runtime conditions or guards outside the diff.
---

# Verify review candidates

## Establish what is under review

Use the caller's requested target. For a branch review, identify its actual base and compare the intended range. Include staged or working-tree edits when the requested review includes them. If a base ref is missing, inspect available refs before choosing another. State an assumption that changes coverage. For a quick hunk scan, limit claims to evidence visible in the diff and mark unresolved dependencies.

Inspect changed hunks and the enclosing code. Ask what input, state transition, timing or platform would make the changed behavior fail. Include an unchanged caller or guard when it determines whether the failure is possible. Capture possible regressions early so real candidates reach verification. Merge candidates that describe the same location and mechanism, keeping the most concrete scenario.

## Give each candidate a verdict

| Verdict | Evidence required | Example |
| --- | --- | --- |
| **Confirmed** | Point to a specific reachable input or sequence and its incorrect result. Cite the controlling code or a reproduction. | A documented zero limit enters a fallback intended for an omitted limit and returns rows. The caller accepts zero and a direct invocation shows the wrong result. |
| **Plausible** | Show how the defect could occur and identify a realistic trigger you have yet to verify. State which evidence would decide it. | A read and rewrite have a lost-update window if two hosts use separate locks. The code uses per-process locks, but concurrent hosts in the deployment are unverified. Check the service replica configuration and exercise two writers. |
| **Refuted** | Cite an enforced guard, impossible state, or contradictory code path. | The claimed missing-index crash requires a position outside the array. The sole entry point validates the index before calling the affected function. |

A failed attempt to reproduce a race leaves uncertainty. A refutation needs evidence that the relevant trigger cannot reach the failure. Timing assumptions, optional input, and retry paths are worth checking when the code allows them. Pure style without an observable effect belongs outside a correctness report.

## Scale verification to the risk

For a quick scan, return only actionable issues with a failure you can explain from the scope. For a consequential change, verify likely regressions against callers, tests or a focused reproduction. When delegation is authorized and an independent reviewer would add evidence, send the precise candidate, reproduction hypothesis and relevant paths. Dedup first so one mechanism receives one verification pass. For broad reviews, a separate sweep can look only for misses after the first findings, including untested failure and lifecycle paths.

Report impact and the closest actionable location first. Label plausible items with the missing evidence and a way to confirm them. Omit refuted items from ordinary findings. When the request is to classify a supplied list, return a verdict and evidence for each, including refutations. Say when no findings survived. Keep review edits outside the scope unless the user asked for remediation.
