# Automatic checks

These run on GitHub's free machines, in public. `main` accepts a change only when **`required`** and **`scope`** are green.

## What runs

| Workflow | When | What | Time |
|---|---|---|---|
| [Checks](../.github/workflows/checks.yml) | Every pull request, forks included | Builds AnTT and runs its quick tests, checks the [broken programs](../rattle/tests/repairs/README.md) and the bootstrap script with simulated builds, and tests these checks | About 13 minutes |
| | If AnTT, the course or the checks change | [All of AnTT's test programs and doc-tests](../.github/ci/antt-tests.sh) on Linux, those of the kernels and the fixtures among them | About 65 minutes on four processors of a desktop; not yet measured here |
| | If AnTT or the course changes | The AnTT checks again on a Mac | 16 to 21 minutes, once GitHub has a Mac free |
| [Bootstrap](../.github/workflows/bootstrap.yml) | Weekly, or by hand | Builds the compiler from nothing, for `main` and for Anthropic's original source | 4 to 6 hours |
| [Roadmap](../.github/workflows/roadmap.yml) | Every pull request | `scope`: the description names one goal and says how to check the change | Seconds |
| [Weakened contracts](../.github/workflows/weakened.yml) | Every pull request | Lists changes that can make a proof or a test say less, [below](#weakened-contracts) | Under a minute expected |

A first pull request from a new contributor waits until a maintainer lets it run.

## What a green result means

- Every job that the change needed ran and passed. `required` fails if one failed, was cancelled or was skipped without a reason, and its summary gives the reasons.

## What it doesn't mean

- **Anything about the compiler.** No pull request builds it yet or runs its tests and proofs.
- **That the compiler is correct.** It checks its own proofs, and [no theorem covers the program that this builds](../rattle/bootstrap/README.md#what-is-trusted). [Checking them again](../rattle/bootstrap/recheck/README.md) with AnTT alone isn't automatic yet.
- **That all of AnTT's gate passes.** `antt/devloop.sh` also runs the two test programs that [`antt-tests.sh`](../.github/ci/antt-tests.sh) skips, tests marked `#[ignore]`, the builds with a second reading and audits, clippy and the guards on unsafe code and dependencies. No job does. On a Mac, Checks runs only a selection of tests.
- **Anything about the processor model's own Lean proofs, `x86-model/x86-run`, `rattle/tests/outside` or a Mac compiler.** No job builds these.
- **That the checks weren't weakened.** A pull request runs its own copy of the workflow. If it changes `.github/`, the summary says so, and a reviewer has to read those files.

## Weakened contracts

A proof can pass because the claim got smaller. This report lists, in the run's summary, what a reviewer should look at. A green run means that each changed file of the kinds it reads was read, **not** that nothing was weakened. It isn't a required check.

It lists, for `.rt`, `.antt`, `.rs`, Bazel files and a few others:

- contract clauses and ghost code that were added, removed or changed, among them type invariants
- marks such as `#![total]`, `#[partial]`, `#[unconfined]`, `#[cfg]` and `#[ignore]`, and removed `#[test]` marks
- new `axiom` statements, and more of words such as `trust_me` or `unsafe`, even in comments
- build settings such as `proved = False`, `unproved`, `axioms` and `manual` tags
- removed test rules and test files, added or removed `BUILD` files, changed `specs/` and `.bzl` files, symbolic links and `.github/`

It turns red if it can't read a file, for example one with an unclosed comment. A few test files are broken on purpose, so a change to one of them turns it red.

It misses:

- **Meaning.** It compares text. It can't tell a weaker clause from a stronger one, and it doesn't follow a name to its definition. A definition that a clause uses can change in another file, and only one under `specs/` is listed.
- **Code that a change stops building or testing** by other means: a removed `mod` line, other `srcs` or `deps`, a shorter list of tests.
- **Weaker tests**: a removed assertion, or a new expected output.
- **Settings and code that are computed**: Starlark that builds a name from pieces or takes a value from elsewhere, macros that write clauses, and generators of source files. Other kinds of file aren't read.
- **A clause that moves** between two places that it names alike.
- **Changes to itself.** The script comes from the base, but the workflow comes from the pull request, which can edit or remove it. A reviewer has to read any change to `.github/`.
- **A pull request with merge conflicts**, for which GitHub doesn't run it.

Run its tests with `python3 .github/ci/test_weakened.py`, and the report itself with `python3 .github/ci/weakened.py origin/main HEAD`.

## Same compiler, different builders

Each Bootstrap run writes the SHA-256 of its compilers to its summary. The original source, `3237c1496`, has to give `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0`, which [other people's builds](https://github.com/cfigueiroa/guizo/actions/runs/50671801586) gave. If it doesn't, the run fails. A match shows that this build can be repeated, not that the compiler is correct.

## If a check is red

- **`mac` was cancelled.** GitHub had no Mac within 15 minutes. Choose **Re-run failed jobs**.
- **Anything else.** Open the red job and read the log of the failed step. The summary of `required` names the jobs that did not pass. A flaky test counts as a failure.

Run the tests of these checks with `python3 .github/ci/test_ci.py`. It takes seconds and needs no compiler.

## Why it fits

A free Linux machine has 4 processors, 16 GB of memory and about 85 GB of free disk, and stops a job after 6 hours. These are times of other projects on such machines, until we have our own:

| Job | Limit | Measured elsewhere |
|---|---|---|
| Stages 0 and 1 | 5 h 45 min | [3 h 18 min](https://github.com/openrattleorg/rattle/actions/runs/51219582501), 3 h 18 min and, on a slow machine, [4 h 49 min](https://github.com/cfigueiroa/guizo/blob/main/guizo/measurements/bootstrap-run-50706143396.json) |
| Stages 2 to 5 | 3 h | 47 to 52 min |

One step of stage 1 takes 17 GB, so that job adds swap.

## Where the ideas come from

We read how others do this, and wrote our own. Cutting the build before stage 2 is from [openrattleorg/rattle](https://github.com/openrattleorg/rattle) (Dr Alex Mitre). Choosing jobs by what changed, and one job that checks the plan, are from [rattle-foundation/rattle](https://github.com/rattle-foundation/rattle). The swap, and most of the times above, are from [cfigueiroa/guizo](https://github.com/cfigueiroa/guizo) (Caio Figueirôa). The idea of reporting weakened contracts on a pull request is rattle-foundation's too.
