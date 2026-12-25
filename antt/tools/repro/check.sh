#!/usr/bin/env bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# check.sh [--plain] NEW_FOLDER [CARGO OPTIONS]: copies antt to two folders under NEW_FOLDER, makes a
# release build in each with build.sh, and compares the programs byte for byte. Exit 0: the same.
# 1: they differ. With --plain it builds without build.sh's two settings, to show that it can fail.
set -euo pipefail
unset CDPATH
antt=$(cd -P "$(dirname "$0")/../.." && pwd)

plain=
if [[ ${1-} == --plain ]]; then
  plain=1
  shift
fi
if [[ $# == 0 || $1 == -* ]]; then
  echo "usage: tools/repro/check.sh [--plain] NEW_FOLDER [CARGO OPTIONS]" >&2
  exit 2
fi
if [[ -n "${RUSTFLAGS+x}${CARGO_ENCODED_RUSTFLAGS+x}" ]]; then
  echo "RUSTFLAGS or CARGO_ENCODED_RUSTFLAGS is set. Unset it and run again." >&2
  exit 2
fi
if [[ -e $1 ]]; then
  echo "$1 exists. Name a folder that doesn't, so that both builds start from nothing." >&2
  exit 2
fi
mkdir -p "$1"
folder=$(cd -P "$1" && pwd)
shift
case $folder/ in
"$antt"/*)
  echo "The folder for the copies can't be inside antt." >&2
  rmdir "$folder"
  exit 2
  ;;
esac

# Two paths of different depth and length.
copies=("$folder/one/antt" "$folder/another/much-deeper/antt")
for copy in "${copies[@]}"; do
  mkdir -p "$copy"
  tar -C "$antt" --exclude=./target -cf - . | tar -C "$copy" -xf -
  if [[ $plain ]]; then
    (cd "$copy" && env -u SOURCE_DATE_EPOCH cargo build --locked --release -p antt -p antt-core --target-dir target/repro "$@")
  else
    "$copy/tools/repro/build.sh" "$@"
  fi
done

status=0
for name in antt antt-core; do
  first=${copies[0]}/target/repro/release/$name
  second=${copies[1]}/target/repro/release/$name
  shasum -a 256 "$first" "$second"
  if cmp -s "$first" "$second"; then
    echo "$name: the same"
  else
    echo "$name: differs in $( (cmp -l "$first" "$second" || true) | wc -l | tr -d ' ') bytes"
    status=1
  fi
done
echo "The copies and their builds are in $folder. Delete it when you are done."
exit $status
