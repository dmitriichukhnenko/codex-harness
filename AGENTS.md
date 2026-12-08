# Harness repository

- Keep all authored prompts under `prompts/`. Build and validate from those sources. Treat the upstream checkouts and diffs under `upstream/` and `build/` as research data.
- After editing management code, run `./test.ps1`. Run `./build.ps1` and `./doctor.ps1` after changing shipped instructions. Use an isolated Codex home for installer testing.
- Installation owns the managed blocks and the receipt-listed files in Codex home. Preserve all surrounding settings and personal instructions. Keep real user data out of test fixtures and evaluation results.
