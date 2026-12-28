<!-- Copyright 2026 Rattle contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# Check a program that you downloaded

A signature tells you who published a program. This checks what the program does. You need the program, a folder of proof files from its publisher, and a promise that you choose yourself. You don't have to trust the publisher, their compiler or the machine that they built on.

It works for small x86-64 Linux programs that are published this way. There are two so far:

| Program | What it does | Its promise |
| --- | --- | --- |
| `sha256sum` | Prints the SHA-256 of its input | [In words, and how to read it](../../examples/sha256sum/README.md) |
| `cat` | Copies its input to its output | [Below](#what-cat-promises) |

## Run it

1. Install `git`, [Rust](https://rustup.rs) and a C compiler, and get a fresh checkout of this repository. Don't take the checkout from the program's publisher. On a Mac, also run `brew install bash`, and add `--kernel=new` in step 4.
2. Unpack the program and its proof into a new folder. It may not be in the checkout, nor the checkout in it.
3. Read the promise in [`claims/`](claims/sha256sum.antt), and the definitions that it names in [`specs`](../../examples/sha256sum/specs/Lib.antt). The program's own page says it in words and explains the notation.
4. In the checkout's `rattle` folder, run this. The first run builds AnTT, which needs network access for Rust and its crates, and more time and memory than later runs ([what it takes](#what-it-takes)). Allow about 2 GB of disk.

```sh
bootstrap/recheck/verify.sh ~/new/sha256sum sha256sum ~/new/sha256sum.proof
```

The arguments are the program, the name of the promise and the proof folder. If all is well, the last line starts with `VERIFIED` and the exit status is 0. Otherwise it starts with `NOT VERIFIED` and gives the reason. The program itself is never started.

- Start `verify.sh` by its path, as above, and not with `bash verify.sh`. By its path, it ignores settings such as `BASH_ENV` that could replace its answer.
- Go by the last line and the exit status. A line that starts with `|` repeats a message about the files that you were given, so its words can come from their publisher. Characters other than plain English ones are shown as `?` there.
- It refuses to run if `PATH` has an empty or relative entry, the folder of the program or its proof, or a folder inside the proof. A file there could stand in for a command. It can't notice another folder that came with the download, if you put that in `PATH` yourself.
- Without `--tools`, Cargo builds the checkers. Cargo reads `.cargo/config.toml` in the checkout, in each folder around it and in your home folder, and such a file from the download could run a program. So the check refuses if the program or its proof is in a folder that also holds the checkout or your home folder. It also refuses if the checkout or a folder around it has such a file, unless it is your home folder's own. An archive that you unpacked straight into your home folder or the checkout could have replaced files there, and no check in this script can notice that.
- It makes folders for temporary files, and refuses if a folder around them belongs to another user, or if others may write to it and it isn't sticky. It doesn't look at ACLs of NFS or macOS. On a shared machine, set `TMPDIR` to a folder that only you can write to.

`verify.sh` uses two proof checkers by default, AnTT's fast one and its proved one. The proved one runs only on Linux. With `--kernel=new` it uses only the fast one. That is weaker: a proof made to exploit a fault in that one checker could pass.

## What a pass shows, and what it doesn't

`VERIFIED` means that the file you gave is, byte for byte, what the small compiler makes of a program which keeps the promise in your checkout, on the models of the processor and Linux.

It doesn't show:

- **Who made the program, or from which source.** The proof is about the program in the proof files. Source code that a publisher shows you plays no part in the check.
- **That the program is useful, fast or ever ends.** It shows what the promise says, and no more.
- **Anything about the calls before `main` starts and after it returns,** or about calls that map memory, start threads or wait on them. A promise doesn't see those. Both programs here ask Linux about memory and limits and set up signal handling before their first read.
- **That the file you run later is the one you checked.** The check reads a copy. Keep others from changing the file.

## What `cat` promises

Of the calls that a promise sees:

- It only reads its input and writes its output.
- At every moment, what it has written is the beginning of what it has read, and at most 4096 bytes are waiting.
- If it exits with 0, the input has ended and all of it was written. If it exits with 1, its last read or write failed.
- It never panics.

It doesn't promise that it ends, or how fast it is. It may stop early if it runs out of memory or stack. So a program that always stops at once would also keep this promise. Run the program to see that it's useful.

## What the check does

1. It copies the program and the proof, and refuses links and anything else that isn't a proof file. It also clears the environment variables.
2. AnTT checks the promise in your checkout, and for `sha256sum` that its definition gives four known digests. It also checks the logic, the model of the processor and Linux, and the proof of a small compiler.
3. `antt-core` checks every proof file, and that together they prove your promise of one program. It compares the definitions behind the promise with yours, and accepts no added axiom.
4. That small compiler makes the executable again, from the program that was proved.
5. The result is compared with your download, byte for byte.

| What you were given | What it says |
| --- | --- |
| A changed program, even by one bit | `of another program` |
| A proof of a different program that keeps the same promise | `of another program` |
| A program with a byte more or less | `of another program` |
| The proof of another promise | `the proof is damaged or incomplete` |
| A proof of a weaker promise | `the proof doesn't show this claim` |
| A proof whose copy of a definition says less than yours | `the caches' specs differ from the source's` |
| A proof about another function that is also called `sha256` | `the caches' specs differ from the source's` |
| A proof that relies on an axiom, even a standard one | `the proof uses an axiom` |
| Damaged, missing or mixed files | `the proof is damaged or incomplete` |

[`verify_test.sh`](verify_test.sh) tries these cases, and more: an added axiom, files that pose as the reader's own, links, extra files and environment variables that name another checker. For the axiom it adds a file with one to a good proof. A proof that itself rests on an axiom we tried by hand: it was refused too.

[`verify_faults.py`](verify_faults.py) tests the script itself, with stand-ins for the checkers. It makes each command that `verify.sh` starts fail once, and has the checkers end with 0 but give wrong answers. None of this may end in `VERIFIED`. It takes a few minutes.

## What it takes

| Program | Size | Its proof | Packed with `zstd -19` |
| --- | --- | --- | --- |
| `sha256sum` | 49,152 bytes | 46 MB in 1,912 files | 15 MB |
| `cat` | 32,768 bytes | 41 MB in 1,739 files | 13 MB |

The first run builds AnTT, and that needs more than the check itself:

- On x86-64 Linux, about 6 GB of memory for the largest process and about 10 minutes.
- On a Mac, about 7 GiB of memory and about 3 minutes, measured on an Apple Silicon Mac with 10 processors and 16 GB. For that, `verify.sh` builds AnTT there without link-time optimization. With it, the build passed 8 GiB. A Mac can check these programs, but not run them: they are for x86-64 Linux.

The times and memory below leave that build out.

| Program | Machine | Checkers | Time | Memory |
| --- | --- | --- | --- | --- |
| `cat` | x86-64 Linux, 24 processors, other work running | both, the default | 3 min 52 s | 2.7 GB for the largest process |
| `sha256sum` | x86-64 Linux, 24 processors, other work running | both, the default | 3 min 50 s | 2.7 GB for the largest process |
| `cat` | x86-64 Linux, 4 processors | both, the default | 9 min 6 s | 2.7 GB for the largest process |
| `cat` | x86-64 Linux, 4 processors | `--kernel=new` | 1 min 56 s | 1.3 GB for the largest process |
| `cat` | Apple Silicon, `--jobs=2`, other work running | `--kernel=new` | 54 s | 1.3 GB for the largest process |
| `sha256sum` | Apple Silicon, `--jobs=3`, other work running | `--kernel=new` | 50 to 55 s | 1.9 GB for all |

On a Mac, add `--kernel=new`: without it, the check stops at once with the exit status 2. In a checkout it also needs Bash 5 or later in `PATH` (`brew install bash`), since it first runs `generate.sh`, which the Mac's own Bash is too old for.

If you pack a proof with `tar` on a Mac, set `COPYFILE_DISABLE=1`. Otherwise `tar` adds files whose names start with `._`, and the check refuses the folder.

## What you still trust

- AnTT and `antt-core`, and the Rust toolchain that builds them. With both checkers, a fault has to be in both to let a false proof through, or in what they share. The proof of the proved one leaves out [sealing](../../../antt/docs/kernel/sealed.md).
- The definitions of the logic, the [model of x86-64 and Linux](../../docs/THREAT_MODEL.md), and [what is proved of the small compiler](../BACKEND.md#what-is-trusted). Your processor and kernel have to behave as that model says, and the program has to be started with its input, output and error open. The [threat model](../../docs/THREAT_MODEL.md#the-machine) lists more.
- `antt` alone for two steps, even with both checkers: it reads the promise from its text, and it computes the executable.
- The promise and all that it cites, so read it. A proof can't tell you that it's the promise you need.
- [`verify.sh`](verify.sh), with Bash and the usual command line tools. It has every step that decides, so it's the one script to read. [`written.sh`](written.sh) prepares files for it, in a folder of its own. A mistake there can only make the check fail, since `verify.sh` compares the files that decide with what they were before. In a checkout, `verify.sh` also runs [`generate.sh`](../mounts/generate.sh), which you trust too: it writes the modules that say what the names in the proof mean. A copy without that script has these modules in `build/mounts`, and then you trust whoever made the copy for them.
- Your own machine and account, including `PATH` and Cargo's settings. The check reads those. A program that already runs as you could change them, or change the check itself. `written.sh` runs with your rights too. So take all scripts from your checkout, and none from the program's publisher.

A hostile proof can also make the check slow, or use up your memory. Then you get no `VERIFIED`.

The checkers are research software. Faults that let them accept a false proof have been found and fixed, and more may exist. So don't take a pass as protection against a publisher who sets out to fool it.

## Publish a program this way

The program can have no `async` code, `asm fn` or foreign function, and its claim has to be at the lowest levels, `Claim {0, 0}`. Its promise needs the three files that `cat` has in `claims/`. A fourth, `NAME.examples`, may list modules with known answers, which the check then reads too. Publishing also needs the compiler: [build it](../../README.md#building-from-source) first. Then prove the program, cut the proof down to what a recipient needs, and make the executable from that:

```sh
bazel build //tests/programs/cat
bootstrap/recheck/recheck.sh cat --pack=build/cat.proof $(bootstrap/recheck/caches.sh tests/programs/cat)
bootstrap/recheck/recheck.sh cat build/cat build/cat.proof
```

The second command checks nothing of the program. It exits with 10 when it has made the folder, so a script with `set -e` has to allow that. The folder must not exist yet. For `sha256sum`, the folder is `examples/sha256sum`. Publish `build/cat` and `build/cat.proof`. A plain `tar` records your user name in the archive, so give it `--owner=0 --group=0 --numeric-owner` (GNU tar). This is not the file that `rattle` makes, since the small compiler doesn't optimize. Cutting took the proof of `cat` from 3.9 GB to 41 MB. It leaves out only what the check doesn't need. If it left out more, the check would fail.
