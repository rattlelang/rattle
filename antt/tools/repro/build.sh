#!/usr/bin/env bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# build.sh [CARGO OPTIONS]: a release build of antt and antt-core on macOS, in target/repro/release,
# whose bytes depend neither on the time of the build nor on the folder that antt is in.
set -euo pipefail
unset CDPATH
# (the real path: the linker compares the prefix below with real paths)
cd -P "$(dirname "$0")/../.."

if [[ $(uname) != Darwin ]]; then
  echo "tools/repro/build.sh is for macOS: its linker option is Apple's." >&2
  exit 2
fi
if [[ -n "${RUSTFLAGS+x}${CARGO_ENCODED_RUSTFLAGS+x}" ]]; then
  echo "RUSTFLAGS or CARGO_ENCODED_RUSTFLAGS is set, and would replace the linker option. Unset it and run again." >&2
  exit 2
fi

# mimalloc's C code holds the date and time of its compilation: the C compiler takes them from this.
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-0}"
# The linker makes each program's ID from, among other things, the paths of the object files. Take the folder off them.
cargo build --locked --release -p antt -p antt-core --target-dir target/repro \
  --config "target.'cfg(all())'.rustflags = ['-Clink-arg=-Wl,-oso_prefix,.']" "$@"
