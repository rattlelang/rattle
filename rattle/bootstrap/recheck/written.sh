#!/bin/bash
# Copyright 2026 Anthropic PBC
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# written.sh PROOF FOLDER: writes, for verify.sh, the program that was proved as modules, and hints for the small compiler.
#
# NOTHING HERE DECIDES. The theorem that verify.sh checks names these modules, compares them with what was proved and
# holds for all hints. So a mistake here can only make verify.sh refuse. It takes from FOLDER only src/{Mir*,Crates,
# Indices,Statics,Entries*,Layout}.antt and the file `names`.
#
# TOOLS has antt and antt-core, ROOT is the folder of Rattle and JOBS a number of threads. This has parts of recheck.sh,
# ../modules.sh and ../assemble.sh, which only run on Linux.

set -euo pipefail
export LC_ALL=C
here=$(dirname "$0")
here=$(realpath "$here")
proof=$1
cd "$2"
limits=(--step-limit 400000000000 --memory-limit 256GiB)
export ANTT_CACHE_DIR=$PWD/cache
mkdir src quoted cache

# ---- The names in the statement of the proof

name="[-A-Za-z0-9_.']*"
for file in "$proof"/Program*.oantt; do "$TOOLS/antt" print "$file"; done > program.txt
grep -E "^sealed \"Program$name\.theorem\"" program.txt > statement || [ $? = 1 ]
[ "$(wc -l < statement)" -eq 1 ] || { echo "error: the proof doesn't have one theorem of a whole program" >&2; exit 1; }
# number TEXT: the number after it, whose digits are in groups, the lowest first.
number() {
  grep -oE "$1"' \(lit nat \[[0-9a-f ]*' statement | sed 's/.*\[//' | awk '{ for (i = NF; i; i--) printf "%s", $i; print "" }'
}
main=$(number '\)\)')
{
  cut -d'"' -f2 statement
  grep -oE "\"$name\.main-guarantee\"" statement | tr -d '"'
  sed -En 's/.*main-guarantee" ([0-9]+) ⊔.*/\1/p; t
    s/.*/0/p' statement
  echo "0x0$main"
} > names
depth=$(number max_type_depth)
[ "$((16#0$depth))" -eq 128 ] || { echo "error: the proof isn't for the usual type depth, 128" >&2; exit 1; }

# ---- The program

# The crates' code comes from the proof, as antt-core lists it.
grep -oE "Quoted$name" statement > crates.names
crates=$(paste -sd' ' - < crates.names)
cp "$proof"/Quoted*.oantt quoted
{
  for folder in "$ROOT/bootstrap/proof" "$ROOT/logic/generated"; do
    sed -n 's/^ *"name": "\(.*\)",$/\1 ./p; s|^ *"\([^"]*\)": "\(\.\./[^"]*\)",\{0,1\}$|\1 \2|p' "$folder/antt-project.json" |
      while read -r library path; do printf '"%s": "%s",\n' "$library" "$(realpath "$folder/$path")"; done
  done
} | sort -u > mounts
{
  echo '{"name": "Build", "src": "src", "mounts": {'
  sed '$s/,$//' mounts
  echo '}, "native-extensions": ["nat", "char", "string"]}'
} > antt-project.json
cp "$here/Terms.antt" src
printf 'use Build.Terms\nuse RattleGenerated.Terms as Quoting\nuse RattleGuarantees.Crates\n' > src/Loaded.antt
printf 'pub mod %s\n' Terms Loaded Crates Indices Whole Statics > src/Lib.antt
# checked FILE
checked() { "$TOOLS/antt" check -j "$JOBS" "${limits[@]}" "$1" > check.log 2>&1 || { cat check.log >&2; exit 1; }; }
checked src/Loaded.antt
code='"RattleGuarantees.Crates.CrateCode"'
term="\"Build.Terms.nil\" $code"
sed '1!G; h; $!d' crates.names > crates.reversed
while read -r crate; do term="\"Build.Terms.cons\" $code \"$crate\" ($term)"; done < crates.reversed
{
  echo "\"Listing.code\" : \"std.Path.◌≡◌\" {0} (\"std.List.Defs.List\" {0} $code) ($term) ($term)"
  echo "\"Listing.code\" = \"std.Path.refl\" {0} (\"std.List.Defs.List\" {0} $code) ($term)"
} > quoted.core.antt
mkdir terms.cache
cp cache/*.oantt terms.cache
"$TOOLS/antt-core" --kernel new -j "$JOBS" "${limits[@]}" --arena-nodes 4000000000 --allow-native-ext nat,char,string \
  --allow-axioms Prim.Axiom.lem,Prim.Axiom.ac --show Listing.code terms.cache quoted quoted.core.antt > quoted.listing
awk -v crates="$crates" -f "$here/quote.awk" quoted.listing

cat > src/Whole.antt << END
from Build.Indices use value as indices
from Prim.Native.Nat use ℕ
from RattleLanguage.Limits use CompilationConfig
from RattleMini.Index use source_of
from RattleMini.Source use Source

abbrev pub limits : CompilationConfig
limits = record { max_type_depth = 128 }

abbrev pub main : ℕ
main = 0x0$main

abbrev pub value : Source
value = source_of limits indices main
END

# ---- The hints. Each round surveys the items that the last one found

# define NAME TYPE [MODULE...]: makes the term on the standard input the value of a module.
define() {
  local name=$1 type=$2 module
  shift 2
  {
    cat "$here/../imports"
    for module; do echo "from Build.$module use value as $module"; done
    printf 'abbrev pub value : %s\nvalue = ' "$type"
    tr -d '\n'
    echo
  } > "src/$name.antt"
  grep -qx "pub mod $name" src/Lib.antt || echo "pub mod $name" >> src/Lib.antt
}
list() { while read -r term; do printf '%s ∷ ' "$term"; done; echo '[]'; }
list < statics | define Statics 'List ℕ'

# survey NAME [MODULE]: the value of the term on the standard input, a list of texts, as lines.
survey() {
  define "Step$1" 'List String' "${@:2}"
  "$TOOLS/antt" nf --whole "${limits[@]}" "src/Step$1.antt" value > "$1.value" 2> "$1.log" || { cat "$1.log" >&2; exit 1; }
  tr ';' '\n' < "$1.value" | grep -oE '(needs|code|stub|missing|constant|data|zeros|local) [^"]*[^" ]' > "$1.lines" || [ $? = 1 ]
}
echo survey_runtime | survey SurveyRuntime
echo 'first_need Whole' | survey SurveyMain Whole
sed 's/^/needs static_item /' statics > SurveyStatics.lines
: > seen
for ((round = 1000; ; round++)); do
  sed -n 's/^needs //p' Survey*.lines | sort -u | comm -23 - seen > new
  [ -s new ] || break
  sort -o seen seen new
  split -l 300 new "_${round}_"
  for batch in "_${round}_"*; do
    { printf 'survey Whole [ '; paste -sd, - < "$batch"; echo ' ]'; } | survey "Survey$batch" Whole
  done
done

# Each line has an item's kind, hash, size, alignment and count of pointers, and then the item.
cat Survey*.lines | { grep -v '^needs' || [ $? = 1 ]; } | sort -u | sort -s -k2,2n > items
if grep '^missing' items > missing; then sed 's/^/error: the program needs /' missing >&2; exit 1; fi
# Writes a module of entries for each batch, and the term for the hints.
awk -v batch=300 -v bytes=300000 '
  function pages(size) { return (int(size / 4096) + 1) * 4096 }
  function entries(low, high,   middle) {
    if (low > high) return "no_entries"
    middle = int((low + high) / 2)
    return "(entry " entries(low, middle - 1) " " key[middle] " (at (" item[middle] ") " offset[middle] ") " entries(middle + 1, high) ")"
  }
  function batches(low, high,   middle) {
    if (low == high) return term[low]
    middle = int((low + high + 1) / 2)
    return "(split " batches(low, middle - 1) " " first_key[middle] " " start[middle] " " batches(middle, high) ")"
  }
  function lay(section, cursor,   low, n, i, w, count) {
    low = made + 1
    for (i = 1; i <= lines[section] || made < low; ) {
      start[++made] = cursor; count = 0
      for (n = 0; n < batch && cursor - start[made] < bytes && i <= lines[section]; i++) {
        split(line[section, i], w, " ")
        key[++n] = w[2]; offset[n] = int((cursor + w[4] - 1) / w[4]) * w[4]
        item[n] = substr(line[section, i], length(w[1] w[2] w[3] w[4] w[5]) + 6)
        cursor += slot(w[3], w[4]); count += 24 * w[5]
      }
      first_key[made] = key[1]
      print entries(1, n) > ("Entries" made); close("Entries" made)
      term[made] = "(batch (record { start = " start[made] "; end = " cursor "; pointers = " count "; entries = λ _. Entries" made " }))"
    }
    return batches(low, made)
  }
  function slot(size, align,   room) { room = int((size + align + 14) / 16) * 16; return room < 16 ? 16 : room }
  { section = $1 == "stub" ? "code" : $1; line[section, ++lines[section]] = $0; size[section] += slot($3, $4); pointers += 24 * $5 }
  END {
    rodata = 4096 + pages(pointers); text = rodata + pages(size["constant"]); data = text + pages(size["code"])
    bss = data + pages(size["data"]); locals = bss + pages(size["zeros"]) + 4096
    printf "record { sizes = record { pointers = %d; rodata = %d; text = %d; variables = %d; bss = %d; locals = %d };",
      pointers, size["constant"], size["code"], size["data"], size["zeros"], size["local"]
    printf " rodata = %s; text = %s;", lay("constant", rodata), lay("code", text)
    printf " variables = %s; bss = %s; locals = %s }\n", lay("data", data), lay("zeros", bss), lay("local", locals)
  }' items > Layout
for entries in Entries*; do define "$entries" Entries < "$entries"; done
define Layout Hints Entries* < Layout
