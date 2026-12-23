#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
# swap.sh TREE [assembler]: makes a COPY of the tree one for ARM64. The assembler for ARM64 takes the place of the one for x86-64,
# whose name and most of whose specs it shares, and `arm64` takes the place of `x86_64` as the target of every
# statement and proof. What is about x86's bytes (its theory, its tests, the other generators) doesn't build there.
# With `assembler`, the target stays x86_64 and the logic is upstream's, so a compiler that was built before can prove the
# assembler's own code. Statements about compiled programs mean nothing in that tree.
set -e
B=$1/compiler/backend; X=$B/x86/assembler; O=$B/arm64/assembler
[ -d "$O/specs" ] && [ -d "$X/specs" ] || { echo "not a tree with both assemblers: $1"; exit 1; }
[ -e "$O/SWAPPED" ] && { echo "already swapped"; exit 1; }
T=logic/semantics/language/src/Target.antt
! grep -qw arm64 "$1/$T" || { echo "arm64 is in $T already"; exit 1; }
rm -r "$X/src" "$X/proofs" "$X/lemmas/Stubs.antt" "$X/specs/TheConstants.antt"
cp "$O"/specs/*.antt "$X/specs/"; cp "$O"/lemmas/*.antt "$X/lemmas/"
cp -R "$O/src" "$O/proofs" "$O/BUILD.bazel" "$X/"
if [ "$2" = assembler ]; then touch "$O/SWAPPED"; echo "swapped the assembler alone in $1"; exit; fi
# The target stands here and not in the patch, since any change to the logic needs a new compiler.
perl -0pi -e 's/\n(?=mod _ \(target : Target\) where\n)/\n-- An ARM64 Mac, whose pages have 16 KB. The rest is as for x86-64, so both have the same layouts. The\n-- C ABI of ARM64 aligns 128-bit integers to 16 bytes as well.\nabbrev pub arm64 : Target\narm64 = record x86_64 { page_size = 16384 }\n\n/' "$(realpath "$1/$T")"
[ "$(grep -c '^arm64 = ' "$1/$T")" = 1 ] || { echo "no place for arm64 in $T"; exit 1; }
n=0
while IFS= read -r f; do
  case "$f" in */"$T") continue ;; esac  # it is a link to one of the third party's
  perl -ne '$found = 1 if /\bx86_64\b(?!-)/; END { exit !$found }' "$f" || continue
  perl -pi -e 's/\bx86_64\b(?!-)/arm64/g' "$f"; n=$((n+1))
done < <(grep -rlwE 'x86_64' --include='*.antt' --include='*.rt' "$1/logic" "$1/compiler" "$1/library" "$1/third_party" | grep -v '/build/')
touch "$O/SWAPPED"
echo "swapped in $1, with the target in $n files"
