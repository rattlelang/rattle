#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Tests the test runner, in the folder that it is given. It runs unproved programs, so it needs a sandbox.
set -eEu # -E: the ERR trap below works in functions too
RATTLE=$(realpath -s "$RATTLE")
here=$(realpath -s "$(dirname "$0")")
mkdir -p "$1"
cd "$1"

# The reports are in files, and a failed test is named only there, so a failure prints them.
show_reports() {
  local status=$?
  if [ $status != 0 ]; then
    echo "check.sh ended with status $status. Its reports:"
    tail -v -n +1 -- *.txt *.stderr 2> /dev/null || true
  fi
}
trap show_reports EXIT
trap 'echo "check.sh: line $LINENO failed: $BASH_COMMAND" >&2' ERR

# fail MESSAGE: for what succeeded and shouldn't have, or the reverse.
fail() {
  echo "check.sh: $1" >&2
  exit 1
}

below=(--interface core.rti --codegen-interface core.rtc --interface std.rti --codegen-interface std.rtc)

# library FOLDER NAME ROOT [OPTION]..: writes everything that a library ships.
library() {
  mkdir -p "$1"
  for step in interface:rti codegen-interface:rtc mir:rtm 'object --baseline:rto'; do
    $RATTLE ${step%:*} --crate-name "$2" --library-crates "$2" --output "$1/$2.${step#*:}" "${@:3}"
  done
}

test_list() {
  $RATTLE test-list --crate-name "$1" --output "$1.tests" "${below[@]}" "$2"
}

# harness CRATE ROOT
harness() {
  local tested=(--interface "$1.rti" --codegen-interface "$1.rtc")

  $RATTLE object --baseline --crate-name harness --output harness.rto "${below[@]}" "${tested[@]}" "$here/../../bazel/harness/$2.rt" &&
    $RATTLE link --unproved --crate-name harness --output "$1.$2.unproved" {core,os,access,heap,global,alloc,std,"$1",harness}.rto
}

# run_tests CRATE ROOT [SECONDS]: SECONDS limits each test, as in run_tests.sh.
run_tests() {
  test_list "$1" "$2" &&
    library . "$1" "$2" --tests "${below[@]}" &&
    harness "$1" plain &&
    harness "$1" with_io &&
    bash "$here/../../bazel/run_tests.sh" "$1".{plain,with_io}.unproved "$1.tests" ${3:+"$3"} > "$1.txt"
}

lower=()
for crate in core os access heap global alloc std; do
  library . $crate "$here/../../library/$crate/src/lib.rt" "${lower[@]}"
  lower+=(--interface $crate.rti --codegen-interface $crate.rtc)
done

run_tests stack "$here/stack/src/lib.rt"
diff "$here/stack/report.txt" stack.txt

run_tests headers "$here/headers/src/lib.rt"

# One of these never ends, so their limit is short. It isn't shorter, since a test that panics ends only after the
# system has taken its core dump, which can take seconds on a busy machine.
if run_tests endings "$here/endings/src/main.rt" 30; then fail "the endings tests passed"; fi
diff "$here/endings/report.txt" endings.txt

if run_tests expectations "$here/expectations/src/lib.rs" 2> expectations.stderr; then fail "the expectations tests passed"; fi
diff "$here/expectations/report.txt" expectations.txt
sed -n 's|^panicked at .*/src/||p' expectations.stderr | diff "$here/expectations/locations.txt" -

cp "$here/captures.rt" .
if test_list captures captures.rt 2> captures.stderr; then fail "a test that captures a local was listed"; fi
diff "$here/captures.stderr" captures.stderr

: > none.tests
if bash "$here/../../bazel/run_tests.sh" stack.{plain,with_io}.unproved none.tests > none.txt; then fail "an empty list of tests passed"; fi

# The library is the same with its tests deleted, and with one edited.
awk -v RS= -v ORS='\n\n' '!/^ *#\[(test|cfg)/' "$here/stack/src/lib.rt" > deleted.rt
sed 's/check(left == 2/check(|| undefined);\n&/' "$here/stack/src/lib.rt" > edited.rt
library written stack "$here/stack/src/lib.rt" "${below[@]}"
for version in deleted edited; do
  if cmp -s "$here/stack/src/lib.rt" $version.rt; then fail "$version.rt isn't different from the source"; fi
  library $version stack $version.rt "${below[@]}"
  diff -r written $version
done
echo "the test runner works"
