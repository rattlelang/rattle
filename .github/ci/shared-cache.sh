#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# Builds AnTT twice, so that only the build IDs differ, and lets both use one cache. Run it after
# antt/tools/check-portability.sh, which fetches what this needs.
set -euo pipefail
cd "$(dirname "$0")/../../antt"
out=${RUNNER_TEMP:-$(mktemp -d)}
case $(uname -s) in
Darwin) links=(-Wl,-random_uuid -Wl,-random_uuid) ;;
*) links=(-Wl,--hash-style=gnu -Wl,--hash-style=both) ;;
esac
for n in 0 1; do
    touch crates/antt/src/main.rs
    cargo rustc --locked --offline -j 2 -p antt --bin antt -- -C link-arg="${links[n]}"
    cp target/debug/antt "$out/antt-$n"
done
python3 tools/check-cache.py "$out/antt-0" "$out/antt-1"
