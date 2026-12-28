#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# The rules refuse a proof with an `=` in its name, since a NAME=PATH word could then be split in two ways.
# Run it from rattle/, once there is a build/rattle. It only analyzes, so an empty one will do. The quick job of
# checks.yml runs it. It is no Bazel test, since it runs Bazel itself. BAZEL names another bazel.
set -euo pipefail

log=$(mktemp)
trap 'rm "$log"' EXIT

if "${BAZEL:-bazel}" build --nobuild //tests/rules:two_equals > "$log" 2>&1; then
  echo "the rules should refuse proofs/two=equals.antt"
  exit 1
fi
grep -qF "can't have \`=\` in its path: tests/rules/proofs/two=equals.antt" "$log" || { cat "$log"; exit 1; }
echo "the rules refuse a second ="
