---
name: harness-diagnose
description: Diagnose a reproducible application bug, failing test, or regression whose cause is uncertain.
---

# Diagnose a failure

1. Write down the expected and observed result, affected entry point, and smallest failing input. Capture the failing check or explain what prevents reproduction.
2. Read along the production path. Locate the first point where data, state, or control flow departs from the intended contract. Inspect tests and recent nearby changes as evidence.
3. Use a focused test, trace, or inspection that would reject the leading hypothesis if it were wrong. Keep diagnostics temporary.
4. If the task calls for a fix, repair the owning decision or state, then rerun the reproduction and a nearby unaffected case. Add a regression test when it will catch the failure.
5. Report the cause, the checks and outcomes, and any remaining uncertainty.
