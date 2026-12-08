#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "$0")" && pwd -P)"
exec "${CODEX_HARNESS_PYTHON:-python3}" "$root/scripts/harness.py" "$@"
