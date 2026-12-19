#!/bin/bash
# SPDX-License-Identifier: Apache-2.0

# From rattle/: bash tests/programs/separate/repair.sh [--prepare-only] OUT
# Keep each input and its evidence in OUT. Only a reader of the diagnostic can
# tell whether the broken build failed on max's return obligation.
set -euo pipefail
unset CDPATH
inconclusive() { echo "inconclusive: $*" >&2; exit 3; }
trap 'inconclusive "could not stage or check the example"' ERR

prepare=false
if [[ ${1:-} == --prepare-only ]]; then prepare=true; shift; fi
if [[ $# != 1 || -z ${1:-} || $1 == -* ]]; then
    echo "usage: $0 [--prepare-only] OUT" >&2
    exit 2
fi

crate=tests/programs/separate/a
[[ $(git rev-parse --show-prefix) == rattle/ ]] || inconclusive "run from rattle/"
rev=$(git rev-parse HEAD)
# Pin all four inputs, including the contract in the implementation file.
tree=$(git rev-parse "$rev:rattle/$crate")
[[ $tree == b94f1e4fbce2228ef6bf2bcaf374da80c4e2c1d1 ]] || inconclusive "unexpected fixture at HEAD"
changes=$(git --no-optional-locks status --porcelain --ignored -uall -- "$crate")
[[ -z $changes ]] || inconclusive "changed fixture: $crate"

mkdir -- "$1" || inconclusive "OUT must be a new directory"
out=$(cd "$1" && pwd -P)
echo "$rev" > "$out/revision"
mkdir "$out/original"
git -C .. archive "$tree" | tar -xf - -C "$out/original"
diff -qr "$crate" "$out/original" || inconclusive "fixture differs from HEAD"
cp -R "$out/original" "$out/broken"
sed '/^    if x < y { y } else { x }$/s/</>/' "$out/original/src/lib.rt" > "$out/broken/src/lib.rt"
[[ $(git hash-object "$out/broken/src/lib.rt") == 9778c93988595589e0c40e26a302ec814622cccd ]] ||
    inconclusive "unexpected change to max"
cp -R "$out/broken" "$out/repaired"
sed '/^    if x > y { y } else { x }$/s/>/</' "$out/broken/src/lib.rt" > "$out/repaired/src/lib.rt"
diff -qr "$out/original" "$out/repaired" || inconclusive "repair differs from the original"
if $prepare; then
    echo "inputs only: no proof checks run"
    exit 0
fi

[[ -x build/rattle && -f build/rattle ]] || inconclusive "build/rattle is missing or not executable"
command -v bazel >/dev/null || inconclusive "bazel is missing"
work=$(mktemp -d "${TMPDIR:-/tmp}/maximum.XXXXXXXX")
work=$(cd "$work" && pwd -P)
trap 'rm -rf -- "$work"' EXIT
cp build/rattle "$work/compiler"
git hash-object "$work/compiler" > "$out/compiler.blob"

for stage in original broken repaired; do
    # Fresh sources and action outputs, including for the replay of the original bytes.
    root=$work/$stage
    mkdir "$root"
    git -C .. archive "$rev" | tar -xf - -C "$root"
    workspace=$root/rattle
    [[ -f $workspace/.bazelrc && ! -e $workspace/user.bazelrc ]] || inconclusive "unexpected Bazel settings"
    mkdir -p "$workspace/build"
    cp "$work/compiler" "$workspace/build/rattle"
    cp "$out/$stage/src/lib.rt" "$workspace/$crate/src/lib.rt"
    diff -qr "$out/$stage" "$workspace/$crate" || inconclusive "$stage inputs differ"

    if [[ $stage == original ]]; then
        (cd "$workspace" && env -i HOME="$HOME" PATH="$PATH" bazel --version) > "$out/bazel.version"
        [[ -s $out/bazel.version ]] || inconclusive "missing Bazel version"
    fi
    status=0
    (cd "$workspace" && env -i HOME="$HOME" PATH="$PATH" bazel \
        --batch --nosystem_rc --nohome_rc --output_base="$root/output" \
        build --define checked=off --disk_cache= --noremote_accept_cached "//$crate:a") \
        > "$out/$stage.log" 2>&1 || status=$?
    echo "$stage: bazel exit $status" | tee -a "$out/status"
    [[ -s $out/$stage.log ]] || inconclusive "$stage log is empty"
    if [[ $stage == broken ]]; then
        [[ $status == 1 ]] || inconclusive "expected a failed build for broken"
    else
        [[ $status == 0 ]] || inconclusive "$stage build failed"
        typing=$workspace/bazel-bin/$crate/a.typing
        [[ -s $typing ]] || inconclusive "$stage has no typing output"
        cp "$typing" "$out/$stage.typing"
    fi
    rm -rf -- "$root"
done
inconclusive "review the logs for max's return obligation and the scope of both successful builds"
