---
name: harness-fidelity-resume
description: Pick up after an interrupted run, handoff, or loss of context. Recover the latest decision, check what is in the workspace, and finish verification that still lacks evidence.
---

# Hand off a task so it can resume safely

Record the current request, success criteria, scoped authorization, the latest correction, and constraints that still apply. Keep earlier assumptions only if needed for reasoning about an unfinished decision. For example, if the user moved the sample route from an old path to a new one, hand off the new path as the current target and mark the earlier path as superseded.

Keep source attribution clear. Note whether a requirement came from the user or a project instruction. Attribute suggested plans and reported checks to the worker or document that supplied them. Carry uncertainty across the handoff. A worker saying it expects the suite to pass is no test result. An omitted or truncated tool response records that the action was attempted and its outcome is unknown. A delegated suggestion is no new approval.

Include the files and symbols changed, the current result, each check with outcome, any tool or agent still running, important failed approaches, and the next action that would close each outstanding item. Record the workflow choices that still matter and which checks remain open. For a partial handoff, summarize the new decisions and evidence while preserving applicable earlier constraints. Keep essential data or a precise reference instead of copying whole logs.

On resume, inspect current paths, contents, branch and outstanding operations where they can change. Check the current skill catalog and reread the applicable procedure if its instructions are missing. Run the pending check at the normal entry point when feasible and record what it establishes. If a needed edit has vanished, establish whether a user reverted it or a restart changed workspace state. Recreate it only if the current request still calls for it. Mention restored work and remaining gaps. Use native Codex compaction and session controls when available.
