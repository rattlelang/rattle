# Rattle roadmap

We want people and coding agents to write fast systems software and show exactly which promises it keeps. We work on the foundations first: a proof checker you can trust, a compiler you can check, and lessons that anyone can follow. Each goal ends with something you can try yourself.

## Goals

| ID | Goal | Stage |
| --- | --- | --- |
| `BASE` | [Make the checker and the compiler worth trusting](#1-foundations-you-can-trust) | Now |
| `LEARN` | [Go from no experience to repairing a proved program](#2-learn-to-prove) | Now |
| `MAC` | [Prove, build and run Rattle programs on your Mac](#3-rattle-on-your-mac) | Now |
| `VERIFY` | [Check a downloaded program without trusting whoever built it](#4-downloads-you-can-check) | Now |
| `AGENT` | [Agents repair broken code without weakening its promises](#5-repairs-you-can-trust) | Next |
| `PORT` | [Port a real Rust library and show what is proved](#6-a-real-rust-library) | Later |

### 1. Foundations you can trust

A proof is only as good as the program that checks it. The [soundness record](antt/docs/soundness-record.md) lists the ways that were known at release to make AnTT accept something it shouldn't. Fixing those, and the ones found since, comes before new features.

**Done when** every known way to get a wrong "yes" is fixed, refused or clearly reported, each with a test. A change that breaks a proof can't be merged. A second checker, written separately, agrees with AnTT on its whole library.

- [x] Build the compiler from source on Linux, with its last two builds identical ([record](rattle/bootstrap/records/2026-12-20-x86-64-linux.md))
- [x] Record the compiler's own tests and proof checks on Linux ([record](rattle/bootstrap/records/2026-12-23-x86-64-linux.md): all 4,093 tests and all 307 proof checks passed)
- [ ] Bring in the fixes for known faults that other Rattle projects have already made, with credit to their authors
- [ ] Build the compiler and run its proofs in public, on each change that can affect them
- [ ] Build from nothing on a schedule, and compare the result with other people's builds
- [ ] Finish a second proof checker, written in Rattle, that shares no code with AnTT's own

### 2. Learn to prove

You shouldn't need a mathematics degree, or a build that takes hours, to understand what a proof tells you.

**Done when** someone who has never written a proof can finish a short course in an afternoon, without help, and then repair a broken program they haven't seen before.

- [x] Publish [the first lessons](docs/learn), which need only the ready-made proof checker on a Mac or a build of it on Linux
- [x] Add [lessons on contracts, loops and repairs](docs/learn/6-contract.md). These need the full compiler, so they stay Linux-only until the Mac goal is met
- [ ] Check every example, mistake and solution automatically on each change
- [ ] Have five people who are new to proofs finish it, and fix the places where they got stuck

### 3. Rattle on your Mac

Today the proof checker, AnTT, runs on Apple Silicon. The compiler in this repository still needs x86-64 Linux and a build that takes hours.

**Done when** a newcomer with an Apple Silicon Mac can install a pinned release, then prove, build and run a small program without a Linux machine. Our target is 30 minutes from download to running program.

- [x] Run eight AnTT portability checks on Apple Silicon and Linux ([#13](https://github.com/rattlelang/rattle/pull/13), [#17](https://github.com/rattlelang/rattle/pull/17))
- [x] Reuse earlier proof results safely on a Mac ([#23](https://github.com/rattlelang/rattle/pull/23))
- [x] Install a pinned proof checker on a Mac and check that it works ([rattleup](https://github.com/rattlelang/rattleup), preview). The pinned checker is older than the fixes of 23 December ([#79](https://github.com/rattlelang/rattle/pull/79)) and can accept some false statements that the current source refuses
- [ ] Enforce memory limits on a Mac ([#24](https://github.com/rattlelang/rattle/pull/24))
- [ ] Write ARM64 instructions and signed Mac programs from Rattle, with proofs ([#63](https://github.com/rattlelang/rattle/pull/63) has the instructions)
- [ ] Publish our own Mac code generator, and compare its answers with other public ports such as [xymoxy/rattle](https://github.com/xymoxy/rattle)
- [ ] Prove that our ARM64 code follows the small abstract machine that the Linux code generator is already proved against
- [ ] Compare our model of the processor with real Macs
- [ ] Rebuild the compiler from its own source on a Mac, twice, with identical results
- [ ] Give the same answers as Linux on the shared tests, including programs that must be rejected
- [ ] Publish a download that a second person has installed and checked

### 4. Downloads you can check

A signature tells you who published a program. We want you to be able to check what the program does.

**Done when** someone on a clean machine can check that the exact file they downloaded keeps a promise they chose, without trusting the publisher's compiler or build machine.

- [x] Start with one small x86-64 Linux program and the existing [recheck tool](rattle/bootstrap/recheck/README.md): [`cat`](rattle/bootstrap/recheck/DOWNLOADS.md)
- [x] [Check the proof](rattle/bootstrap/recheck/verify.sh), regenerate the program from what was proved and compare it with the download byte for byte
- [x] [Refuse](rattle/bootstrap/recheck/verify_test.sh) a changed program, a proof of a different program and a proof of a weaker promise
- [x] Publish [the time, memory and proof size](rattle/bootstrap/recheck/DOWNLOADS.md#what-it-takes) this takes, and [what the recipient still has to trust](rattle/bootstrap/recheck/DOWNLOADS.md#what-you-still-trust)
- [ ] Put a program and its proof up for download, and have someone else check them on their own machine

### 5. Repairs you can trust

When an agent fixes code, the promise must stay the same. Changing the specification to fit the bug doesn't count.

**Done when** we publish a success rate over at least 30 broken programs, with every input and result available to rerun.

- [x] Show the values that made a check fail ([#9](https://github.com/rattlelang/rattle/pull/9))
- [x] Prepare the first experiment, which breaks and repairs `max` ([#12](https://github.com/rattlelang/rattle/pull/12))
- [x] Publish the [failed proof and successful repair of `max`](rattle/tests/programs/separate/repair-result.md) on Linux
- [x] Collect at least 30 broken programs of different kinds: [35, with 56 tempting wrong fixes](rattle/tests/repairs/README.md)
- [x] Run agents on all of them, and report failures and unfinished runs as well as successes: [first trial](rattle/tests/repairs/README.md#results-so-far)
- [ ] Find out whether the checker helps, with larger programs, repeated runs and other models

Each run fixes the specification, the settings and the limits on time and attempts. A timeout, a missing report or a proof with holes never counts as a success.

### 6. A real Rust library

**Done when** one small, published Rust library passes the same tests in Rust and in Rattle, with a list of what is proved, what is only tested and what is missing.

- [ ] Choose a library, and list the features it needs that Rattle lacks
- [ ] Port one function with its tests and a useful promise
- [ ] Port the rest, and compare its speed with the original

## How far a proof reaches

"Verified" can mean different things on different platforms, so we'll say how far each one goes.

| Platform | Check proofs | Build programs | What a proof covers |
| --- | --- | --- | --- |
| x86-64 Linux | Yes | Yes | The finished program, against models of the processor and Linux. With foreign code, only the compiler's intermediate form (MIR) |
| Apple Silicon Mac | Yes, on trial | Not yet | Statements checked in AnTT. No Mac program yet |

If a Mac compiler's last steps are tested rather than proved, this table will say so. Every result also depends on the parts listed in the [threat model](rattle/docs/THREAT_MODEL.md).

## Later

- **Faster feedback.** Measure build time, edit-to-answer time, proof time and memory. Require repeatable gains on two workloads with unchanged proof results.
- **JSON.** Prove that writing a byte array as JSON and reading it back returns the original. Test that `[256]` and `[1]x` are refused.
- **TLS with [Rustls](https://github.com/rustls/rustls).** Prove that a client sends data only after Rustls reports an authenticated connection. Certificate checks and cryptography stay with Rustls.
- **Embedded data.** Build files into a program with a promise about their contents.

## What we leave to other projects

Web, UI and server frameworks, phones and GPUs are outside this roadmap. They can grow as separate projects, and [Awesome Rattle](https://github.com/rattlelang/awesome-rattle) lists some of them. We do want to hear when one is held back by the language, the compiler or the core library.

## How we work

- Put one ID on each pull request: `BASE`, `LEARN`, `MAC`, `VERIFY` or `AGENT`. `PORT` opens when its first task starts. To begin it sooner, [open a proposal](https://github.com/rattlelang/rattle/issues/new?template=proposal.yml).
- Say what changes for users and how someone else can check it. Work from people, agents and [upstream proposals](https://github.com/anthropics/rattle/pulls) gets the same review.
- Tick an item in the pull request that finishes it, with a link to the evidence.
- Maintainers keep at most one pull request open per goal, and four in total. We merge one at a time and recheck the rest.
- Propose new goals, breaking changes, weaker guarantees and changes to trusted code before writing them.

[Contributing](CONTRIBUTING.md) · [Open pull requests](https://github.com/rattlelang/rattle/pulls) · [Known limitations](rattle/docs/THREAT_MODEL.md)
