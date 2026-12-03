#!/bin/sh
# The go-hive gosec baseline is frozen against the Darwin file set (the
# supported development host). The gate still runs on Linux CI, but gosec must
# select the same build-tagged files as the baseline; Linux compile/tests and
# the remaining quality gates still run natively. Keep this wrapper CI-only.
exec env GOOS=darwin gosec "$@"
