# Learn to prove what your code does

Eight short lessons, from your first promise to a repaired program. You don't need to know anything about proofs or mathematics. If you've written a function and a loop in any language, you can start.

**In 10 minutes** you'll see a checker find a bug that four passing tests missed. That's [lesson 1](1-promise.md).

## Who it's for

- **You write code, and you've never written a proof.** Do the lessons in order.
- **You use AI agents to write code**, and you want to know what a checked promise gives you. Do lessons [1](1-promise.md), [2](2-first-proof.md) and [5](5-what-yes-means.md), then read [8](8-repair.md). Lesson 5 ends with a checklist for proofs that you didn't write.

## The lessons

Rattle is a programming language that looks like Rust. In it, a function can carry promises about what it does. AnTT is the checker that decides whether the promises are kept. You can use AnTT without Rattle, and that's how the course starts.

| Lesson | One idea | Needs | Minutes |
|---|---|---|---|
| [1. A promise](1-promise.md) | A test checks one input. A promise covers them all. | AnTT | 10 |
| [2. Your first proof](2-first-proof.md) | A proof is a function that covers every case. | AnTT | 10 |
| [3. Goals and errors](3-goals.md) | Leave a gap, and the checker says what belongs there. | AnTT | 15 |
| [4. Every list](4-induction.md) | A proof can call itself on something smaller. | AnTT | 15 |
| [5. What a yes means](5-what-yes-means.md) | The checker checks the proof. You check the promise. | AnTT | 15 |
| [6. A contract](6-contract.md) | A Rattle function carries its promises with it. | AnTT, and Rattle for part 2 | 10 |
| [7. A loop](7-loop.md) | Find what's true in every round. | AnTT, and Rattle for part 2 | 15 |
| [8. A repair](8-repair.md) | Change the code, and never the promise. | AnTT, and Rattle for part 2 | 15 |

**Why this order?** The first five lessons run on an ordinary Mac or Linux machine. "What a yes means" comes before Rattle and not at the end, so you know what a weak promise is before you're asked to repair code without weakening one.

## Get AnTT

**On an Apple Silicon Mac**, [rattleup](https://github.com/rattlelang/rattleup#start-here) installs a ready-made copy. Follow its "Start here" section, and then put `antt` on your path:

<!-- not run: it changes the reader's own shell -->
```sh
export PATH="$HOME/.rattleup/bin:$PATH"
```

This lasts until you close the terminal. To keep it, add the line to `~/.zshrc`.

**The ready-made copy is out of date.** It was built before the fixes of 23 December ([#79](https://github.com/rattlelang/rattle/pull/79)), so it can accept some false statements that the current source refuses. It's fine for these lessons. For a result that matters, build the current source as below. It has [known faults](../../antt/docs/soundness-record.md) too.

**On Linux, or a Mac with an Intel processor**, there's no ready-made copy yet, so you build it. You need [rustup](https://rustup.rs), a C compiler and about 9 GiB of memory, and it takes about 15 minutes. We've tried x86-64 Linux and Apple Silicon, but no Intel Mac. The first build also downloads the version of Rust that AnTT uses.

If you already built AnTT by following the [main README](../../README.md#check-your-first-proof), don't build it again. Go back to the top folder, `rattle`, and skip to the last block of this section.

<!-- not run: it builds AnTT, which takes about 15 minutes -->
```sh
git clone --depth 1 https://github.com/rattlelang/rattle
cd rattle/antt
cargo build --release -p antt
cd ..
```

Then, from the folder `rattle`, put `antt` on your path:

<!-- not run: it changes the reader's own shell -->
```sh
export PATH="$PWD/antt/target/release:$PATH"
```

This lasts until you close the terminal. In a new one, go to the folder `rattle` and run that line again.

## Get the lessons

If you built AnTT, you have them already. Otherwise, this gets only the lessons and AnTT's library, which takes about 25 MB of disk. It uses `git`. If your Mac offers to install the command line developer tools when you first type `git`, accept, and then run the commands again.

First go to a folder where you want to keep your work. The commands below use your home folder. If you just installed AnTT, your terminal is still in the installer's folder, which you may want to delete later.

<!-- not run: it downloads from GitHub -->
```sh
cd ~
git clone --depth 1 --filter=blob:none --sparse https://github.com/rattlelang/rattle
cd rattle
git sparse-checkout set docs/learn antt/lib antt/third_party
```

Then go to the folder where the AnTT files are, and check that everything works:

<!-- not run: the check below is the same -->
```sh
cd docs/learn/antt
```

<!-- run: exit 0 -->
```console
$ antt check lights.antt
lights.antt: 3 declaration(s) admitted, 0 rejected, 0 with holes; …
```

If you see `0 rejected`, you're ready for [lesson 1](1-promise.md). Run all the `antt` commands in this folder.

If it doesn't work, or stops working in a new terminal:

- **`command not found: antt`** means that this terminal doesn't know where AnTT is. Run the `export PATH` line from [Get AnTT](#get-antt) again.
- **`cannot read lights.antt`** means that you're in another folder. Go back to `docs/learn/antt`, inside the folder `rattle` that you downloaded.

## How a lesson works

Each lesson has one idea, a file to run, a mistake to make on purpose, and an exercise. Edit the files in `antt/` with any text editor. The solutions are in [`solutions/`](solutions). Try first, but look when you're stuck for more than ten minutes.

- **To start a file again**, run `git checkout lights.antt`, with the name of your file.
- **To type a symbol** such as `→` or `≡`, copy it from the lesson or from another line in the file. Most exercises don't need any new ones.
- **`…` in the output** marks text that we left out. The end of the last line is about saved results, and it can be different each time.
- **A `warning`** about a name that nothing uses isn't an error.
- **`note` lines** are advice from the checker. You can skip them.

| Symbol | Read it as |
|---|---|
| `ℕ` | the whole numbers 0, 1, 2, … |
| `→` | "gives back", or "if … then" between two statements |
| `(n : ℕ) →` | "for every whole number `n`" |
| `≡` | "is equal to" |
| `≤` | "is at most" |
| `×`, `⊎` | "and", "or" |

## The Rattle compiler

You only need it for the second part of lessons 6, 7 and 8. It can't be installed on a Mac yet. It needs **x86-64 Linux**, and you have to [build it from source](../../rattle/README.md#building-from-source), which takes four to six hours on 12 cores with 32 GiB of memory. You also need the whole repository, not only the lessons.

Without it, you can still do the first part of each lesson and read the second. The output is there.

## How we check this course

A script runs the commands in these lessons, makes the same edits as you, and compares what's printed with what the lesson shows. It also checks that each exercise is refused until it's solved, and that a solution doesn't change the promises.

From the top of the repository:

<!-- not run: this is the script itself -->
```sh
python3 docs/learn/check.py
```

It needs the whole repository, so it fails in the small copy from [Get the lessons](#get-the-lessons). It also needs Python 3.9 or later and `antt` on your path. It reads your copy of the lesson files, so run it before you change them, or it reports your changes as wrong. Without the Rattle compiler, it says which parts it didn't check. The idea of checking a tutorial's output came from the first-proof pages of [rattle-foundation](https://github.com/rattle-foundation/rattle) and [openrattleorg](https://github.com/openrattleorg/rattle).
