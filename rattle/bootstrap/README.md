# Bootstrapping

The Rattle compiler is written in Rattle, so something else has to compile it first. We use AnTT for this, which means that you can build the whole toolchain from source without a prebuilt Rattle binary. See [building from source](../README.md#building-from-source) for the commands.

## Check the Linux host

Run these commands from `rattle/` on the machine or VM that will execute the generated code. The CPU check reads a local file and needs no compiler or network access.

```sh
uname -sm                       # expect Linux x86_64
awk -f bootstrap/check-cpu.awk /proc/cpuinfo
```

The default [processor assumption](../docs/THREAT_MODEL.md#the-machine) is x86-64-v3. An AVX2 flag alone misses requirements such as BMI2. The command compares every processor’s reported flags with the [13 features named by the backend](../compiler/backend/x86/inst/specs/Level.antt). Linux calls LZCNT `abm` and spells SSE4.1 and SSE4.2 `sse4_1` and `sse4_2`.

- Exit 0 means the input lists those features for every processor. This is a partial check. It cannot certify the entire x86-64-v3 level, OS behavior, optional AVX-512 features or any proof.
- Exit 1 identifies missing flags by processor. Check which features the VM exposes before running generated code.
- Empty or malformed processor records give exit 2. Treat unreadable input or any other failure as inconclusive.

Run `bash bootstrap/check-cpu-test.sh` to exercise the parser on synthetic records, including a second processor without BMI2. This works without a Linux host.

### Test the bootstrap driver

From `rattle/`, run `bash bootstrap/check-stages-test.sh`. It runs [bootstrap.sh](../bootstrap.sh) in a temporary directory with simulated compiler steps. Matching stages must install the compiler and print its checksum. A difference in a nested file or a failed stage 5 must leave no installed compiler, even if one existed before the run.

This quick check does not build Rattle or establish that real stages 4 and 5 match.

### Record a baseline

For an example, see [our build of 20 December 2026](records/2026-12-20-x86-64-linux.md).

1. Record the Git revision, kernel, CPU check, available memory and free space. Check the checkout and temporary filesystem separately. Allow 32 GiB of RAM for the [bootstrap](../README.md#building-from-source) and 100 GB of disk for the [full tests](../README.md#testing). Build actions need a writable temporary directory that permits execution.
2. Record the versions of Bash, GNU coreutils, GCC and Bazel. Use the [pinned Bazel version](../.bazelversion). Save the active toolchain, verbose `rustc` and Cargo versions and installed musl target printed by the source build. Check that Rust matches [AnTT’s pin](../../antt/rust-toolchain.toml), `nightly-2026-08-15`. A [rustup directory override](https://github.com/rust-lang/rustup/blob/411bf22d57cfad43c7f9903d7a3e9093f97833cb/doc/user-guide/src/overrides.md) can change the selection, and direct binaries on `PATH` can bypass rustup.
3. Follow the [source build](../README.md#building-from-source) in a fresh checkout. Save the [bootstrap script](../bootstrap.sh) exit status, its stage 4 and 5 comparison and the final compiler checksum together. Record the compiler tests and proof checks separately. Matching stage outputs establish reproducibility within this build. Compiler correctness is a separate question.

Both [Cargo invocations](steps.sh) run in `../antt`. Stage 0 inherits `RUSTUP_TOOLCHAIN`, `RUSTC` and `CARGO_BUILD_RUSTC` if set. Stage 2 drops them when building the shared image. The recipe clears all three before installing the target. The [Rust flags](../bazel/rust.bzl) for stage 0 do not select x86-64-v3. Building AnTT alone cannot establish that later compiler stages will run.

## Stages

`bootstrap.sh` runs a fixed schedule, similar to rustc's.

| Stage | Built by | Result |
|---|---|---|
| 0 | Cargo | AnTT |
| 1 | AnTT | A slow compiler without the prover |
| 2 | Stage 1 | The full compiler |
| 3 | Stage 2 | A dev build, which is fast enough to run O3 |
| 4 | Stage 3 | An O3 build |
| 5 | Stage 4 | Another O3 build, which must match stage 4 byte for byte |

For stage 1, AnTT runs a small Rattle compiler that is itself written in AnTT. [The reference front end](../reference/README.md) lowers source to MIR, and a simple backend in `backend/` turns that MIR into an executable. This backend is verified against [the same theorem](../compiler/backend/refinement/README.md) as the main compiler, and AnTT checks its proof directly. That theorem assumes that the reference's MIR never faults, which we don't prove.

## Rechecking proofs

The `rattle` executable normally checks proofs itself, so a buggy compiler could accept a bad proof. For a program without `async`, assembly, or foreign code, you can instead [recheck its proofs](recheck/README.md) with AnTT alone and then compile it with the bootstrap backend.

## What is trusted

- AnTT and the Rust toolchain that builds it.
- The reference front end, which is not verified.
- The semantics of MIR and the model of x86 and Linux.
- The shell scripts that drive the build.

The final `rattle` executable is not verified, since it statically links AnTT (written in Rust) and `bootstrap.sh` builds it without checking proofs. [BACKEND.md](BACKEND.md) has the precise theorem, the full trusted base and the backend's design.
