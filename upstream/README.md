# Research checkouts

The two Git checkouts here are local research data. The manifest pins the exact reviewed commits. Builds use the authored files under `prompts/` and need neither checkout nor network. Keep both checkouts outside the harness Git history.

The Claude Code checkout uses the public Piebald AI repository. `update.ps1` fetches candidate commits into its object database and leaves the research worktree at the existing commit. The Codex checkout is sparse and follows the release tag recorded in the manifest. See the [research notes](../docs/research.md) for what each checkout contributed.
