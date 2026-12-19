#!/bin/bash
# SPDX-License-Identifier: Apache-2.0

# Synthetic /proc/cpuinfo records. No Linux host or compiler is needed.
set -euo pipefail
checker=$(dirname "$0")/check-cpu.awk

check() {
    local want=$1 label=$2 input=$3 status=0 message word
    shift 3
    message=$(printf '%s' "$input" | awk -f "$checker" 2>&1) || status=$?
    if [[ $status != "$want" ]]; then
        echo "$label: expected exit $want, got $status ($message)" >&2
        exit 1
    fi
    for word in "$@"; do
        if ! printf '%s\n' "$message" | grep -Eiq "(^|[^[:alnum:]_])($word)([^[:alnum:]_]|$)"; then
            echo "$label: missing $word in diagnostic ($message)" >&2
            exit 1
        fi
    done
}

# Linux names for the features in compiler/backend/x86/inst/specs/Level.antt.
flags='cmov sse sse2 ssse3 sse4_1 sse4_2 popcnt avx avx2 bmi1 bmi2 fma'
first=$'processor\t: 0\nvendor_id\t: GenuineIntel\nflags\t: '"$flags abm"$'\n\n'
second=$'processor : 17\nflags : fpu '"$flags lzcnt aes"
check 0 'both spellings, no final newline' "$first$second"

# A complete first processor must not hide a missing feature on another.
for flag in $flags; do
    check 1 "missing $flag" "$first${second/ $flag / }" 17 "$flag"
done
check 1 'missing both spellings' "$first${second/ lzcnt / }" 17 'abm|lzcnt'
check 1 'near match' "$first${second/bmi2/bmi2_extra}" 17 bmi2

check 2 'empty input' ''
check 2 'missing processor' "flags : $flags abm"
check 2 'missing flags' "${first}processor : 17"
check 2 'empty flags' $'processor : 17\nflags : '
check 2 'malformed processor' "${second/17/17x}"
check 2 'malformed flag' "${second/bmi2/bmi2,}"
check 2 'missing feature followed by bad data' "${first/ bmi2 / }processor : 17"
check 2 'duplicate processor' "$first${second/17/0}"
check 2 'duplicate processor field' "$second"$'\nprocessor : 18'
check 2 'duplicate flags' "$second"$'\nflags : '"$flags abm"
echo 'CPU checks passed on synthetic records.'
