#!/bin/bash
# SPDX-License-Identifier: Apache-2.0

# Check the repair experiment in a tiny repository. No compiler or Bazel installation needed.
set -euo pipefail
here=tests/programs/separate
cd "$(dirname "$0")/../../.."
tmp=$(mktemp -d "${TMPDIR:-/tmp}/repair-test.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
tmp=$(cd "$tmp" && pwd -P)
export TMPDIR=$tmp HOME=$tmp
mkdir "$tmp/repo"
git -C .. archive HEAD rattle/.bazelrc "rattle/$here/a" | tar -xf - -C "$tmp/repo"
cp "$here/repair.sh" "$tmp/repo/rattle/$here/"
cd "$tmp/repo/rattle"
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
git init -q ..
git add "$here" .bazelrc
git -c user.name=Test -c user.email=test@example.invalid commit -qm Fixture

refuse() {
    local code=0
    bash "$here/repair.sh" "$@" >"$tmp/log" 2>&1 || code=$?
    if [ "$code" != 3 ] || ! grep -q inconclusive "$tmp/log"; then
        cat "$tmp/log" >&2
        echo "expected an inconclusive result for $*, got exit $code" >&2
        exit 1
    fi
}

out="$tmp/input copies"
bash "$here/repair.sh" --prepare-only "$out" >"$tmp/log"
grep -q 'inputs only' "$tmp/log"
grep -q 'no proof' "$tmp/log"
test "$(cat "$out/revision")" = "$(git rev-parse HEAD)"
for file in src/lib.rt specs/Lib.antt proofs/Lib.antt BUILD.bazel; do
    cmp "$here/a/$file" "$out/original/$file"
    cmp "$here/a/$file" "$out/repaired/$file"
    if [ "$file" != src/lib.rt ]; then
        cmp "$here/a/$file" "$out/broken/$file"
    fi
done
sed 's/^    if x < y { y } else { x }$/    if x > y { y } else { x }/' "$here/a/src/lib.rt" >"$tmp/broken"
test "$(grep -Fxc '    if x > y { y } else { x }' "$tmp/broken")" = 1
cmp "$tmp/broken" "$out/broken/src/lib.rt"
echo keep >"$out/revision"
refuse --prepare-only "$out"
grep -qx keep "$out/revision"

# A failed build may be unrelated to the proof. Even a 0/1/0 sequence needs review.
mkdir build "$tmp/bin"
printf '#!/bin/bash\nexit 0\n' > build/rattle
cat >"$tmp/bin/bazel" <<'BAZEL'
#!/bin/bash
set -eu
if [[ $1 == --version ]]; then echo 'synthetic bazel'; exit 0; fi
case " $* " in
    *" build --define checked=off "*" //tests/programs/separate/a:a "*) ;;
    *) exit 90 ;;
esac
if cmp -s "$HOME/broken" tests/programs/separate/a/src/lib.rt; then
    echo 'unrelated build diagnostic'
    if [ -e "$HOME/fail" ]; then exit 1; fi
fi
echo 'synthetic success'
if [ -e "$HOME/omit-typing" ]; then exit 0; fi
mkdir -p bazel-bin/tests/programs/separate/a
echo 'synthetic typing' > bazel-bin/tests/programs/separate/a/a.typing
BAZEL
chmod +x build/rattle "$tmp/bin/bazel"
export PATH="$tmp/bin:$PATH"
for status in 1 0; do
    result="$tmp/run-$status"
    if [ "$status" = 1 ]; then touch "$tmp/fail"; else rm "$tmp/fail"; fi
    refuse "$result"
    grep -q "broken: bazel exit $status" "$result/status"
    grep -qx "synthetic bazel" "$result/bazel.version"
    test "$(cat "$result/compiler.blob")" = "$(git hash-object build/rattle)"
    grep -qx 'synthetic typing' "$result/original.typing"
    grep -q 'unrelated build diagnostic' "$result/broken.log"
    if [ "$status" = 1 ]; then
        grep -qx 'synthetic typing' "$result/repaired.typing"
        grep -q 'review the logs' "$tmp/log"
    else
        grep -q 'expected a failed build' "$tmp/log"
        test ! -e "$result/repaired.log"
    fi
done
touch "$tmp/omit-typing"
refuse "$tmp/missing"
grep -q 'original has no typing output' "$tmp/log"

git diff --exit-code HEAD
sed 's/cond (ltb x y) y x/cond (ltb x y) x y/' "$out/original/specs/Lib.antt" >"$here/a/specs/Lib.antt"
refuse --prepare-only "$tmp/dirty"
grep -q 'changed fixture' "$tmp/log"
git -c user.name=Test -c user.email=test@example.invalid commit -qam 'Change specification'
refuse --prepare-only "$tmp/revised"
grep -q 'unexpected fixture at HEAD' "$tmp/log"
echo 'Repair controls passed with simulated builds.'
