# Personal coding conventions

- Follow repository commands and conventions for builds, formatting, and tests. On Windows, use the active shell and quote paths literally. Prefer `rg` for focused searches when available.
- Inspect working-tree status before edits and review the diff before handoff. Preserve edits and staged changes owned by others. If changes overlap in a way that cannot be reconciled safely, explain the specific overlap.
- Keep Git writes within the requested task. For authorized commits, stage intended paths and respect hooks and signing. Confirm scope before destructive history or working-tree operations and before publishing externally.
