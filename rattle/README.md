# Rattle

This folder contains the Rattle language: its compiler, program logic, standard library and examples. If you are new to Rattle, build the compiler below and then read [the guide](docs/GUIDE.md).

## How it works

- **Contracts**: Functions declare `requires` and `ensures` contracts written in AnTT. The compiler turns each function into proof obligations, discharges the routine ones from the borrow checker, and leaves the rest to a tactic or [handwritten proof](docs/BY_HAND.md).
- **Verified unsafe code**: `unsafe` blocks are verified along with everything else, so a verified program without foreign code has no undefined behavior.
- **A Rust dialect**: Rattle supports a Rust dialect, similar to how Rust handles editions. You can start from [ordinary Rust](tests/dialect/README.md) without contracts and get memory safety proofs, often without manual proof effort.
- **A verified backend**: Proofs are about MIR, the compiler's intermediate representation, and [the backend's theorem](compiler/backend/refinement/README.md) carries them down to the executable for programs without foreign code. The front end, which lowers source to MIR, is proven memory safe apart from its calls into AnTT, but we trust it to be correct.
- **Self-hosting**: The compiler is written in Rattle and [bootstraps from AnTT](#bootstrapping).

## Bootstrapping

The Rattle compiler is written in Rattle, so something else has to compile it first. We use AnTT for this, which means that you can [build the whole toolchain from source](#building-from-source) without a prebuilt Rattle binary.

1. **Build AnTT**: Cargo builds AnTT, which can run programs as well as check proofs. This currently trusts the production implementation of AnTT in Rust.
2. **Build a first compiler**: AnTT runs a small Rattle compiler that is itself written in AnTT, with a reference front end and a simple, verified backend. This compiles the real compiler's source into an executable.
3. **Self-host**: The compiler then rebuilds itself multiple times, ending with two O3 builds that must match byte for byte.

The final `rattle` executable is not verified, since it statically links AnTT and we build it without checking proofs. To avoid trusting it to check its own backend, we also [recheck those proofs](bootstrap/recheck/README.md) with AnTT alone. See [the bootstrap's README](bootstrap/README.md) for each stage and what is trusted.

## Limitations

Rattle only supports x86-64 Linux. The language and standard library are [incomplete](docs/GUIDE.md#what-is-missing).

A verified program can still abort by running out of stack or heap, and the backend's theorem allows a stack overflow at any call. [The threat model](docs/THREAT_MODEL.md) enumerates the trusted base and lists known holes.

## Getting started

Use x86-64 Linux. The default [processor model](docs/THREAT_MODEL.md#the-machine) assumes x86-64-v3, which includes more than AVX2. [Check the CPU flags and build environment](bootstrap/README.md#check-the-linux-host) before starting a long build.

For the examples below, allow 16 GiB of memory and about 10 GB of disk. You also need network access, gcc and [Bazelisk](https://bazel.build/install/bazelisk) installed as `bazel`. [Build the compiler from source](#building-from-source), which takes four to six hours and also needs rustup and 32 GiB of memory, and then run the following from this folder.

```sh
echo hello | bazel run //tests/programs/cat   # prove a program that copies its input, and run it
bazel test //tests/runner/stack:stack_test    # run a crate's #[test] functions
```

The first build checks the logic and standard library, which takes about 5 minutes on 12 cores. See [`tests/outside`](tests/outside) for how to use Rattle from your own Bazel module.

## Building without proofs

`rattle build --unproved` skips all proofs, which is the fastest way to iterate. Rattle makes no guarantees for these builds, and even safe code can corrupt memory.

```sh
bazel build --output_groups=code //library/{core,os,access,heap,global,alloc,std}
build/rattle build --unproved --crate-name bank --output build/bank \
    --library-crates core,os,access,heap,global,alloc,std \
    $(for c in core os access heap global alloc std; do echo $c=bazel-bin/library/$c/$c.rti; done) \
    bank=tests/first_programs/bank/src/main.rt,core,std
build/bank
```

## Building from source

Bootstrapping the compiler takes four to six hours on 12 cores with 32 GiB of memory. You will need [rustup](https://rustup.rs), network access, Bash 4.4 or later, the GNU command line tools (coreutils 8.31 or later), and the x86 model in `../x86-model`.

Run this block in Bash from `rattle/` and save the output for your [build record](bootstrap/README.md#record-a-baseline). The subshell clears three environment overrides for this build only. Check for directory overrides and direct binaries on your `PATH` before starting. The commands print the selected versions without enforcing the [pinned nightly](../antt/rust-toolchain.toml).

```bash
(
  set -euo pipefail
  unset RUSTUP_TOOLCHAIN RUSTC CARGO_BUILD_RUSTC
  cd ../antt
  rustup show active-toolchain
  rustc -vV
  cargo -vV
  rustup target add x86_64-unknown-linux-musl
  rustup target list --installed | grep -Fx x86_64-unknown-linux-musl
  cd ../rattle
  ./bootstrap.sh
)
```

This builds AnTT with Cargo, uses AnTT to build a first compiler, and then rebuilds the compiler with itself four times, checking that the last two builds match byte for byte. The result is in `build/rattle`. A healthy run can be silent for an hour, and it prints a harmless note that some functions aren't compiled. After editing the compiler or the logic, run `./bootstrap.sh build/rattle` to rebuild from your existing compiler in about 45 minutes.

## Testing

The tests run unverified programs, so we recommend running them in a sandbox. These take about 90 and 45 minutes on 12 cores, and you should allow 32 GiB of memory and 100 GB of disk.

```sh
bazel test --define checked=off //...              # tests, and proofs of the logic, library and examples
bazel test //compiler:proved //compiler:verdicts   # the compiler's own proofs
```

The `rattle` executable checks these proofs itself, and it is not verified since it links AnTT and musl. You can [recheck the backend's proofs](bootstrap/recheck/README.md) with AnTT alone.

If someone gave you a small program and its proof, you can [check what it does](bootstrap/recheck/DOWNLOADS.md) without building the compiler.

## Layout

| Folder | Contents |
|---|---|
| `compiler/` | The compiler, as ordinary Rattle crates |
| `library/` | `core`, `alloc`, `std` and the allocators, with their proofs |
| `logic/` | The semantics of MIR and the program logic, as AnTT libraries |
| `bootstrap/`, `reference/` | The backend and front end, written in AnTT, that bootstrap the compiler |
| `examples/` | Larger verified programs, such as [a compiler](examples/exprc/README.md), [zlib](examples/zlib/README.md), [a `sha256sum` that you can check](examples/sha256sum/README.md) and [a ray tracer](examples/ray_tracer/README.md), and small libraries for [SHA-256](examples/sha256/README.md), [versions](examples/versions/README.md) and [JSON strings](examples/json_strings/README.md) |
| `tests/` | Compiler tests, [smaller verified programs](tests/programs/README.md) and [broken programs to repair](tests/repairs/README.md) |
| `docs/` | The guide, the threat model, and references for [macros](docs/MACROS.md) and handwritten proofs |
| `tools/` | [The formatter](tools/format/README.md), [a tracer](tools/tracer/README.md) and other utilities |
| `bazel/`, `antt/` | Bazel rules and links to AnTT's libraries |
| `third_party/` | Ported code, and the licenses of the projects that Rattle builds on |

Each crate keeps its specifications in `specs/` and its proofs in `proofs/`. See [RELATED_WORK.md](RELATED_WORK.md) and [NOTICE](NOTICE) for the work that Rattle builds on.
