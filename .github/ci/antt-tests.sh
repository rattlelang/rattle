#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Runs every test program of antt's workspace, so a new one runs without being listed, then the doc-tests.
# antt/devloop.sh is the full gate: it also runs ignored tests, builds with other settings and checks guards.
set -euo pipefail
cd "$(dirname "$0")/../../antt"

# Test targets that don't run here, as package:target, each with its reason above it.
# An entry that names no target fails the run.
skips=(
    # Does not end within 45 minutes on four processors.
    antt:incremental_oracle
    # About 15 minutes on four processors.
    antt:walks_oracle
)

out=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/antt-tests.XXXXXXXX")
export ANTT_CACHE_DIR=$out/antt-cache # nothing is read from an earlier run's cache
export CARGO_INCREMENTAL=0            # it takes gigabytes, and a runner has few
unset ANTT_BLESS_REPORT_GOLDENS

options=()
for skip in ${skips[@]+"${skips[@]}"}; do options+=(--skip "$skip"); done
python3 tools/par-tests/par_tests.py build "$out/programs.json" ${options[@]+"${options[@]}"} -- --workspace --locked
df -h . | tail -1
python3 tools/par-tests/par_tests.py run "$out/programs.json"
cargo test --locked --workspace --doc
python3 -B tools/second-reading/test-fresh.py
