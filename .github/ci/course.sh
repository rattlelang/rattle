#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Checks the course in docs/learn, once there is one. It brings its own docs/learn/check.py, which gets the path
# of a fresh AnTT and fails if an example doesn't do what the text says. check_test.py shows that it can fail.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [ ! -e docs/learn ]; then
    echo "There is no course yet, so nothing was checked." | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
    exit 0
fi
[ -f docs/learn/check.py ] || { echo "::error::docs/learn has no check.py, so nobody checks its examples"; exit 1; }
ANTT=${ANTT:-$PWD/antt/target/debug/antt}
[ -x "$ANTT" ] || { echo "::error::there is no AnTT at $ANTT"; exit 1; }
python3 docs/learn/check.py --antt "$ANTT"
python3 docs/learn/check_test.py --antt "$ANTT"
