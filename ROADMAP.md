# Rattle roadmap

We want people and coding agents to write fast systems software and show exactly which promises it keeps. We have four goals. Each one ends with something you can try yourself.

## Goals

| ID | Goal | Stage |
| --- | --- | --- |
| `MAC` | [Prove, build and run Rattle programs on your Mac](#1-rattle-on-your-mac) | Now |
| `AGENT` | [Agents repair broken code without weakening its promises](#2-repairs-you-can-trust) | Now |
| `VERIFY` | [Check a downloaded program without trusting whoever built it](#3-downloads-you-can-check) | Next |
| `PORT` | [Port a real Rust library and show what is proved](#4-a-real-rust-library) | Next |

One standing check, **`BASE`**, supports all four. It keeps the Linux build reproducible and catches regressions. In our [first recorded build](rattle/bootstrap/records/2026-12-20-x86-64-linux.md), the compiler's last two builds matched byte for byte. The next step is to record the compiler's tests and proof checks.

### 1. Rattle on your Mac

Today the proof checker, AnTT, runs on Apple Silicon. The compiler in this repository still needs x86-64 Linux and a build that takes hours.

**Done when** a newcomer with an Apple Silicon Mac can install a pinned release, then prove, build and run a small program without a Linux machine. Our target is 30 minutes from download to running program.

- [x] Run eight AnTT portability checks on Apple Silicon and Linux ([#13](https://github.com/rattlelang/rattle/pull/13), [#17](https://github.com/rattlelang/rattle/pull/17))
- [x] Reuse earlier proof results safely on a Mac ([#23](https://github.com/rattlelang/rattle/pull/23))
- [ ] Enforce memory limits on a Mac ([#24](https://github.com/rattlelang/rattle/pull/24))
- [ ] Choose a compiler design, after comparing it with the public [xymoxy/rattle](https://github.com/xymoxy/rattle) port
- [ ] Rebuild the compiler from its own source on a Mac, twice, with identical results
- [ ] Give the same answers as Linux on the shared tests, including programs that must be rejected
- [ ] Publish a download that a second person has installed and checked

### 2. Repairs you can trust

When an agent fixes code, the promise must stay the same. Changing the specification to fit the bug doesn't count.

**Done when** we publish a success rate over at least 30 broken programs, with every input and result available to rerun.

- [x] Show the values that made a check fail ([#9](https://github.com/rattlelang/rattle/pull/9))
- [x] Prepare the first experiment, which breaks and repairs `max` ([#12](https://github.com/rattlelang/rattle/pull/12))
- [x] Publish the [failed proof and successful repair of `max`](rattle/tests/programs/separate/repair-result.md) on Linux
- [x] Collect at least 30 broken programs of different kinds: [35, with 56 tempting wrong fixes](rattle/tests/repairs/README.md)
- [x] Run agents on all of them, and report failures and unfinished runs as well as successes: [first trial](rattle/tests/repairs/README.md#results-so-far)
- [ ] Find out whether the checker helps, with larger programs, repeated runs and other models

Each run fixes the specification, the settings and the limits on time and attempts. A timeout, a missing report or a proof with holes never counts as a success.

### 3. Downloads you can check

A signature tells you who published a program. We want you to be able to check what the program does.

**Done when** someone on a clean machine can check that the exact file they downloaded keeps a promise they chose, without trusting the publisher's compiler or build machine.

- [ ] Start with one small x86-64 Linux program and the existing [recheck tool](rattle/bootstrap/recheck/README.md)
- [ ] Check the proof, regenerate the program from what was proved and compare it with the download byte for byte
- [ ] Refuse a changed program, a proof of a different program and a proof of a weaker promise
- [ ] Publish the time, memory and proof size this takes, and what the recipient still has to trust

### 4. A real Rust library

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

- Put one ID on each pull request: `MAC`, `AGENT` or `BASE`. `VERIFY` and `PORT` open when their first task starts. To begin one sooner, [open a proposal](https://github.com/rattlelang/rattle/issues/new?template=proposal.yml).
- Say what changes for users and how someone else can check it. Work from people, agents and [upstream proposals](https://github.com/anthropics/rattle/pulls) gets the same review.
- Tick an item in the pull request that finishes it, with a link to the evidence.
- Maintainers keep at most one pull request open per goal, and three in total. We merge one at a time and recheck the rest.
- Propose new goals, breaking changes, weaker guarantees and changes to trusted code before writing them.

[Contributing](CONTRIBUTING.md) · [Open pull requests](https://github.com/rattlelang/rattle/pulls) · [Known limitations](rattle/docs/THREAT_MODEL.md)
