---
name: harness-review
description: Independently review an implementation diff or perform a focused pre-handoff check for a consequential change.
---

# Review a diff

1. Establish the base, the requested behavior, and ownership of the changed files. Inspect the diff, changed tests, and surrounding callers.
2. Examine inputs, boundaries, and state transitions for reachable regressions. Confirm candidate findings with a reproduction or a concrete execution path. Drop candidates ruled out by guards.
3. When authorized and available, use an independent reviewer with the scope, constraints, and diff location. Verify its material findings before acting on them.
4. Give each actionable finding a severity, path and line, trigger, and consequence. Include meaningful verification gaps and keep the review read-only unless remediation was requested.
