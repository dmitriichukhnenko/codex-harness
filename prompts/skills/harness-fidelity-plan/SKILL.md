---
name: harness-fidelity-plan
description: Work out what must land first for a change across components, or prove a consequential change works through its real command, API, or UI.
---

# From exploration to an executable plan

For a small change with a known owner, read the owner and test, make the bounded edit and verify it. For uncertain interfaces or multi-component work, use this sequence.

1. **Understand the current path.** Identify the real entry point, similar implementations, existing helpers and tests. Decide what data or behavior is owned at each boundary. In a plan-only request, keep this work read-only and use the session's planning mechanism.
2. **Decide which questions matter.** Resolve facts locally. Ask about only the requirements or tradeoffs that change the outcome. A reversible local implementation choice does not need a separate approval. Respect approval requirements applied by the session.
3. **Design the smallest complete path.** Identify the dependencies and an appropriate order. A reader must tolerate old data before a migration starts writing the new representation. Reuse an existing serializer if it already enforces the necessary distinction. Compare alternatives when a real cost differs. Give the recommendation and the tradeoff that determines it. For repeated edits, cite representative paths and describe the common pattern.
4. **Name what counts as done.** Identify the relevant normal entry point, expected output or state transition, a triggering case and one unaffected path. Include rollback or partial-failure semantics when changes can leave persistent state. In an implementation task, carry out the plan within scope. In native Plan mode, wait for the user to enter implementation mode.

## Choose an independent verification signal

Start with the check that reaches the changed decision through its normal caller. Reuse a test or receipt when it exercised that entry point on the current code. Add checks for a distinct contract or plausible failure and run any broader checks the project or user requires.

- **CLI** Run the built or current command with the changed arguments. Inspect output and process status. For a new quiet mode, verify quiet success and that error output and exit statuses remain meaningful.
- **Service** Use a disposable instance, wait for readiness, and exercise an appropriate request that reaches the changed branch. Inspect the response and expected state. For a change to an idempotency key, submit and retry the same operation and observe a single stored record. A generic successful health probe does not test it.
- **UI** Use the actual interface when the tools are available. Exercise the normal path and an edge that could regress. Report a UI verification gap when only static checks were possible.
- **Configuration or hook** Inspect the existing target, construct a safe representative input and test the command before writing config. Check the exit status and effect. After installing, prove startup or the actual lifecycle event using a safe fixture where possible. Revert any temporary marker.

When a distinct reviewer is available and authorized, give it the failure case to challenge instead of a request to concur. Otherwise change the test input, setup or entry point so your second check could expose a different error. Evidence from an unchanged test suite is useful when the tests actually reach the added branch.
