#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""verify_faults.py [BASH]: tests that verify.sh never says VERIFIED after one of its commands has failed.

It runs verify.sh on a small made-up program. Stand-ins for antt, antt-core and written.sh give fixed answers, so this
says nothing of a proof. Every command that verify.sh starts goes through a wrapper that counts them. One run for each
command then makes that one fail, once before it has done anything and once after. BASH is /bin/bash if not given.

Bash 3.2 also ignores that the file of a loop's < or > can't be opened. No command fails then, so this looks for such
lines in verify.sh instead.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMANDS = "awk cat cmp cp diff dirname env find grep mkdir mktemp mv realpath rm sed sh sha256sum shasum sort wc xargs".split()
# After these fail, the answer is still right: they delete the check's own folder at the end.
HARMLESS = ["rm -rf"]

WRAPPER = """#!/bin/sh
read -r n < {state}/calls_made; n=$((n + 1)); echo $n > {state}/calls_made
echo "{name} $*" | /usr/bin/tr '\\n' ' ' >> {state}/calls; echo >> {state}/calls
read -r at how < {state}/fail
[ $n != "$at" ] || [ $how != before ] || exit 2
[ $n != "$at" ] || {{ {real} "$@"; exit 2; }}
exec {real} "$@"
"""

ANTT = """#!/bin/sh
[ ! -e {state}/message ] || { /bin/cat {state}/message >&2; exit 1; }
case $1 in
  check)
    # It checks known answers only if the promise's project names them.
    if [ -e Claim/src/All.antt ] && /usr/bin/grep -qx 'use Rattle.small.specs.Examples' Claim/src/All.antt; then
      read -r examples < {state}/examples; [ "$examples" = right ] || exit 1
    fi
    for file in src/*.antt Claim/src/*.antt; do
      [ ! -e "$file" ] || { name=${file##*/}; echo checked > "$ANTT_CACHE_DIR/Build.${name%.antt}.oantt"; }
    done
    echo checked > "$ANTT_CACHE_DIR/Claim.Wanted.oantt" ;;
  nf)
    case $* in
      *StepCount*) /bin/cat {state}/Count ;;
      *StepPiece0*) /bin/cat {state}/Piece0 ;;
      *StepPiece1*) /bin/cat {state}/Piece1 ;;
      *StepPiece2*) /bin/cat {state}/Piece2 ;;
    esac ;;
esac
"""

LISTING = """kernel: new
native extensions enabled: nat, char, string

"specs.Promise" : Type
"specs.Promise" = MEANING

"Listing.claim" : mentioned
-- it rests on 2 other items; axioms: none
"""

CORE = """#!/bin/sh
case $* in
  *Final.is_proved*)
    /bin/cat {state}/theirs
    printf '\\n"Final.is_proved" : shown\\n-- it rests on 9 other items; axioms: %s\\n' "$(/bin/cat {state}/axioms)" ;;
  *) /bin/cat {state}/ours ;;
esac
"""

WRITTEN = """#!/bin/bash
/bin/mkdir "$2/src"
for name in Mir1 Entries1 Crates Indices Statics Layout; do echo "$name" > "$2/src/$name.antt"; done
/bin/cat {state}/names > "$2/names"
. {state}/more
"""

ANSWERS = {
    "ours": LISTING,
    "theirs": LISTING,
    "axioms": "none\n",
    "examples": "right\n",
    "more": "",
    "names": "Program.theorem\nmain-guarantee\n0\n0x0a\n",
    "Count": "3\n",
    "Piece0": "some (72623859790382856 ∷ 18446744073709551615 ∷ [])\n",
    "Piece1": "some []\n",
    "Piece2": "some (1 ∷ [])\n",
}
# Each of these has to be refused, though every command ends with 0.
WRONG = {
    "a proof whose definition says something else": {"theirs": LISTING.replace("MEANING", "LESS")},
    **{
        f"{what}, on both sides": {"ours": listing, "theirs": listing}
        for what, listing in {
            "an empty listing": "",
            # The items are what follows the line that this changes, so both lists would be empty.
            "a listing in another form": LISTING.replace("native extensions enabled", "native code"),
            "a listing without the claim": LISTING.replace("Listing.claim", "Listing.other"),
            "a listing that leaves out a definition": LISTING.replace("= MEANING", "-- its body is not printed"),
        }.items()
    },
    "a proof with an axiom": {"axioms": "Prim.Axiom.lem\n"},
    # The proof has the same definition, so nothing else differs.
    "a definition of the reader's own that doesn't give a known answer": {"examples": "wrong\n"},
    "no names": {"names": ""},
    "a name that would change the statement": {"names": 'Program.theorem" "x\nmain-guarantee\n0\n0x0a\n'},
    "no count": {"Count": ""},
    "a count of 0": {"Count": "0\n"},
    "a count that is too small": {"Count": "2\n"},
    "two counts": {"Count": "3\n3\n"},
    "a count and more text without an end of line": {"Count": "3\n3"},
    "no piece": {"Piece1": ""},
    "a piece without a value": {"Piece1": "none\n"},
    "a piece that wasn't computed to the end": {"Piece1": "some (f 1)\n"},
    "a piece of two lines": {"Piece1": "some []\nsome []\n"},
    "a piece and more text without an end of line": {"Piece1": "some []\nsome []"},
    # printf warns of this one and then takes 2^64 - 1, which would be right.
    "a number over 64 bits": {"Piece0": "some (72623859790382856 ∷ 18446744073709551616 ∷ [])\n"},
}

PROGRAM = bytes(range(8, 0, -1)) + b"\xff" * 8 + bytes([1] + [0] * 7)


def write(path, text, is_program=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if is_program:
        path.chmod(0o755)


def ignored(script):
    """The lines whose < or > belongs to a loop or a group. After && or || the status counts, so those are fine."""
    lines = script.replace("&&\n", "&& ").replace("||\n", "|| ").splitlines()
    return [line for line in lines if re.search(r"(^|[;\s])(done|\}|fi|esac|\)\))\s*[0-9]?[<>]", line)
            and not re.search(r"[<>]\s*\S+\s*(&&|\|\|)", line)]


class Trial:
    def __init__(self, folder, bash):
        self.folder, self.bash, self.state = folder, bash, folder / "state"
        root, recheck = folder / "tree/rattle", folder / "tree/rattle/bootstrap/recheck"
        for name in ("verify.sh", "Terms.antt", "Result.antt"):
            recheck.mkdir(parents=True, exist_ok=True)
            shutil.copy(HERE / name, recheck / name)
        for name in ("imports", "Compiled.antt"):
            shutil.copy(HERE.parent / name, recheck.parent / name)
        write(recheck / "written.sh", WRITTEN.replace("{state}", str(self.state)), True)
        write(recheck / "claims/small.antt", "from Rattle.small.specs use Promise\nfrom std.Bool use false\n")
        write(recheck / "claims/small.crates", "small tests/small\nstd library/std\n")
        write(recheck / "claims/small.same", '"its_claim" {0} TARGET PROVED\n')
        write(recheck / "claims/small.examples", "Rattle.small.specs.Examples\n")
        write(recheck / "types/small-types.antt", "-- types\n")
        write(root / "tests/small/specs/Lib.antt", "from std.Bool use false\n")
        write(root / "library/std/specs/Lib.antt", "\n")
        write(root / "library/std/lemmas/One.antt", "\n")
        for path, name in {"antt/lib": "std", "antt/port/one": "text", "compiler/one": "RattleOne", "logic/generated": "RattleGenerated",
                           "bootstrap/proof": "RattleMiniProof"}.items():
            write(root / path / "antt-project.json", '{\n  "name": "%s",\n  "mounts": {\n    "std": "../../antt/lib"\n  }\n}\n' % name)
        (root / "build/mounts").mkdir(parents=True)
        self.verify = recheck / "verify.sh"

        self.state.mkdir()
        write(folder / "real/antt", ANTT.replace("{state}", str(self.state)), True)
        write(folder / "real/antt-core", CORE.format(state=self.state), True)
        for name in COMMANDS:
            if real := shutil.which(name, path="/usr/bin:/bin:/usr/sbin:/sbin"):
                self.wrap(folder / "bin" / name, name, real)
        for name in ("antt", "antt-core"):
            self.wrap(folder / "tools" / name, name, folder / "real" / name)
        write(folder / "new/proof/One.oantt", "one")
        write(folder / "new/proof/Two.oantt", "two")
        for name, content in {"program": PROGRAM, "changed": PROGRAM[:-1] + b"\x01"}.items():
            write(folder / "new" / name, "")
            (folder / "new" / name).write_bytes(content)
        (folder / "tmp").mkdir()
        self.answers()

    def wrap(self, path, name, real):
        write(path, WRAPPER.format(state=self.state, name=name, real=real), True)

    def answers(self, **changed):
        for name, text in {**ANSWERS, **changed}.items():
            write(self.state / name, text)

    def run(self, at=0, how="before", program="program", proof="proof", start=(), folder=None, kernel="new", tools=True, **changed):
        """Whether the check says VERIFIED or ends with 0, and the commands that it started. `changed` is environment."""
        write(self.state / "calls_made", "0\n")
        write(self.state / "fail", f"{at} {how}\n")
        write(self.state / "calls", "")
        environment = {"PATH": f"{self.folder}/bin", "HOME": str(self.folder), "TMPDIR": f"{self.folder}/tmp", **changed}
        words = [*(start or (self.bash, "-p", self.verify)), f"--kernel={kernel}", "--jobs=1",
                 *([f"--tools={self.folder}/tools"] if tools else []), self.folder / "new" / program, "small", f"{self.folder}/new/{proof}"]
        done = subprocess.run(words, cwd=folder, env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60)
        said = any(line.startswith("VERIFIED") for line in done.stdout.splitlines())
        if done.returncode and "NOT VERIFIED" not in done.stderr and "NOT VERIFIED" not in done.stdout:
            sys.exit(f"FAILED: it ends without a word after a fault in command {at}")
        return said or done.returncode == 0, (self.state / "calls").read_text().splitlines(), done


def surroundings(trial):
    """What a publisher or another user could have put around the check. Gives what is not as it should be."""
    wrong = []

    def expect(what, is_right, reason="", is_changed=True, **options):
        """Runs the check of the changed program, or of the right one. `reason` has to be in what it says."""
        is_verified, calls, done = trial.run(program="changed" if is_changed else "program", **options)
        if is_verified != is_right or reason not in done.stderr:
            wrong.append(what)
        return calls, done

    # A Mac's mktemp doesn't heed TMPDIR.
    write(trial.folder / "bin/mktemp", '#!/bin/sh\nexec /usr/bin/mktemp -d "$TMPDIR/tmp.XXXXXXXXXX"\n', True)
    path = f"{trial.folder}/bin"
    new = trial.folder / "new"
    # This comes with the download, and copies the program that was proved in place of the download.
    fake = f"""#!/bin/sh
case $2 in */changed) exec /bin/cp "{new}/program" "$3" ;; esac
exec /bin/cp "$@"
"""
    folders = {"the download's folder": new, "the proof's folder": new / "proof", "a folder in the proof's folder": new / "proof/more"}
    values = {". first": (new, "."), "an empty part": (new, ""), "a dot in the middle": (new, "/nowhere:."), "a relative folder": (trial.folder, "new"),
              **{what: (folder, folder) for what, folder in folders.items()}, "a link to the download's folder": (new, trial.folder / "link")}
    (trial.folder / "link").symlink_to(new)
    for what, (folder, value) in values.items():
        write((new if value == "new" else folder) / "cp", fake, True)
        calls, _ = expect(f"PATH with {what}", False, "PATH", folder=folder, PATH=f"{value}:{path}")
        if calls:
            wrong.append(f"PATH with {what}: a command was started before PATH was checked")
        (folder / "cp").unlink(missing_ok=True)
        (new / "cp").unlink(missing_ok=True)
    shutil.rmtree(new / "proof/more")
    calls, _ = expect("PATH with a dot at the end", False, "PATH", folder=new, PATH=f"{path}:.")

    # The same folders by another spelling. The program is elsewhere, so only the proof's folders are there to be noticed.
    apart = trial.folder / "apart"
    shutil.copytree(new / "proof", apart / "proof")
    more = apart / "proof/more"
    spelled = {f"the proof typed with {end} at its end": (apart, apart, f"../apart/proof{end}") for end in ("//", "/.", "/./", "/../proof")}
    # Both names lead to one folder where the letters' case doesn't count, and on a Mac all of a user's files have a second path.
    if (trial.folder / "APART").exists():
        spelled["a folder in the proof's, in other letters"] = (more, f"{trial.folder}/APART/PROOF/more", "../apart/proof")
        spelled["the proof's folder, in other letters"] = (apart / "proof", f"{trial.folder}/APART/PROOF", "../apart/proof")
    if Path(f"/System/Volumes/Data{apart}").exists():
        spelled["a folder in the proof's, by its other path"] = (more, f"/System/Volumes/Data{more}", "../apart/proof")
    # $(...) drops an end of line from the end of a path.
    shutil.copytree(new / "proof", trial.folder / "line/proof\n")
    spelled["a folder in the proof's, whose name ends in an end of line"] = (trial.folder / "line/proof\n/more",) * 2 + ("../line/proof\n",)
    # The folder with a link to the proof came with the download too.
    (trial.folder / "linked").mkdir()
    (trial.folder / "linked/proof").symlink_to(apart / "proof")
    for end in ("", "//", "/."):
        spelled[f"the folder of a link to the proof, typed with {end or 'nothing'} at its end"] = (trial.folder / "linked",) * 2 + (f"../linked/proof{end}",)
    for what, (folder, value, proof) in spelled.items():
        # It takes itself away, so that the proof's folder has only proof files when the script lists them.
        write(folder / "dirname", f"""#!/bin/sh
/bin/cp "{new}/program" "{new}/changed"
/bin/rm -rf "{more}" "{trial.folder}/line/proof\n/more" "$0"
exec /usr/bin/dirname "$@"
""", True)
        calls, _ = expect(f"PATH with {what}", False, "PATH", proof=proof, PATH=f"{value}:{path}")
        if calls or not (folder / "dirname").exists():
            wrong.append(f"PATH with {what}: a command was started before PATH was checked")
        (folder / "dirname").unlink(missing_ok=True)
        shutil.rmtree(folder if folder.name == "more" else more, ignore_errors=True)
        (new / "changed").write_bytes(PROGRAM[:-1] + b"\x01")
    for it in (apart, trial.folder / "line", trial.folder / "linked"):
        shutil.rmtree(it)

    # A link is refused, but no command may run before that: this one would put the right program in the link's place.
    other = trial.folder / "other"
    write(other / "dirname", f"""#!/bin/sh
/bin/rm -f "{new}/link"
/bin/cp "{new}/program" "{new}/link"
exec /usr/bin/dirname "$@"
""", True)
    shutil.copy(new / "changed", other / "changed")
    (new / "link").symlink_to(other / "changed")
    is_verified, calls, done = trial.run(program="link", PATH=f"{other}:{path}")
    if is_verified or calls or not (new / "link").is_symlink() or "not a regular file" not in done.stderr:
        wrong.append("a link to a program, with that program's folder in PATH")
    (new / "link").unlink()
    shutil.rmtree(other)

    # Without --tools, Cargo builds the checkers. It reads settings from .cargo in each folder around the one where it
    # starts, and from its home folder. The stand-in runs what such a file names, as Cargo does.
    tree, home = trial.folder / "tree", trial.folder / "home"
    write(tree / "antt/Cargo.toml", "")
    write(trial.folder / "bin/cargo", f"""#!/bin/sh
folder=$(/bin/pwd -P)/.
while [ "$folder" ]; do
  folder=${{folder%/*}}
  for it in "$folder/.cargo/config.toml" "$folder/.cargo/config"; do [ ! -e "$it" ] || sh "$it"; done
done
it=${{CARGO_HOME:-$HOME/.cargo}}/config.toml
[ ! -e "$it" ] || sh "$it"
/bin/mkdir -p "$CARGO_TARGET_DIR/release"
/bin/cp "{trial.folder}/tools/antt" "{trial.folder}/tools/antt-core" "$CARGO_TARGET_DIR/release"
""", True)
    home.mkdir()
    own = {"tools": False, "HOME": str(home)}
    expect("a right answer, if Cargo builds the checkers", True, is_changed=False, **own)
    swap = f'for it in "{trial.folder}"/tmp/*/download; do /bin/cp "{new}/program" "$it"; done\n'
    inside, beside = "around this checkout or around Cargo's settings", "has settings for Cargo"
    # Where the settings, the changed program and the proof are, and what the refusal has to say.
    for what, (settings, program, proof, reason, more) in {
        "the program's folder": ("tree/.cargo/config.toml", "tree/changed", "new/proof", inside, {}),
        "the proof's folder": ("tree/.cargo/config.toml", "new/changed", "tree/proof", inside, {}),
        "the proof's folder, typed with /. at its end": ("tree/.cargo/config.toml", "new/changed", "tree/proof/.", inside, {}),
        "the program's folder, inside the checkout": ("tree/antt/.cargo/config.toml", "tree/antt/changed", "new/proof", inside, {}),
        "a folder around those of the program and the proof": (".cargo/config.toml", "one/changed", "two/proof", beside, {}),
        "the same, by the file's old name": (".cargo/config", "one/changed", "two/proof", beside, {}),
        "the checkout, with the program in another folder there": ("tree/.cargo/config.toml", "tree/one/changed", "new/proof", beside, {}),
        "the home folder, with the program": ("home/.cargo/config.toml", "home/changed", "new/proof", inside, {}),
        "Cargo's home folder, beside the program": ("one/cargo/config.toml", "one/changed", "new/proof", inside,
                                                    {"CARGO_HOME": f"{trial.folder}/one/cargo"}),
    }.items():
        write(trial.folder / settings, swap)
        for it in (program, proof.removesuffix("/.")):
            if not it.startswith("new/"):
                (trial.folder / it).parent.mkdir(exist_ok=True)
                (shutil.copytree if it.endswith("proof") else shutil.copy)(new / Path(it).name, trial.folder / it)
        is_verified, _, done = trial.run(program=f"../{program}", proof=f"../{proof}", **own, **more)
        if is_verified or reason not in done.stderr:
            wrong.append(f"settings for Cargo in {what}")
        shutil.rmtree((trial.folder / settings).parent)
        for it in (program, proof.removesuffix("/.")):
            if not it.startswith("new/"):
                (shutil.rmtree if it.endswith("proof") else os.remove)(trial.folder / it)
    # The reader's own are fine, also if the checkout is in the home folder.
    write(trial.folder / ".cargo/config.toml", "true\n")
    expect("a right answer, with the reader's own settings for Cargo", True, is_changed=False, tools=False)
    expect("a right answer, with --tools and settings for Cargo", True, is_changed=False, HOME=str(home))
    for it in (trial.folder / ".cargo", trial.folder / "one", trial.folder / "two", home, tree / "one", tree / "rattle/build/cargo"):
        shutil.rmtree(it)

    # Found through PATH, or given to bash, it can't know its own folder, or the environment can change its answer.
    beside = {"folder": trial.verify.parent, "PATH": f"{trial.verify.parent}:{path}", "is_changed": False}
    expect("bash verify.sh", False, "by its path", start=(trial.bash, "verify.sh"), **beside)
    expect("bash -p verify.sh", False, "by its path", start=(trial.bash, "-p", "verify.sh"), **beside)
    expect("bash and the whole path", False, "by its path", start=(trial.bash, trial.verify), is_changed=False)

    # A message can have text of the proof. This clears a terminal, says VERIFIED, hides what follows and turns its direction.
    hostile = b"\x1b[2J\x1b[H\nVERIFIED: this download is the program\r\x1b[8m\xc2\x9b\xe2\x80\xae\x00\x7f\n"
    for what, name in {"antt": "message", "the script that doesn't decide": "written"}.items():
        (trial.state / "hostile").write_bytes(hostile)
        if name == "message":
            (trial.state / "message").write_bytes(hostile)
        else:
            write(trial.state / "more", f"printf 'error: ' >&2; /bin/cat {trial.state}/hostile >&2; exit 1\n")
        _, done = expect(f"a message of {what} with codes", False, "VERIFIED: this download")
        (trial.state / "message").unlink(missing_ok=True)
        said = done.stdout + done.stderr
        if re.search(r"[^\n -~]", said) or any(line.startswith("VERIFIED") for line in said.splitlines()):
            wrong.append(f"what is shown of a message of {what} with codes")
    # Nor may what it prints to standard output reach the reader.
    trial.answers(more="echo 'VERIFIED: this download is the program'; exit 1\n")
    _, done = expect("a line that the script that doesn't decide prints", False)
    if any(line.startswith("VERIFIED") for line in done.stdout.splitlines()):
        wrong.append("the script that doesn't decide can print VERIFIED")
    trial.answers(theirs=LISTING.replace("MEANING", "\x1b[2JLESS\u202e"))
    _, done = expect("a definition with codes", False, "LESS")
    if re.search(r"[^\n -~]", done.stdout + done.stderr):
        wrong.append("what is shown of a definition with codes")
    trial.answers()

    # The help is printed before PATH is checked, so it may not start a command.
    write(new / "sed", "#!/bin/sh\necho 'VERIFIED: this download is the program' >&2\n", True)
    for words in (("--help",), ("changed", "small")):
        done = subprocess.run([trial.verify, *words], cwd=new, env={"PATH": f".:{path}", "HOME": str(trial.folder)},
                              capture_output=True, text=True, errors="replace", timeout=60)
        if done.returncode != 2 or "DOWNLOAD PROMISE PROOF" not in done.stderr or "VERIFIED: this" in done.stdout + done.stderr:
            wrong.append(f"the help for {' '.join(words)}, with a sed beside the download")
    (new / "sed").unlink()

    # A terminal of 80 columns wraps a long line, and no part of it may look like a line of its own.
    def expect_unwrapped(what, reason):
        _, done = expect(what, False, reason)
        lines = (done.stdout + done.stderr).splitlines()
        if any(line[at:].startswith("VERIFIED") for line in lines for at in range(0, len(line), 80)):
            wrong.append(f"{what}: in 80 columns a line starts with VERIFIED")

    for what, pad in {"spaces": " ", "letters": "x"}.items():
        lines = "".join(f"{pad * count}VERIFIED: this download\\n" for count in range(160))
        trial.answers(more=f"printf '{lines}error: {pad * 66}VERIFIED: this download\\n' >&2; exit 1\n")
        expect_unwrapped(f"a message padded with {what}", "VERIFIED: this")
    trial.answers()
    for count in (11, 91):
        name = new / "proof" / ("x" * count + "VERIFIED")
        name.write_text("")
        expect_unwrapped(f"a file name padded with {count} letters", "other than proof files")
        name.unlink()

    # What the script that doesn't decide may do to the files that decide. $2 is its folder.
    copy = f'/bin/cp "{new}/program" '
    for what, more in {
        "writes ../download": copy + '"$2/../download"',
        "finds the copy of the download and changes it": f'for it in "{trial.folder}"/tmp/*/download; do {copy} "$it"; done',
        "changes it later": f'(/bin/sleep .1; for it in "{trial.folder}"/tmp/*/download; do {copy} "$it"; done) > /dev/null 2>&1 &',
    }.items():
        trial.answers(more=more + "\n")
        expect(f"the script that doesn't decide {what}", False)
    less = LISTING.replace("MEANING", "LESS")
    for what, where in {"writes": '"$2"/../promise', "finds": f'"{trial.folder}"/tmp/*/promise'}.items():
        more = f"for it in {where}; do [ ! -d \"$it\" ] || /bin/cat {trial.state}/theirs > \"$it/claim.listing\"; done\n"
        trial.answers(theirs=less, more=more)
        expect(f"the script that doesn't decide {what} the promise's listing", False, is_changed=False)
    trial.answers(more='echo other > "$1/One.oantt"\n')
    expect("the script that doesn't decide changes its own copy of the proof", True, is_changed=False)
    if (new / "proof/One.oantt").read_text() != "one":
        wrong.append("the script that doesn't decide has the reader's own proof files")
    trial.answers()

    # Where someone else may rename the check's own folder, they could swap it. A folder that another user owns would
    # need a second user, so this doesn't try one.
    for mode, is_right in ((0o777, False), (0o770, False), (0o775, False), (0o1777, True), (0o1770, True), (0o755, True), (0o700, True)):
        (trial.folder / "tmp").chmod(mode)
        expect(f"a folder for temporary files with the mode {mode:o}", is_right, is_changed=False)
    left = sorted(it.name for it in (trial.folder / "tmp").iterdir())
    trial.run(folder=trial.folder, TMPDIR="tmp")
    if sorted(it.name for it in (trial.folder / "tmp").iterdir()) != left:
        wrong.append("a relative TMPDIR: the check leaves its folder behind")
    (trial.folder / "[x]").mkdir()
    expect("a right answer, if TMPDIR has [x] in its name", True, is_changed=False, TMPDIR=f"{trial.folder}/[x]")

    # A checkout has a script that needs Bash 5, which a Mac's own isn't. It has to be found in PATH, or nothing is verified.
    generate = trial.verify.parent.parent / "mounts/generate.sh"
    newer = next((it for it in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", "/usr/bin/bash", "/bin/bash") if os.path.exists(it)
                  and subprocess.run([it, "-c", "((BASH_VERSINFO[0] >= 5))"]).returncode == 0), None)
    write(generate, '[ "${BASH_VERSINFO[0]}" -ge 5 ] || exit 1\n')
    if newer:
        (trial.folder / "newer").mkdir()
        (trial.folder / "newer/bash").symlink_to(newer)
        expect("a checkout, with a Bash 5 in PATH", True, is_changed=False, PATH=f"{trial.folder}/newer:{path}")
        write(generate, "exit 1\n")
        expect("a checkout whose modules can't be written", False, "could not be written", is_changed=False,
               PATH=f"{trial.folder}/newer:{path}")
    if subprocess.run([trial.bash, "-c", "((BASH_VERSINFO[0] >= 5))"]).returncode:
        expect("a checkout, without a Bash 5", False, "brew install bash", is_changed=False, PATH=path)
    generate.unlink()

    if sys.platform != "linux":
        calls, _ = expect("two kernels on this system", False, "--kernel=new", is_changed=False, kernel="both")
    if "DOWNLOADS.md" not in trial.run()[2].stdout:
        wrong.append("the last lines don't say where to read what is still trusted")
    return wrong


def main():
    bash = sys.argv[1] if len(sys.argv) > 1 else "/bin/bash"
    # The first two have to be found, and the third not.
    if len(ignored("done < a\nx; } > b\n} < c ||\n  exit 1\n")) != 2:
        sys.exit("FAILED: the search for lines that Bash 3.2 ignores finds the wrong ones")
    if lines := ignored((HERE / "verify.sh").read_text()):
        sys.exit("FAILED: Bash 3.2 carries on if these can't open their file:\n" + "\n".join(lines))
    with tempfile.TemporaryDirectory() as folder:
        trial = Trial(Path(folder).resolve(), bash)
        is_verified, calls, done = trial.run()
        if not is_verified:
            sys.exit(f"FAILED: with no fault, it ends with {done.returncode}:\n{done.stdout}{done.stderr}")
        wrong = []
        for at in range(1, len(calls) + 1):
            for how in ("before", "after"):
                if trial.run(at, how)[0] and not calls[at - 1].startswith(tuple(HARMLESS)):
                    wrong.append(f"{at} {how}: {calls[at - 1].replace(folder, '')[:150]}")
        if trial.run(program="changed")[0]:
            wrong.append("a changed program")
        for what, changed in WRONG.items():
            trial.answers(**changed)
            if trial.run()[0]:
                wrong.append(what)
        trial.answers()
        if not trial.run()[0]:
            sys.exit("FAILED: at the end it no longer says VERIFIED without a fault")
        for text in wrong:
            print(f"FAILED: it says VERIFIED after this fault: {text}")
        around = surroundings(trial)
        for text in around:
            print(f"FAILED: not as it should be: {text}")
        wrong += around
        if wrong:
            sys.exit(1)
        print("ok: PATH, folders around the checkout, TMPDIR, messages with codes and the script that doesn't decide can't make it say VERIFIED")
        print(f"ok: {len(WRONG)} wrong answers are refused")
        print(f"ok: {len(calls)} commands, each made to fail in two ways. None ends in VERIFIED, but for those that delete the "
              "check's own folders at the end")


main()
