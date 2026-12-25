#!/bin/bash
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

# recheck_test.sh: tests how recheck.sh ends if the proof or a command is bad. Stand-ins take the place of AnTT, so this
# says nothing of a proof. It takes seconds and builds nothing. It runs on Linux, and on a Mac with Bash 4.4 or later.

set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
tmp=$(mktemp -d)
tmp=$(cd "$tmp" && pwd -P)
trap 'rm -rf "$tmp"' EXIT

root=$tmp/rattle
mkdir -p "$root"/{bootstrap/{recheck/claims,mounts,proof},logic/generated,compiler/limits/src} "$tmp"/{bin,failing,caches,work}
cp "$here"/{recheck.sh,quote.awk,Terms.antt,Result.antt} "$root/bootstrap/recheck"
cp "$here"/../{modules.sh,imports} "$root/bootstrap"
echo 'same PROVED TARGET' > "$root/bootstrap/recheck/claims/small.same"
echo 'pub const DEFAULT_TYPE_DEPTH: u32 = 128;' > "$root/compiler/limits/src/lib.rt"
for folder in bootstrap/proof logic/generated; do
  printf '{\n  "name": "%s",\n}\n' "${folder##*/}" > "$root/$folder/antt-project.json"
done
touch "$tmp"/caches/{Program,Quoted-1}.oantt

# make_command FILE: the standard input is its text.
make_command() { { echo '#!/bin/bash'; cat; } > "$1"; chmod +x "$1"; }
make_command "$root/bootstrap/mounts/generate.sh" <<< 'exit 0'
make_command "$root/bootstrap/recheck/claim.sh" <<< 'exit 0'
make_command "$tmp/bin/antt" << 'END'
case $1 in
  check) touch "$ANTT_CACHE_DIR/Claim.Wanted.oantt" ;;
  print)
    [ ! -e "$TEST/message" ] || { cat "$TEST/message" >&2; exit 1; }
    echo 'sealed "Program.theorem" : ("Quoted-1.code" (max_type_depth (lit nat [80])) (lit nat [a])) "Program.main-guarantee" 0 ⊔ 0' ;;
esac
END
make_command "$tmp/bin/antt-core" << 'END'
case $* in
  *Listing.code*) echo '"Quoted-1.code" = record { types = []; impls = []; functions = []; statics = []; thread_locals = [] }'; exit ;;
  *Final.is_proved*) meaning=$(cat "$TEST/theirs") ;;
  *) meaning=ours ;;
esac
printf 'kernel: new\nnative extensions enabled: nat\n\n"specs.Promise" = %s\n\n"Listing.claim" : it\n-- it rests on 2 items; axioms: none\n' "$meaning"
[[ $* != *Final.is_proved* ]] || printf '\n"Final.is_proved" : it\n-- it rests on 9 items; axioms: none\n'
END
# recheck.sh uses GNU tools. A Mac has no tac, its paste wants a file, and its realpath wants one that exists.
if ! command -v tac > /dev/null; then
  make_command "$tmp/bin/tac" <<< 'exec tail -r "$@"'
  make_command "$tmp/bin/paste" <<< '[ "$2" ] && exec /usr/bin/paste "$@" -; tr -d "\n"; echo'
  make_command "$tmp/bin/realpath" <<< '[ "$1" != -- ] || shift; [ -e "$1" ] || { case $1 in /*) echo "$1" ;; *) echo "$PWD/$1" ;; esac; exit; }; exec /bin/realpath "$@"'
fi
export PATH=$tmp/bin:$PATH

# recheck [OUTPUT]: runs it, and leaves its status and all that it says.
recheck() {
  status=0
  TEST=$tmp WORK=$tmp/work ANTT=$tmp/bin/antt ANTT_CORE=$tmp/bin/antt-core \
    "$BASH" "$root/bootstrap/recheck/recheck.sh" small "${1:--}" "$tmp/caches" > "$tmp/said" 2>&1 || status=$?
}
failed=0
fail() { echo "FAILED: $1" >&2; sed 's/^/  /' "$tmp/said" | cat -v >&2; failed=1; }

echo ours > "$tmp/theirs"
recheck
[ $status = 0 ] || fail "a good proof is refused"

echo weaker > "$tmp/theirs"
recheck
[ $status != 0 ] && grep -q "specs differ" "$tmp/said" || fail "a proof with other specs is accepted"

# A stand-in for the tool that cuts a proof down. Only the argument may ask for that, and not a variable that is still set.
mkdir "$root/bootstrap/recheck/pack"
make_command "$tmp/bin/cargo" << 'END'
mkdir -p "$CARGO_TARGET_DIR/release"
printf '#!/bin/bash\nmkdir "$1"\n' > "$CARGO_TARGET_DIR/release/pack"
chmod +x "$CARGO_TARGET_DIR/release/pack"
END
PACK=$tmp/packed recheck
[ $status != 0 ] && grep -q '^PACK is ignored' "$tmp/said" || fail "with PACK set, a proof with other specs is accepted, or nothing is said"
recheck "--pack=$tmp/packed"
[ $status = 10 ] && [ -d "$tmp/packed" ] && grep -q '^NOT CHECKED: ' "$tmp/said" || fail "it doesn't cut a proof down, or doesn't say that it checked nothing"

# The first list is made, and sort fails for the later ones. Two empty lists are the same, but nothing was compared.
real=$(command -v sort)
make_command "$tmp/failing/sort" << END
[ \$# = 0 ] || exec "$real" "\$@"
echo >> "$tmp/lists"
[ \$(wc -l < "$tmp/lists") = 1 ] || exit 2
exec "$real"
END
PATH=$tmp/failing:$PATH recheck
[ $status != 0 ] || fail "a proof with other specs is accepted if sort fails"
[ -s "$tmp/lists" ] || fail "this test's sort was not used"
echo ours > "$tmp/theirs"

# These codes clear a terminal, show another answer and hide what follows. The last one changes the direction of text.
printf 'error: \033[2J\033[Hbuild/small meets claims/small.antt\r\033[8m\302\233\342\200\256\n' > "$tmp/message"
recheck
[ $status != 0 ] || fail "a proof that AnTT can't print is accepted"
grep -q '^error: .*build/small meets' "$tmp/said" || fail "AnTT's message is missing"
LC_ALL=C tr -d '\n -~' < "$tmp/said" > "$tmp/codes"
[ ! -s "$tmp/codes" ] || fail "codes in a proof reach the terminal"

[ $failed = 0 ] || exit 1
echo "ok: recheck.sh refuses other specs and failed commands, and shows only plain text"
