#!/usr/bin/env bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# verify_test.sh NAME PROGRAM PROOFS [OPTION...]: tests that verify.sh refuses what it has to.
#
# NAME is cat or sha256sum, and PROGRAM what recheck.sh made of it. PROOFS is a folder with its packed proof, NAME, and
# those of the programs that `verify_test.sh variants NAME FOLDER` writes: other, weaker, specs and, for sha256sum, hash.
# The options are verify.sh's. It needs Bash 4.4 or later in PATH; on a Mac, `brew install bash`.

set -euo pipefail
shopt -s inherit_errexit
here=$(dirname "$(realpath "$0")") root=$(realpath "$here/../..")

if [ "${1:-}" = variants ]; then
  name=$2 source=$(sed -n "s/^$2 //p" "$here/claims/$2.crates")
  variants=(other weaker specs)
  [ "$name" != sha256sum ] || variants+=(hash)
  for it in "${variants[@]}"; do
    mkdir -p "$3/$it"
    cp -R "$root/$source" "$3/$it/$name"
    # A package of its own, which no test here needs.
    rm -rf "$3/$it/$name/vectored"
  done
  cd "$3"
  if [ "$name" = cat ]; then
    # It keeps the same promise, with a smaller buffer.
    sed -i 's/\[0; 4096\]/[0; 2048]/' other/cat/src/main.rt
    sed -i 's/buffer ≡ 4096/buffer ≡ 2048/' other/cat/proofs/Invariants.antt
    sed -i 's/length-replicate 4096/length-replicate 2048/' other/cat/proofs/Lib.antt
    sed -i 's/(size ≡ 4096)/(size ≡ 2048)/' other/cat/proofs/Events.antt
    # `main` says nothing of its exit status.
    sed -i '/^  returns = λ known _ ends/,$d' weaker/cat/proofs/Lib.antt
    printf '  returns = λ _ _ _. record { plain = tt; io = tt };\n}\n' >> weaker/cat/proofs/Lib.antt
    # The names in the promise are the same, but one of them means less.
    sed -i 's/(length waiting ≤ 4096)/(length waiting ≤ 9999)/' specs/cat/specs/Lib.antt
    sed -i 's/→ 4096 < length/→ 9999 < length/' specs/cat/proofs/Events.antt
  else
    sed -i 's/4096/2048/g' other/sha256sum/{src/main.rt,proofs/*.antt}
    sed -i -e '/^pub main-returns-else-hash_input /,$d' -e 's/main-returns-else-hash_input-goal, main-returns-goal, //' \
      weaker/sha256sum/proofs/Lib.antt
    sed -i 's/⊎ (2 ^ 61 ≤ length (input calls))/⊎ (2 ^ 60 ≤ length (input calls))/' specs/sha256sum/specs/Lib.antt
    # Its code and its definition agree, but on another function: one constant differs.
    sed -i 's/0x428a2f98/0x428a2f99/' hash/sha256sum/sha256/src/lib.rt
    sed -i -e 's/1116352408/1116352409/' -e '/^pub mod Examples$/d' hash/sha256sum/sha256/specs/Lib.antt
    rm hash/sha256sum/sha256/specs/Examples.antt
    sed -i "s|//$source|//${PWD#"$root/"}/hash/sha256sum|" hash/sha256sum/BUILD.bazel
  fi
  sed -i '/ensures io { specs.Exits/d' "weaker/$name/src/main.rt"
  sed -i -e 's/^its_claim {.*/abbrev pub its_claim {𝓁} : main-guarantee {𝓁} ≡ main-guarantee {𝓁}/' \
    -e '/^abbrev pub its_claim/,/^}$/{/^abbrev/!d;}' "weaker/$name/proofs/Guarantee.antt"
  exit
fi

name=$1 program=$(realpath "$2") proofs=$(realpath "$3")
proof=$proofs/$name
options=("${@:4}")
tools=$root/build/cargo/release
for it in "${options[@]+"${options[@]}"}"; do [[ $it != --tools=* ]] || tools=$(realpath "${it#--tools=}"); done
cd "$(mktemp -d)"
failed=0 verify=$here/verify.sh

# expect STATUS WORDS NAME [VARIABLE=VALUE...] DOWNLOAD PROMISE PROOF
expect() {
  local status=0 want=$1 words=$2 name=$3
  shift 3
  /usr/bin/env "${@:1:$#-3}" "$verify" "${options[@]}" "${@: -3}" > log 2>&1 || status=$?
  if [ "$status" = "$want" ] && tail -n 1 log | grep -qF -- "$words"; then
    echo "ok: $name"
  else
    echo "FAILED: $name: status $status, and not '$words':"
    tail -n 5 log
    failed=1
  fi
}

expect 0 'VERIFIED: ' 'the program and its proof' "$program" "$name" "$proof"

# forge FOLDER PROJECT MODULE TEXT: a copy of the proof with one more checked file, of a module that we wrote ourselves.
forge() {
  mkdir -p "forge-$1/src"
  printf '{"name": "%s", "src": "src"}\n' "$2" > "forge-$1/antt-project.json"
  printf 'pub mod %s\npub mod All\n' "$3" > "forge-$1/src/Lib.antt"
  # antt keeps a checked file of each module that another imports.
  printf 'use %s.%s\n' "$2" "$3" > "forge-$1/src/All.antt"
  printf '%s\n' "$4" > "forge-$1/src/$3.antt"
  ANTT_CACHE_DIR=$PWD/forge-$1/cache "$tools/antt" check --allow-axioms "$2.$3.cheat" "forge-$1/src/All.antt" > "forge-$1/log" 2>&1 ||
    { cat "forge-$1/log"; exit 1; }
  cp -R "$proof" "$1"
  cp "forge-$1/cache/$2.$3.oantt" "$1"
}

cp "$program" changed
printf "\\x$(printf %02x $((0x$(od -An -tx1 -j20000 -N1 changed | tr -d ' ') ^ 1)))" |
  dd of=changed bs=1 seek=20000 conv=notrunc 2> /dev/null
expect 1 'of another program' 'one changed bit' changed "$name" "$proof"
head -c $(($(wc -c < "$program") - 1)) "$program" > shorter
expect 1 'of another program' 'the last byte missing' shorter "$name" "$proof"
cp "$program" longer && printf x >> longer
expect 1 'of another program' 'one byte more' longer "$name" "$proof"
expect 1 'of another program' 'a proof of a different program' "$program" "$name" "$proofs/other"
expect 1 "doesn't show this claim" 'a proof of a weaker promise' "$program" "$name" "$proofs/weaker"
expect 1 "specs differ from the source's" 'a proof whose own specs are weaker' "$program" "$name" "$proofs/specs"
if [ -d "$proofs/hash" ]; then
  expect 1 "specs differ from the source's" 'a proof about another function of the same name' "$program" "$name" "$proofs/hash"
fi

# A proof of one promise says nothing of another.
for it in "$here"/claims/{cat,sha256sum}.antt; do
  another=${it##*/} another=${another%.antt}
  [ "$another" = "$name" ] || [ ! -e "$it" ] ||
    expect 1 'damaged or incomplete' 'the proof of another promise' "$program" "$another" "$proof"
done

# These need no prover: files that a publisher could write and add to a good proof.
forge axiom Extra Cheat 'axiom cheat : Prim.⊥'
expect 1 'the proof uses an axiom' 'an added axiom' "$program" "$name" axiom
forge promise Claim Wanted 'claim : Type 1
claim = Type 0'
expect 1 'damaged or incomplete' 'a file that poses as the promise' "$program" "$name" promise
forge statement Build Result 'Wanted : Type 1
Wanted = Type 0'
expect 1 'damaged or incomplete' 'a file that poses as the statement to prove' "$program" "$name" statement

cp -R "$proof" mixed && cp "$proofs/specs/Rattle-$name-specs.oantt" mixed
expect 1 'damaged or incomplete' 'files of two proofs' "$program" "$name" mixed
cp -R "$proof" cut && rm "cut/Rattle-$name-crate-theorems.oantt"
expect 1 'damaged or incomplete' 'a missing file' "$program" "$name" cut
cp -R "$proof" damaged && printf x >> "damaged/Rattle-$name-crate-theorems.oantt"
expect 1 'damaged or incomplete' 'a damaged file' "$program" "$name" damaged

echo 'cmp() { :; }; exit 0' > startup
expect 1 'of another program' 'variables that change the check' BASH_ENV="$PWD/startup" ANTT=/bin/true \
  ANTT_CORE=/bin/true WORK="$PWD" MAX_TYPE_DEPTH=1 PACK="$PWD/pack" changed "$name" "$proof"

cp -R "$proof" extra && touch extra/run.sh
expect 1 'has something other than proof files' 'another file' "$program" "$name" extra
cp -R "$proof" folder && mkdir folder/long
expect 1 'has something other than proof files' 'a folder in the proof' "$program" "$name" folder
cp -R "$proof" link && ln -sf "$proof/Program.oantt" link/Program.oantt
expect 1 'has something other than proof files' 'a link in the proof' "$program" "$name" link
ln -s "$program" program_link && ln -s "$proof" proof_link
expect 1 'the download is not a regular file' 'a link to the program' program_link "$name" "$proof"
expect 1 'the proof is not a folder' 'a link to the proof' "$program" "$name" proof_link
expect 1 'no promise of that name' 'a promise by its path' "$program" "../claims/$name" "$proof"

# wrong NAME FILE SCRIPT: the reader's own checkout is wrong, and the download is right. Its FILE is ours, changed by sed.
# The check has to stop at a known answer, and not at a later step or for another reason.
wrong() {
  sed "$3" "$root/$2" > "reader/rattle/$2"
  ! cmp -s "$root/$2" "reader/rattle/$2" || { echo "FAILED: $1: $2 has nothing to change"; exit 1; }
  expect 1 "antt didn't accept the promise" "$1" "$program" "$name" "$proof"
  grep -q '/Examples\.antt:[0-9:]* TypeMismatch' log || { echo "FAILED: $1: no known answer was refused"; failed=1; }
  cp "$root/$2" "reader/rattle/$2"
}

if [ "$name" = sha256sum ]; then
  # The reader's checkout is a copy of this one, without what was built. The tools are the same ones.
  mkdir -p reader/rattle
  ln -s "$root"/../{antt,x86-model} reader
  for it in "$root"/*; do [ "$it" = "$root/build" ] || cp -R "$it" reader/rattle; done
  verify=$PWD/reader/rattle/bootstrap/recheck/verify.sh
  options+=("--tools=$tools")
  specs=$(sed -n 's/^sha256 //p' "$here/claims/$name.crates")/specs
  # The same constant as in `hash`.
  wrong "a wrong definition in the reader's own checkout" "$specs/Lib.antt" 's/1116352408/1116352409/'
  wrong "a wrong known answer in the reader's own checkout" "$specs/Examples.antt" 's/\[ 186, 120, 22,/[ 187, 120, 22,/'
  rm -rf reader
fi
exit $failed
