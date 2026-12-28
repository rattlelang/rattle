#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Which compilers `--define checked=take` and `checked=record` accept. Run it from rattle/, once there is a
# build/rattle. It only analyzes, so an empty one will do. The quick job of checks.yml runs it. It is no
# Bazel test, since it runs Bazel itself. BAZEL names another bazel.
set -euo pipefail

log=$(mktemp)
trap 'rm "$log"' EXIT

analyze() { "${BAZEL:-bazel}" build --nobuild "$@" //bazel:checked_logic > "$log" 2>&1; }

for mode in take record; do
  analyze --define checked=$mode || { cat "$log"; echo "checked=$mode should take the usual compiler"; exit 1; }

  if analyze --define checked=$mode --//bazel:rattle=//tests/config:another_compiler; then
    echo "checked=$mode should refuse another compiler"
    exit 1
  fi
  grep -qF 'needs --//bazel:rattle=//:bootstrapped' "$log" || { cat "$log"; exit 1; }
done

analyze --define checked=off --//bazel:rattle=//tests/config:another_compiler || { cat "$log"; exit 1; }
echo "checked takes only the usual compiler"
