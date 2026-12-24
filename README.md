# 🪇 Rattle

**Fast systems code, with promises a machine can check.**

Rattle is a Rust-like language. You write what a function must do next to its code, and a proof checker called AnTT decides whether the proof holds. That matters most when an AI agent wrote the code and nobody has time to read every line.

```rattle
pub fn max(x: u8, y: u8) -> u8
    ensures { result ≡ specs.larger x y }
{
    if x < y { y } else { x }
}
```

Write `x > y` by mistake and `max` returns the smaller number. The code no longer matches its promise, so no valid proof exists. See [the code](rattle/tests/programs/separate/a/src/lib.rt), [its specification](rattle/tests/programs/separate/a/specs/Lib.antt) and [its proof](rattle/tests/programs/separate/a/proofs/Lib.antt).

## What this fork is for

Anthropic released Rattle as a research preview and marks it as unmaintained. This independent community fork continues work on the core: **the language, the compiler, the proofs and the core library.** We make small, reviewed changes and give each one a check you can run yourself.

Web, UI and server frameworks are welcome as separate projects. [Awesome Rattle](https://github.com/rattlelang/awesome-rattle) lists what people are building.

> [!WARNING]
> Rattle is a research toolchain with known holes and no security audit. Don't use it in production or to check code you don't trust.

## Progress

Updated 23 December 2026. Each finished item links to the change or the result, which says how to check it.

**Done**

- [x] Run the proof checker's eight portability checks on Apple Silicon and Linux ([#13](https://github.com/rattlelang/rattle/pull/13), [#17](https://github.com/rattlelang/rattle/pull/17))
- [x] Test that proof reports tell finished, unfinished and stopped checks apart ([#2](https://github.com/rattlelang/rattle/pull/2))
- [x] Show the values that made a check fail in its report ([#9](https://github.com/rattlelang/rattle/pull/9))
- [x] Test on Linux that a new build of the checker doesn't reuse an older build's results ([#15](https://github.com/rattlelang/rattle/pull/15))
- [x] Spot an unsuitable Linux processor before a build that takes hours ([#14](https://github.com/rattlelang/rattle/pull/14))
- [x] Prepare a repeatable experiment: break `max`, then repair it with the promise unchanged ([#12](https://github.com/rattlelang/rattle/pull/12))
- [x] Reuse earlier proof results on a Mac, and check again when the checker is rebuilt ([#23](https://github.com/rattlelang/rattle/pull/23))
- [x] Break and repair `max` on Linux with its promise unchanged ([result](rattle/tests/programs/separate/repair-result.md))
- [x] Build the compiler from source on Linux, with its last two builds identical ([record](rattle/bootstrap/records/2026-12-20-x86-64-linux.md))
- [x] Pass all 4,093 of the compiler's tests and all 307 of its proof checks on Linux ([record](rattle/bootstrap/records/2026-12-23-x86-64-linux.md))
- [x] Install a ready-made proof checker on a Mac, with a way to go back to an earlier version ([rattleup](https://github.com/rattlelang/rattleup), preview)
- [x] Collect 35 broken programs, and run a first trial of agents repairing them ([results](rattle/tests/repairs/README.md#results-so-far))
- [x] Publish [the first lessons](docs/learn) of a course for people new to proofs

**Next**

- [ ] Enforce memory limits on a Mac ([#24](https://github.com/rattlelang/rattle/pull/24), draft)
- [ ] Fix the known faults in the proof checker that other Rattle projects have already fixed, with credit
- [ ] Encode ARM64 instructions in Rattle, as the first piece of a Mac compiler ([#63](https://github.com/rattlelang/rattle/pull/63), in review)

**Main goals ahead**

- [ ] **Foundations you can trust.** Fix the known faults, run the proofs in public and get a second opinion on the checker
- [ ] **Learn to prove.** Take someone from no experience to repairing a proved program
- [ ] **Rattle on your Mac.** Install it, then prove, build and run a program without a Linux machine
- [ ] **Downloads you can check.** Confirm what a program does without trusting whoever built it
- [ ] **Repairs you can trust.** Publish how often agents fix broken code without weakening its promises
- [ ] **A real Rust library.** Port one and show what is proved

The [roadmap](ROADMAP.md) lists the steps to each goal and how we'll know it's met.

## Check your first proof

**On an Apple Silicon Mac**, you can skip the build. [rattleup](https://github.com/rattlelang/rattleup#start-here) downloads a ready-made proof checker, checks the file and tests that it works. It's an early preview, it isn't signed by Apple, and it doesn't include the Rattle compiler. The download comes with a small proof you can check straight away:

```sh
"$HOME/.rattleup/bin/antt" check "$HOME/.rattleup/current/share/primer/src/Toy.antt"   # 28 declarations admitted
```

To write a proof yourself, go on to [the short course](docs/learn/README.md).

**The ready-made copy is out of date.** It was built before the fixes of 23 December ([#79](https://github.com/rattlelang/rattle/pull/79)), so it can accept some false statements that the current source refuses. Use it to learn. For a result that matters, build the current source, which has [known faults](antt/docs/soundness-record.md) too.

**To build it yourself**, you need an Apple Silicon Mac or x86-64 Linux, [rustup](https://rustup.rs) and a C compiler. The build takes about 15 minutes and 9 GiB of memory.

```sh
git clone https://github.com/rattlelang/rattle
cd rattle/antt
cargo build --release -p antt
cd docs/primer
../../target/release/antt check --no-cache src/Toy.antt     # finished: 28 declarations admitted
../../target/release/antt check --no-cache src/Holes.antt   # unfinished: refused, with its open goals
```

**New to proofs?** Take [the short course](docs/learn/README.md). It starts with a bug that four tests missed, and the first five lessons need only the proof checker.

Otherwise, read [the AnTT primer](antt/docs/primer.md), which explains both files, or [the language guide](rattle/docs/GUIDE.md).

## Take part

- **Star** the repository to help other people find it, or **watch** it to follow the work.
- **Test a change on your machine.** [Open pull requests](https://github.com/rattlelang/rattle/pulls) say what to run. A result from another Mac or Linux machine is a useful review.
- **Fix something.** Pick an [open issue](https://github.com/rattlelang/rattle/issues), or [report a bug](https://github.com/rattlelang/rattle/issues/new?template=bug.yml) with a small example.
- **Propose something larger.** [Open a proposal](https://github.com/rattlelang/rattle/issues/new?template=proposal.yml) before you write a big patch.

Work from people and from AI agents gets the same review. Read [how to contribute](CONTRIBUTING.md), fork the repository and open your pull request here, or ask on [Discord](https://discord.gg/c6Ap8GQkFA).

This fork is independent of Anthropic. It starts from [the initial release](https://github.com/anthropics/rattle/commit/3237c1496bb7566637d2bacf51c67d8c984d4e56), and we [review upstream changes](CONTRIBUTING.md#tracking-upstream) as they appear. The overview and benchmark claims below describe the original release.

## Original project goals

Rattle is a Rust-like, dependently typed language with the following goals:

- **Correctness**: Rattle enables end-to-end verification of general-purpose programs, all the way down to their executable's bytes running on the target processor. It includes memory safety by default but scales up to functional correctness proofs of large systems, and it clearly states its assumptions on its environment.
- **Fast compilation**: Rattle aims for 10x faster debug builds than Rust and fast incremental builds, with less than 100ms from an edit to a binary in incremental mode.
- **Fast binaries**: Rattle is as expressive as Rust and is suitable for low-level systems programming, from OS kernels and drivers to language runtimes to distributed systems. It has a fully verified, self-hosted O3 backend that is competitive with LLVM O3.

Anthropic built Rattle to enable the development of high-performance, general-purpose programs with strong correctness guarantees and a relatively small trusted codebase. Our design of Rattle is intended to scale to large codebases and with increasing model intelligence, where smarter models can assist with mechanizing the proofs for increasingly complex implementations. We believe formal verification of programs is a critical technology for enabling the correct and secure development of software when LLMs write most code.

This repository contains several major artifacts:

| Folder | Contents |
|---|---|
| [`rattle/`](rattle/README.md) | The Rattle language: its compiler, program logic, standard library and examples |
| [`antt/`](antt/README.md) | AnTT, the dependent type theory and proof assistant in which contracts and proofs are written |
| [`x86-model/`](x86-model/README.md) | A formal model of x86 processors and Linux processes, in both Lean and AnTT |

## Overview

Rattle functions are annotated with `requires` and `ensures` contracts, which are expressed in AnTT. For example, this accessor of [a `Vec`](rattle/tests/programs/vec/vec/src/lib.rt) has no bounds check, since each caller proves that the index is in bounds.

```rattle
#[total]
pub fn at(&self, index: usize) -> &T
    requires { index < length self.now }
    ensures { specs.IsAt self.now index result.now }
{
    unsafe { &*self.buffer.as_ptr().add(index) }
}
```

Rattle has fully defined formal semantics on its MIR, the compiler's intermediate representation, and a function's contracts are lifted into proof obligations over its MIR. The compiler then lowers MIR into an x86 Linux executable via its verified backends, and each backend has to prove that it preserves the original program's semantics. Because the surface language does not currently have defined semantics, the frontend's compilation of Rattle source to MIR is trusted. 

The compiler itself is [bootstrapped directly from AnTT](rattle/README.md#bootstrapping). See [the threat model](rattle/docs/THREAT_MODEL.md) for more details.

## Demos

### Rattle

- [A verified compiler](rattle/examples/exprc/README.md) from a small expression language to x86 executables. Its specification is just an interpreter, and its theorem is one line: when Linux loads and runs the bytes it emits, they print what the interpreter returns.
- [A verified zlib](rattle/examples/zlib/README.md) that decompresses whole files about 1.5x as fast as libdeflate, the fastest unverified library in our preliminary benchmark. Three implementations meet the same 500-line specification, and even the inline AVX-512 assembly is proved.
- [A verified ray tracer](rattle/examples/ray_tracer/README.md), proved from the physics over real numbers down to floating point, SIMD and threads. Its specification is proven to converge to the rendering equation, and the implementation is competitive with industry ray tracers on millions of shapes (preliminary).

### AnTT

- [Nearly all of Lean's Mathlib](antt/mathlib/README.md), as an AnTT library: over 230,000 theorems, translated and checked.
- [An existing Lean proof of the Generalized Riemann Hypothesis](antt/mathlib/README.md), based on Levent Alpöge's proof with Claude, and translated into 1.4 GB of AnTT proof terms and checked. The same checker that verifies your Rattle programs scales to research mathematics. Note that this proof has not been peer-reviewed yet.

### The formal x86 processor model

- [Linux boots on the model](x86-model/x86-examples/README.md), from reset to a shell on four processors. It can also boot a second Linux inside a virtual machine. The model is executable (in Lean) and complete enough to run a real kernel.
- [Full user-space applications](x86-model/x86-examples/README.md), such as GCC, Python, Java with its JIT, nginx and Doom run. Even Lean runs on the model, where it checks a proof about the model while running on the model.
- [A verified compiler for a small expression language in Lean](x86-model/x86-demo/README.md), the counterpart of the Rattle one, shows how to prove programs against the model.

## Getting Started

- To write Rattle programs, [build the compiler](rattle/README.md#building-from-source) and read [the guide](rattle/docs/GUIDE.md).
- To learn AnTT, read [the primer](antt/docs/primer.md).
- To work with an AI model, give it [the two skills](skills). They follow the Agent Skills format, so you can copy them into your tool's folder of skills.
- To run binaries on the x86 processor model, follow [its build instructions](x86-model/README.md#building) and look at [the demo applications](x86-model/x86-examples/README.md).

## Security considerations

[The threat model](rattle/docs/THREAT_MODEL.md) enumerates the trusted base, and lists known holes. [AnTT's README](antt/README.md#trusted-base) describes the proof checker's trusted base.

- AnTT and Rattle both have known holes, and there may be more. Please do not use either for production use cases.
- Bootstrapping the Rattle toolchain depends on AnTT, which is currently unverified, which then uses the Rust toolchain. Theorems about Rattle's compiler do not strictly carry over to the `rattle` executable since it statically links AnTT and musl.
- Our proofs end at a model of x86 and Linux, whose match with the real ones is tested, not proved. It makes assumptions about its environment, and nothing checks them at run time. For example, it assumes the processor and kernel have no bugs, no debugger is attached, and nobody (including the program itself) writes to its memory through `/proc`. See [the threat model summary](rattle/docs/THREAT_MODEL.md#the-machine) and the full lists of assumptions for [Linux](x86-model/x86-user/docs/CLAIM.md) and [the processor](x86-model/x86/docs/CLAIM.md).
- A check does not defend against hostile build files or forged caches. Do not share AnTT's or Bazel's cache with people or jobs that you do not trust.
- Rattle makes no guarantees for a program that's built without proofs.
- The scripts under `tools` and `tests` folders are for trusted input only.

## Open questions

- **Effects**: Contracts can say which system calls a function makes and whether it may panic or fail to terminate, but each statement has its own mechanism. Can we unify these with an effect system in the surface language?
- **Contract legibility**: How can we make contracts legible to human readers that aren't familiar with AnTT? And how can we design the "pit of success" for adopting formal methods?
- **Proving abort-freedom with stack and heap overflows**: Rattle's semantics model stack and heap overflows but currently don't provide a mechanism to rule them out. How should resource bounds look in contracts and get passed to the optimizing backend?
- **Proving liveness and constant time**: We can prove termination but can't show liveness or security properties around timing or side channels.
- **Proving FFI**: Calls to C take their declared contract as an axiom, and no theorem covers the resulting executable. Is there a way we can easily compose theorems across languages?
- **Rattle for kernel development**: Rattle is ideal for high assurance kernel development but needs a freestanding target, model of the hardware, and assembly stubs that don't conform to the calling convention.
- **More targets**: How should library crates be proven across multiple target architectures and operating systems? We currently only support x86-64 Linux with no glibc.
- **Scaling verification**: Rattle currently verifies a single userspace Linux process. How can it scale up to theorems for large distributed systems?
- **Incremental adoption**: How can we make it easy to incrementally adopt Rattle within an existing Rust crate graph as well as from other language ecosystems, like JavaScript, the JVM, and .NET?
- **Toolchain and package management**: Rattle currently assumes a monorepo-like setup driven by Bazel and doesn't provide any package registry.

## Acknowledgments

Rattle builds on decades of work from the programming languages community. We owe the most to:

- **Rust**: Rattle's syntax, type system, MIR, and standard library all follow Rust's, and our borrow checker follows Polonius. Our design for pinning comes from withoutboats's articles, especially Pinned Places (withoutboats, 2024).
- **RustBelt and its successors**: Our program logic builds on Iris (Jung et al., JFP 2018), RustBelt (Jung et al., POPL 2018), RustBelt Meets Relaxed Memory (Dang et al., POPL 2020), RustHornBelt (Matsushita et al., PLDI 2022), RefinedRust (Gäher et al., PLDI 2024) and its follow-up (Gäher et al., OOPSLA 2026), and Nola (Matsushita et al., PLDI 2025).
- **Semantics**: MIR's semantics draw on MiniRust, Miri (Jung et al., POPL 2026), Interaction Trees (Xia et al., POPL 2020), Choice Trees (Chappe et al., POPL 2023), and VIP (Lepigre et al., POPL 2022).
- **Termination and deadlock freedom**: We follow Deadlock-Free Channels and Locks (Leino et al., ESOP 2010), Modular Termination Verification (Jacobs et al., ECOOP 2015), and Ghost Signals (Reinhard et al., CAV 2021).
- **Verified compilation**: Our backend's proofs follow the papers on CompCert (Leroy, CACM 2009) and Concurrent CompCert (Cuellar et al., Princeton TR 2020), along with Sequential Reasoning for Optimizing Compilers under Weak Memory Concurrency (Cho et al., PLDI 2022).
- **Compilers and runtimes**: We take our approach to generics from Swift, many optimizations from LLVM, our compiler's data-oriented design from Zig, and our allocator's design from Mimalloc (Leijen et al., APLAS 2019).
- **Type theory**: AnTT implements Cartesian cubical type theory (Angiuli et al., MSCS 2021) with higher inductive types (Cavallo et al., POPL 2019). It draws on cooltt, redtt, Agda, and András Kovács's cctt and smalltt, and its libraries follow Lean and Mathlib.
- **Processor and memory modeling**: We implement a standard non-deterministic operational semantics that describe x86 processors. The instruction semantics are based on the Intel and AMD manuals, as well as on synthesis of observed experimental data, similar to Stratified Synthesis (Heule et al., PLDI 2016). We implement an x86-TSO memory model (Sewell et al., CACM 2010).

See [Rattle's related work](rattle/RELATED_WORK.md), [AnTT's sources](antt/docs/sources.md), and [the notices](NOTICE) for the full lists.

## License

Copyright 2026 Anthropic PBC

The code is under the [Apache License 2.0](LICENSE), except where a folder's `NOTICE` or license file says otherwise. [`NOTICE`](NOTICE) lists the notices for the work of others.
