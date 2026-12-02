#!/usr/bin/env bash
# SC-06 real API-level dual run: Python serve -> Go serve -> Python serve on a
# single temporary HIVE_HOME.  See storage_sc06_api_cycle.py for the matrix.
#
# Usage:
#   bash go_hive/scripts/storage_sc06_api_run.sh [--work <scratch>] [--out <dir>]
#        [--python-bin <python>] [--hive-bin <hive>] [--go-binary <hive>]
#        [--rebuild] [--keep]
#
# Defaults: work=<mktemp>, out=<worktree>/go_hive/go_hive/docs/e2e-assets/storage-sc06-api
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

exec python3 "$SCRIPT_DIR/storage_sc06_api_cycle.py" "$@"
