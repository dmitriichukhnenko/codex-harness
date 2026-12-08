# Contributing

1. Keep project instructions under `prompts/` and management logic in Python. Keep shell wrappers thin.
2. Use a temporary Codex home for all tests. Run `python -m unittest discover -s tests -v`. Set `HARNESS_TEST_NATIVE=1` to also probe a local Codex executable offline.
3. For an upstream change, generate a review diff, update the mapping where appropriate, and record the precise revision after reviewing it. Write new guidance in your own words for native Codex.
4. Keep release changes reproducible. Update the version in `manifest.json` and the changelog, run the tests, build the release, and tag the exact version as `v<version>`. The tag workflow verifies the match and runs the test matrix before publishing assets.
5. Keep private files and upstream copies out of commits. Contributions to harness-authored code and documentation use the repository's MIT license.

See [security](SECURITY.md) for reporting and [architecture](docs/architecture.md) for ownership boundaries.
