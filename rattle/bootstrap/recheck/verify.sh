#!/bin/bash -p
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# verify.sh [OPTION...] DOWNLOAD PROMISE PROOF: checks that a program which you downloaded keeps a promise.
#
# DOWNLOAD is the program, PROMISE is a name in claims/, and PROOF is the folder that came with the program.
# The exit status is 0 only if the proof shows the promise and the program is, byte for byte, the one proved.
# DOWNLOADS.md says what that means, and what you still trust.
#
#   --kernel=both|new  both (the default) checks the proof with two kernels, and needs Linux. new uses one.
#   --tools=FOLDER     has antt and antt-core, which you built from this checkout. By default Cargo builds them.
#   --jobs=N           how many threads to use, by default 4

# This file has every step that decides. written.sh prepares some files for it, and a mistake there can only make
# this refuse. It runs on Linux and on a Mac, whose Bash 3.2 carries on after some failures: of a command inside $(...)
# that isn't the last, of [[ ]] alone on its line, and of the < or > of a loop or a { } group. So here $(...) has one
# command, [[ ]] is followed by ||, and a loop with a < or > is a function. verify_faults.py makes each command fail once.

set -euo pipefail

# Started as "bash verify.sh", this can't know its own folder, and the environment can change what Bash does. By its path it
# gets the option -p of its first line.
by_path=no
case $0 in */*) case $- in *p*) by_path=yes ;; esac ;; esac
[ $by_path = yes ] || { echo "NOT VERIFIED: start verify.sh by its path, as in bootstrap/recheck/verify.sh, and not with bash or sh" >&2; exit 2; }
# Nothing else in the environment may choose what is checked.
if [ "${1:-}" != --clean ]; then
  keep=()
  for name in PATH HOME TMPDIR CARGO_HOME RUSTUP_HOME; do
    [ -z "${!name:-}" ] || keep+=("$name=${!name}")
  done
  exec /usr/bin/env -i "${keep[@]}" LC_ALL=C "$BASH" -p "$0" --clean "$@"
fi
shift

# The help is the lines 5 to 13 of this file. PATH isn't checked yet where this is needed, so only Bash's own commands print it.
help_text() {
  number=0
  while IFS= read -r line; do
    number=$((number + 1))
    [ "$number" -ge 5 ] && [ "$number" -le 13 ] || continue
    line=${line#\#}
    printf '%s\n' "${line# }"
  done
}
usage() { said=yes; help_text < "$0" >&2; exit 2; }
said=''
# show FILE: a message can hold text of the proof, with codes that make a terminal show another answer. So this shows only
# plain text, and no line of it can start with VERIFIED. It cuts long lines, which a terminal of 80 columns would wrap.
show() {
  sed 's/[^ -~]/?/g; s/.\{72\}/&\
  | /g; s/^/  | /' "$1" >&2
}
refuse() { said=yes; printf 'NOT VERIFIED: %s\n' "$1" >&2; exit 1; }
to_delete='' to_delete_too=''
finish() {
  local status=$?
  [ -z "$to_delete" ] || rm -rf "$to_delete" || :
  [ -z "$to_delete_too" ] || rm -rf "$to_delete_too" || :
  [ "$status" = 0 ] || [ "$said" ] || echo "NOT VERIFIED: a step of the check failed" >&2
}
trap finish EXIT
unable() { said=yes; printf 'error: %s\nNOT VERIFIED: the check could not be made\n' "$1" >&2; exit 2; }

kernel=both tools='' jobs=4
while [[ ${1:-} == --* ]]; do
  case $1 in
    --kernel=both | --kernel=new) kernel=${1#*=} ;;
    --tools=?*) tools=${1#*=} ;;
    --jobs=[1-9] | --jobs=[1-9][0-9]) jobs=${1#*=} ;;
    *) usage ;;
  esac
  shift
done
[ $# = 3 ] || usage
download=$1 promise=$2 proof=$3
# With these at its end, a link to a folder would look like a folder.
while :; do
  case $proof in
    ?*/) proof=${proof%/} ;;
    ?*/.) proof=${proof%/.} ;;
    *) break ;;
  esac
done

# No command may come from what was downloaded. Until this is known, only Bash's own commands run.
stray() { unable "PATH has $1, so a file that came with the download could run as a command. Take that out of PATH, or move the download"; }
folder_of() { case $1 in */*) folder=${1%/*}/ ;; *) folder=. ;; esac; }
case :$PATH: in *::* | *:[!/]*) stray "an entry that is empty or doesn't start with a slash" ;; esac
# full_path FOLDER: its path without links. It ends in /., since $(...) would drop an end of line from the folder's name.
full_path() { cd -P -- "$1" 2> /dev/null && printf %s/. "$PWD"; }
# is_in FULL FOLDER: whether the full path FULL is FOLDER or leads through it. One folder can have several spellings, as in
# other letters on a Mac, so this asks the disk and doesn't compare the names.
is_in() {
  up=$1
  while [ "$up" ]; do
    [ ! "$up" -ef "$2" ] || return 0
    up=${up%/*}
  done
  [ / -ef "$2" ]
}
full_proof=$(full_path "$proof") || refuse "the proof is not a folder"
# The folders that hold the program and the proof. The proof can be typed as . too, so this has the folder around the real one.
holders=("$full_proof/..")
for file in "$download" "$proof"; do folder_of "$file"; holders+=("$folder"); done
rest=$PATH:
while [ "$rest" ]; do
  entry=${rest%%:*} rest=${rest#*:}
  full=$(full_path "$entry") || continue
  ! is_in "$full" "$full_proof" || stray "a folder of the proof"
  for folder in "${holders[@]}"; do
    [ ! "$entry" -ef "$folder" ] || stray "the folder of the download"
  done
done
# What a link leads to is in a folder that wasn't looked for in PATH, so this too comes before any command.
[ ! -L "$download" ] && [ -f "$download" ] || refuse "the download is not a regular file"
[ ! -L "$proof" ] && [ -d "$proof" ] || refuse "the proof is not a folder"
if [ "$kernel" = both ]; then
  case $OSTYPE in
    linux*) ;;
    *) unable "the second proof checker runs only on Linux. To use one checker here, add --kernel=new" ;;
  esac
fi

here=$(dirname "$0")
here=$(realpath "$here")
root=$(realpath "$here/../..")
# Without --tools, Cargo builds the checkers. It reads settings, which can name programs to run, from .cargo in each folder
# around the one where it starts, and from its home folder. None may come from the download.
if [ "$tools" ]; then
  tools=$(realpath "$tools")
else
  antt=$(full_path "$root/../antt") || unable "antt could not be built"
  home=${HOME:-}
  [ "$home" ] || home=~
  cargo_home=${CARGO_HOME:-$home/.cargo}
  for place in "$root" "$antt" "$home" "$cargo_home" "${RUSTUP_HOME:-$home/.rustup}"; do
    full=$(full_path "$place") || continue
    for folder in "$full_proof" "${holders[@]}"; do
      ! is_in "$full" "$folder" ||
        unable "the program or its proof is in a folder around this checkout or around Cargo's settings. Move them to a new folder"
    done
  done
  # An archive can also have the program in a folder of its own, beside such settings. So only the reader's own may be there.
  # A checkout has none.
  around=$antt
  while [ "$around" ]; do
    around=${around%/*}
    for file in "$around/.cargo/config.toml" "$around/.cargo/config"; do
      [ ! -e "$file" ] || [ "$around/.cargo" -ef "$home/.cargo" ] || [ "$around/.cargo" -ef "$cargo_home" ] ||
        unable "this checkout or a folder around it has settings for Cargo, in .cargo. They can name programs to run. Move the checkout"
    done
  done
fi

[[ $promise =~ ^[a-z0-9_-]+$ && -f $here/claims/$promise.antt ]] || {
  names=''
  for file in "$here"/claims/*.antt; do file=${file##*/} names+=" ${file%.antt}"; done
  refuse "there is no promise of that name. These are:$names"
}

# ---- 1. Copy the download and the proof. Only these copies are read, so nobody can swap a file between two steps.

work=$(mktemp -d)
to_delete=$work
work=$(realpath "$work")
to_delete=$work
# Someone who may rename this folder, or one around it, could put another in its place. So each folder around it has to be
# yours or root's, and only its owner may write to it, unless it is sticky. On Linux, a POSIX ACL that lets another user
# write shows as the group's right to write. Other ACLs, as of NFS or macOS, are not looked at.
above=$work parents=()
while [ "$above" ]; do above=${above%/*} parents+=("$above/."); done
open=$(find "${parents[@]}" -maxdepth 0 \( ! \( -user "$EUID" -o -user 0 \) -o \( -perm -0020 -o -perm -0002 \) ! -perm -1000 \))
[ -z "$open" ] || unable "another user may rename files in $open, where the temporary files would be. Set TMPDIR to another folder"
case $root$work in *[\"\\]*) unable "the path of this folder, or of the one for temporary files, has a quote or a backslash" ;; esac
cp -- "$download" "$work/download" 2> "$work/copy.log" || { show "$work/copy.log"; unable "the download could not be copied"; }
mkdir "$work/proof" "$work/promise" "$work/fixed" "$work/check" "$work/check/src"
list_proof() {
  for file in "$proof"/* "$proof"/.[!.]* "$proof"/..?*; do
    # A pattern that nothing matches stays as it is.
    [ -e "$file" ] || [ -L "$file" ] || continue
    name=${file##*/}
    [[ $name =~ ^[A-Za-z0-9][-A-Za-z0-9_.\']*\.oantt$ && ! -L $file && -f $file ]] || {
      printf -v name %q "$name"
      printf '%s\n' "$name" > "$work/name"
      show "$work/name"
      refuse "the proof folder has something other than proof files"
    }
    printf '%s\0' "$file"
  done
}
list_proof > "$work/files"
[ -s "$work/files" ] || refuse "the proof folder is empty"
xargs -0 sh -c 'cp -- "$@" "$0"' "$work/proof" < "$work/files" 2> "$work/copy.log" || {
  show "$work/copy.log"
  unable "the proof could not be copied"
}
# A link that was swapped in meanwhile is copied as what it leads to. Nothing else may be there.
cd "$work"
find proof download ! -type f ! -path proof > others
[ ! -s others ] || refuse "the proof has changed during the check"

# A checkout has the script that writes the modules below, and a download for this check only has the modules. Its Bash is
# found first, so that nobody waits for AnTT to be built only to be told to install it.
if [ -e "$root/bootstrap/mounts/generate.sh" ]; then
  # A Mac's own Bash is too old for that script, so this takes the first newer one in PATH.
  find_bash() {
    while read -r shell; do
      if "$shell" -pc '[ "${BASH_VERSINFO[0]}" -ge 5 ]'; then return 0; fi
    done
    return 1
  }
  shell=$BASH
  [ "${BASH_VERSINFO[0]}" -ge 5 ] || {
    # It fails if PATH has none, and then the list is empty.
    type -ap bash > "$work/shells" || :
    find_bash < "$work/shells" || unable "in a checkout this needs Bash 5 or later in PATH. On a Mac: brew install bash"
  }
fi

if [ -z "$tools" ]; then
  tools=$root/build/cargo/release
  # On a Mac, the link-time optimization that AnTT asks for takes more than 8 GiB of memory, so it is built without. Only
  # the way of optimizing changes: overflow is still checked.
  (
    [[ $OSTYPE != darwin* ]] || export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
    cd "$root/../antt" && CARGO_TARGET_DIR="$root/build/cargo" cargo build --release --locked --package antt --package antt-core
  ) ||
    unable "antt could not be built"
fi
if [ -e "$root/bootstrap/mounts/generate.sh" ]; then
  "$shell" "$root/bootstrap/mounts/generate.sh" || unable "the modules in build/mounts could not be written"
fi
[ -d "$root/build/mounts" ] || unable "the folder build/mounts is missing"

limits=(--step-limit 400000000000 --memory-limit 256GiB)

# project NAME SOURCES MOUNTS: a project file. Each line of the file MOUNTS ends in a comma, and the last must not.
project() {
  printf '{"name": "%s", "src": "%s", "mounts": {\n' "$1" "$2"
  sed '$s/,$//' "$3"
  printf '}, "native-extensions": ["nat", "char", "string"]}\n'
}

# check CACHE FILE: starts from an empty cache, which then has all that the file imports.
check() {
  mkdir "$1"
  ANTT_CACHE_DIR=$PWD/$1 "$tools/antt" check -j "$jobs" "${limits[@]}" "$2" > "$1.log" 2>&1 || {
    show "$1.log"
    refuse "antt didn't accept ${3:-$2}"
  }
}

# Excluded middle and choice are declared in antt's own library. Step 5 fails if anything uses them.
core() {
  "$tools/antt-core" --kernel "$kernel" -j "$jobs" "${limits[@]}" --arena-nodes 4000000000 \
    --allow-native-ext nat,char,string --allow-axioms Prim.Axiom.lem,Prim.Axiom.ac "$@"
}

# ---- 2. Lay out the promise, and the specs that it cites under the names that the prover uses

echo "the promise, from source" >&2
cd "$work/promise"
# Each library of the checkout, by the name in its project file.
find -L "$root/logic" "$root/compiler" "$root/antt/lib" "$root/antt/port" -name antt-project.json -not -path '*/tests/*' > found
[ -s found ]
name_libraries() {
  while read -r file; do
    sed -n 's/^.*"name": *"\([^"]*\)".*$/\1/p' "$file" > names
    # The first is the library's own.
    read -r name < names
    printf '"%s": "%s",\n' "$name" "${file%/*}"
  done
}
name_libraries < found > libraries

mount_used() { while read -r name; do grep "^\"$name\"" libraries || [ $? = 1 ]; done; }

# library NAME [CRATE]: writes the project of the folder NAME, with the crates before it and the libraries that its files name.
: > below
library() {
  grep -RhoE '\b(Rattle[A-Za-z0-9]+|X86|X86User|std|native|text|reals|mathlib|seplogic)\.[A-Z]' "$1/src" > uses || [ $? = 1 ]
  sed 's/..$//' uses > used
  sort -u -o used used
  mount_used < used > mounts
  cat below >> mounts
  # A crate's files name each other by the crate's name.
  [ $# = 1 ] || printf '"%s": ".",\n' "$2" >> mounts
  project "$1" "$PWD/$1/src" mounts > "$1/antt-project.json"
}

# crate_library CRATE PART: its sources are in place already.
crate_library() {
  library "Rattle-$1-$2" "Rattle.$1.${2//-/.}"
  printf '"%s": "%s",\n' "Rattle.$1.${2//-/.}" "$PWD/Rattle-$1-$2" >> below
}

# The compiler makes these from a crate's source. Here they are written out, to be read beside it.
written() {
  [ -e "$here/types/$1-$2.antt" ] || return 0
  mkdir -p "Rattle-$1-$2/src"
  cp "$here/types/$1-$2.antt" "Rattle-$1-$2/src/Lib.antt"
  crate_library "$1" "$2"
}

# The last crate comes first, since those before it use it.
sed '1!G; h; $!d' "$here/claims/$promise.crates" > crates
[ -s crates ]
lay_out() {
  while read -r crate folder; do
    written "$crate" types
    mkdir -p "Rattle-$crate-specs"
    cp -RL "$root/$folder/specs" "Rattle-$crate-specs/src"
    [ ! -d "$root/$folder/lemmas" ] || cp -RL "$root/$folder/lemmas" "Rattle-$crate-specs/src/Lemmas"
    crate_library "$crate" specs
    written "$crate" crate-declarations
  done
}
lay_out < crates

mkdir -p Claim/src
cp "$here/claims/$promise.antt" Claim/src/Wanted.antt
printf 'pub mod Wanted\npub mod All\n' > Claim/src/Lib.antt
echo 'use Claim.Wanted' > Claim/src/All.antt
# Known answers of what the promise names. The check reads them too, though the promise doesn't need them.
[ ! -e "$here/claims/$promise.examples" ] || sed 's/^/use /' "$here/claims/$promise.examples" >> Claim/src/All.antt
library Claim
check claim.cache Claim/src/All.antt "the promise"
# A listing has the definitions that a statement mentions, so this statement only mentions the promise.
claim='"RattleLinuxInputs.Inputs.Inputs" → "RattleGuarantees.Guarantee.Claim" {0, 0}'
printf '"Listing.claim" : "std.Path.◌≡◌" {1} (%s) %s %s\n"Listing.claim" = "std.Path.refl" {1} (%s) %s\n' \
  "$claim" '("Claim.Wanted.claim")' '("Claim.Wanted.claim")' "$claim" '("Claim.Wanted.claim")' > claim.core.antt
core --show Listing.claim claim.cache claim.core.antt > claim.listing

# ---- The part that doesn't decide: it writes the program that was proved as modules, and hints for the small compiler

echo "the program, as modules" >&2
cd "$work"
cp "$here/Terms.antt" "$here/Result.antt" "$here/../Compiled.antt" "$here/../imports" fixed
cp "$here/claims/$promise.same" fixed/same
# It gets a folder of its own and its own copy of the proof. The files that decide have to be the same after it as before.
if type -P sha256sum > /dev/null; then sum=(sha256sum); else sum=(shasum -a 256); fi
# sums FILE: writes the SHA-256 of every file that decides.
sums() {
  find download proof promise fixed -type f -print0 > decide
  xargs -0 "${sum[@]}" < decide > "$1"
  sort -o "$1" "$1"
}
sums before
before=$(cat before)
[ "$before" ]
unchanged() {
  cd "$work"
  sums after
  after=$(cat after)
  [ "$before" = "$after" ] || refuse "the files have changed during the check"
}
other=$(mktemp -d)
other=$(realpath "$other")
to_delete_too=$other
mkdir "$other/written"
cp -R proof "$other/proof"
status=0
TOOLS=$tools JOBS=$jobs ROOT=$root "$BASH" -p "$here/written.sh" "$other/proof" "$other/written" > "$work/written.log" 2>&1 || status=$?
unchanged
[ ! -s written.log ] || show written.log
[ "$status" = 0 ] || {
  # The reason is cut short, so that it doesn't wrap. The whole message is shown above.
  sed -n 's/[^ -~]/?/g; s/   */ /g; s/^error: //p' "$work/written.log" > "$work/reasons"
  last_reason() { while read -r line; do reason=$line; done; }
  reason="the proof is damaged or incomplete"
  last_reason < "$work/reasons"
  refuse "${reason:0:60}"
}

# ---- 3. Take only these modules from there, and write the rest here, the limits among them

cd "$work/check"
echo "the small compiler's proof, and the program" >&2
taken=(Crates Indices Statics Layout)
for file in "$other"/written/src/{Mir,Entries}*.antt; do
  name=${file##*/} name=${name%.antt}
  [[ $name =~ ^(Mir|Entries)[0-9]+$ ]] || unable "written.sh wrote a module with another name than Mir or Entries and a number"
  taken+=("$name")
done
for name in "${taken[@]}"; do cp "$other/written/src/$name.antt" src; done
printf 'pub mod %s\n' "${taken[@]}" > src/Lib.antt
cp "$work/fixed/Terms.antt" "$work/fixed/Result.antt" "$work/fixed/Compiled.antt" src
printf 'pub mod %s\n' Terms Whole Result Target Compiled All >> src/Lib.antt
printf 'use Build.%s\n' Result Target Compiled > src/All.antt

# The names in the proof's own statement go into the statement below, so they may have only these characters.
{ read -r theorem && read -r guarantee && read -r level && read -r main; } < "$other/written/names" ||
  refuse "the proof doesn't have one theorem of a whole program"
characters="^[-A-Za-z0-9_.']+\$"
[[ $theorem =~ $characters && $guarantee =~ $characters && $level =~ ^[0-9]+$ && $main =~ ^0x[0-9a-f]+$ ]] ||
  refuse "the proof doesn't have one theorem of a whole program"

# The promise holds only for this type depth, which is the compiler's usual one. A proof for another doesn't fit below.
cat > src/Whole.antt << END
from Build.Indices use value as indices
from Prim.Native.Nat use ℕ
from RattleLanguage.Limits use CompilationConfig
from RattleMini.Index use source_of
from RattleMini.Source use Source

abbrev pub limits : CompilationConfig
limits = record { max_type_depth = 128 }

abbrev pub main : ℕ
main = $main

abbrev pub value : Source
value = source_of limits indices main
END
cat > src/Target.antt << 'END'
from Build.Whole use value as Whole
from RattleLanguage.Target use x86_64
from std.Path use refl, ◌≡◌
pub value : Whole.declarations.target ≡ x86_64
value = refl
END

# Every library that these two projects mount, and them too.
resolve() {
  while read -r name path; do
    path=$(realpath "$folder/$path")
    printf '"%s": "%s",\n' "$name" "$path"
  done
}
: > mounts
for folder in "$root/bootstrap/proof" "$root/logic/generated"; do
  sed -n 's/^ *"name": "\(.*\)",$/\1 ./p' "$folder/antt-project.json" > mounted
  sed -n 's|^ *"\([^"]*\)": "\(\.\./[^"]*\)",\{0,1\}$|\1 \2|p' "$folder/antt-project.json" >> mounted
  resolve < mounted >> mounts
done
sort -u -o mounts mounts
project Build src mounts > antt-project.json
check build.cache src/All.antt "the program that was proved"
mkdir checked
for name in "${taken[@]}" Whole Target Compiled; do cp "src/$name.antt" "build.cache/Build.$name.oantt" checked; done

# ---- 4. The proof files have to show this promise of that program

echo "the program's proof" >&2
target='("RattleSpecs.ThisTarget.targeting" "RattleLanguage.Target.x86_64")'
proved="(\"$guarantee\" {$level} $target)"
same=$(cat "$work/fixed/same")
same=${same//PROVED/"$proved"}
same=${same//TARGET/"$target"}
mkdir claim.only.cache
cp "$work/promise/claim.cache/Claim.Wanted.oantt" claim.only.cache
cp "$work/promise/claim.core.antt" .
cat > final.core.antt << END
"Final.theorem" : "Build.Result.Wanted" "Claim.Wanted.claim"
"Final.theorem" = "Build.Result.result" $proved "Claim.Wanted.claim" ($same) ("$theorem" {0})
"Final.is_proved" : "Prim.Unit" {0}
"Final.is_proved" = let it : "Build.Result.Wanted" "Claim.Wanted.claim" = "Final.theorem" in record {}
END
status=0
core --show Listing.claim --show Final.is_proved build.cache "$work/proof" claim.only.cache claim.core.antt final.core.antt \
  > final.listing 2> final.log || status=$?
[ "$status" = 0 ] || {
  show final.log
  [ "$status" = 1 ] || unable "antt-core could not finish the check of the proof"
  if grep -q '^antt-core: "final.core.antt": "Final.theorem": ' final.log; then refuse "the proof doesn't show this claim"; fi
  if grep -q '^antt-core: these have no proof, ' final.log; then refuse "the proof uses an axiom"; fi
  refuse "the proof is damaged or incomplete"
}

# ---- 5. The proof has its own copies of the specs. What the promise says has to be the same with ours, without an axiom

# items LISTING: the definitions behind the promise, one on each line.
items() {
  sed -n '1,/^native extensions enabled/d; p; /^"Listing.claim" :/q' "$1" > shown
  awk -v RS= '{ gsub(/\n/, " ¶ "); print }' shown > "$2"
  sort -o "$2" "$2"
  # Two empty lists would be the same.
  grep -q '^"Listing.claim" :' "$2" || refuse "the claim has no listing"
  # Status 1 says that the text isn't there, and 2 that grep failed.
  local status=0
  grep -qF 'its body is not printed' "$1" || status=$?
  [ "$status" = 1 ] || refuse "the claim is too large to compare"
}
items "$work/promise/claim.listing" ours
items final.listing theirs
diff ours theirs > differences || { show differences; refuse "the caches' specs differ from the source's"; }
grep '^-- it rests on .*; axioms: none$' final.listing > without || refuse "the proof uses an axiom"
wc -l < without > lines
read -r count < lines
[ "$count" = 2 ] || refuse "the proof uses an axiom"

# ---- 6. The pieces of the executable, for the same program. The small compiler's theorem is about them if each has a value

echo "the executable" >&2
# value NAME TYPE TERM: writes the term's value to the file NAME. After a ||, only && stops at a failure in here.
value() {
  cat "$work/fixed/imports" > "src/Step$1.antt" &&
    printf 'from Build.%s use value as %s\n' Whole Whole Statics Statics Layout Layout >> "src/Step$1.antt" &&
    printf 'abbrev pub value : %s\nvalue = %s\n' "$2" "$3" >> "src/Step$1.antt" &&
    ANTT_CACHE_DIR=$PWD/build.cache "$tools/antt" nf --whole "${limits[@]}" "src/Step$1.antt" value > "$1.out" 2> "$1.log" &&
    mv "$1.out" "$1"
}
echo 'pub mod StepCount' >> src/Lib.antt
value Count ℕ 'piece_count Layout' || refuse "the executable has no number of pieces"
{ read -r count && ! read -r more && [ -z "$more" ]; } < Count && [[ $count =~ ^[1-9][0-9]{0,5}$ ]] || refuse "the executable has no number of pieces"
for ((index = 0; index < count; index++)); do echo "pub mod StepPiece$index" >> src/Lib.antt; done
for ((index = 0; index < count; index += jobs)); do
  running=()
  for ((one = index; one < count && one < index + jobs; one++)); do
    value "Piece$one" 'Option (List ℕ)' "piece Whole Statics Layout $one" &
    running+=($!)
  done
  for one in "${running[@]}"; do wait "$one" || refuse "a piece of the executable has no value"; done
done
# Nothing that the theorem was checked with has changed since.
for name in "${taken[@]}" Whole Target Compiled; do
  cmp "checked/$name.antt" "src/$name.antt" >&2 && cmp "checked/Build.$name.oantt" "build.cache/Build.$name.oantt" >&2 ||
    refuse "the program has changed during the check"
done

# ---- 7. Join all pieces, in order. Each number is eight bytes, the lowest first

bytes() {
  while read -r number; do
    # printf only warns of a number that needs more than 64 bits.
    printf -v digits %016X "$number" && printf -v again %u "0x$digits" && [ "$again" = "$number" ] ||
      refuse "a piece of the executable has a number that is too large"
    printf "\\x${digits:14:2}\\x${digits:12:2}\\x${digits:10:2}\\x${digits:8:2}"
    printf "\\x${digits:6:2}\\x${digits:4:2}\\x${digits:2:2}\\x${digits:0:2}"
  done
}
: > "$work/program"
for ((index = 0; index < count; index++)); do
  { read -r text && ! read -r more && [ -z "$more" ]; } < "Piece$index" &&
    grep -qxE 'some (\[\]|\(([0-9]+ ∷ )+\[\]\))' "Piece$index" || refuse "a piece of the executable has no value"
  # An empty piece has no numbers.
  grep -oE '[0-9]+' "Piece$index" > numbers || [ $? = 1 ]
  bytes < numbers >> "$work/program"
done

unchanged
cmp program download >&2 ||
  refuse "the proof shows the promise, but of another program. The download differs from the one that was proved"
note=''
[ "$kernel" = both ] || note=" One kernel checked the proof, and not two."
echo "What you still trust is in $here/DOWNLOADS.md."
echo "VERIFIED: this download is the program that was proved, and it keeps the promise $here/claims/$promise.antt.$note"
