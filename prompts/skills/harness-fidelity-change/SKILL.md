---
name: harness-fidelity-change
description: Change what an importer accepts, share a rule between existing callers, or retire an old path while keeping callers working. For edits where scope or contracts need judgment.
---

# Keep a code change within its contract

## Find the decision owner

Trace the normal entry point through validation, the decision or state being changed, and its visible output. Read an adjacent implementation or test that shows the established pattern. Reproduce the defect when feasible and identify the first wrong decision. Patching the final rendering can hide an incorrect state that other callers still receive.

## Decide whether code earns its place

| Situation | Decision |
| --- | --- |
| One report formats a title once | Keep the local expression readable. A general formatting library adds a second place to look. |
| Two current input paths must handle a new rule identically | Reuse an existing helper or share that rule at the common boundary. Compare failure semantics first. |
| A later requirement would benefit from a plugin system | Implement the supported behavior now. Add a seam when a current contract actually needs one. |
| A bug fix crosses untidy code | Leave unrelated names and layout alone. Change nearby code when it owns the failure or must change to preserve a caller's behavior. |
| The user explicitly requests a cleanup or migration | Reach the requested cleanup scope and verify its current users. Restraint still applies outside it. |

## Check the actual boundary

List which callers can supply arbitrary or old data. Validate the owned input contract where that data is decoded or accepted. An adapter converting a text port to an integer should reject junk and out-of-range values. A helper reachable only with the validated integer can use the guaranteed range. If a batch path reaches it from separately parsed records, verify that path as well. If preserving valid older records is required, handle them deliberately at the reader. A contract established only by a comment is a hypothesis to check.

For an error path, name how it can be reached and what the caller expects. Keep a timeout or data-corruption result when a real input can produce it. A blanket catch that silently returns an empty result may hide lost data. Use a discriminating check so a plausible explanation can be rejected.

## Decide what to keep during removal

Search for direct callers, exports, generated or registry references, documented uses and old serialized names as relevant. A private shim with no use can be deleted together with its dead branch. An externally named command or older stored representation can still have users though no current test imports it. Preserve it until a supported migration is part of the task. Avoid dummy aliases, unused parameters and feature switches whose only purpose is avoiding deletion of proven private dead code.

After the fix, exercise the failing input and an ordinary input through the real entry point or its integration test. Check another caller when it uses a separate acceptance rule or failure path. For a required migration, exercise both old and new representations.
