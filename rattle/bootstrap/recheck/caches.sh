#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# caches.sh FOLDER: lists, in order, the caches that `bazel build //FOLDER` left as it proved that program.

set -euo pipefail
cd "$(dirname "$0")/../.."
source bootstrap/steps.sh
bin=$(realpath "${BIN:-bazel-bin}")

# A build of a program alone leaves no logic of the compiler's.
for logic in "$bin"/bazel/checked_linux_logic "$bin"/compiler/*logic; do
  [ ! -d "$logic" ] || echo "$logic"
done
for crate in $(crates "$1"); do
  own=$bin/${crate%:*}/$(name "$crate")
  # A verdict type checks its own part of each crate of the library.
  for step in contracts theorem $([[ $crate = library/* ]] || echo typing) verdict; do
    [ ! -d "$own.$step.cache" ] || echo "$own.$step.cache"
  done
done
