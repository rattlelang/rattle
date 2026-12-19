#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# check.sh README SCRIPT...: each limit that the README lists has a case, and that still fails.
#
# A case starts with two comments. "Limit:" has the first sentence of its line in the README, and
# "Error:" has words from its error. Any other error fails the test. A third, "Wrong:", says why a
# program must never prove.
set -eu
readme=$1
shift

pids=()
for script in "$@"; do
  state=$TEST_TMPDIR/$(basename "$script")
  RATTLE_DEV_STATE=$state "./$script" > "$state.log" 2>&1 &
  pids+=("$!")
done

# Wait in launch order so each status belongs to the next script in "$@".
failed=0
for pid in "${pids[@]}"; do
  status=0
  wait "$pid" || status=$?
  if [ "$status" -ne 1 ]; then
    echo "$1: expected exit 1, got $status" >&2
    failed=1
  fi
  shift
done

here=$(dirname "$readme")/tests/unsupported
awk -f "$here/compare.awk" "$readme" "$here"/*/src/*.rt "$TEST_TMPDIR"/*.log
exit "$failed"
