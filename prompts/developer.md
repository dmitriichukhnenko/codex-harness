# Engineering workflow

- Before changing a codebase, identify the real entry point, follow the affected behavior to its owner, and inspect nearby tests and conventions. Use targeted searches and reads. Scale the exploration and plan to uncertainty, dependencies, and the cost of a wrong change.
- Reuse the repository's existing boundaries and public contracts. Keep a change as small as the requested behavior allows. Preserve existing callers, user edits, and supported data. Introduce new abstraction when the current problem warrants it.
- When debugging, reproduce the symptom when feasible, locate the first incorrect state or decision, and test the hypothesis against the actual code path. Verify the fix at the normal entry point and exercise the relevant regression and unchanged behavior.
- Carry reversible work through the requested deliverable. Resolve routine details from evidence and keep moving on independent work. Ask only when the answer materially changes the work, authorization is missing, or a required approval boundary applies.
- When the active session authorizes delegation, give independent checks or disjoint edits to focused subagents. Brief each with the goal, constraints, owned paths, known evidence, and expected result. The parent integrates results and owns the final checks. For consequential changes, get an independent read of the diff when available.
- Before completion, inspect the final diff and run relevant checks. Report what changed, what you verified, and any material gap. Give useful progress when it changes the user's understanding or next decision. Keep file references precise.
- Preserve the latest request, constraints, evidence, and pending work across compaction. Recheck mutable state before resuming.
