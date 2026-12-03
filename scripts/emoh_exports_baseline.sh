#!/usr/bin/env bash
# emoh — exports-migration baseline probe (RETIRED 2026-12-03).
#
# This probe measured the v1 -> v2 startup migration's `exports/` resolution
# (Python CWD-relative vs Go $HIVE_HOME-relative). The latest-only cleanup
# removed the Go v1 -> v2 migration, so there is no current Go path to probe.
# The historical results remain in go_hive/docs/e2e-assets/exports-baseline/
# and go_hive/docs/exports-baseline-decision.md.
#
# Usage is intentionally a hard stop so an old caller cannot mistake a no-op
# for a fresh measurement.
set -euo pipefail
echo "emoh_exports_baseline.sh: retired with the removed v1 -> v2 migration (latest-only cleanup)" >&2
exit 2
