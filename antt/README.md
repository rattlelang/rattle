# AnTT

This directory contains the AnTT research preview in the [community-maintained Rattle fork](../README.md). We welcome [contributions](../CONTRIBUTING.md) here. [Anthropic’s original release](https://github.com/anthropics/rattle/tree/main/antt) is unmaintained.

Copyright 2026 Anthropic PBC

AnTT[^1] is a proof assistant implementing predicative [Cartesian cubical type theory](https://www.cambridge.org/core/journals/mathematical-structures-in-computer-science/article/syntax-and-models-of-cartesian-cubical-type-theory/01B9E98DF997F0861E4BA13A34B72A7D). It is most directly inspired by (Cubical) [Agda](https://agda.readthedocs.io/en/latest/getting-started/what-is-agda.html) and [cooltt](https://github.com/RedPRL/cooltt). We use AnTT for the contract and proof layers of [Rattle](../rattle/README.md), our verified Rust-like systems programming language.

AnTT is designed for large-scale verification projects consisting primarily of agent-authored code. This is reflected, e.g., in the design of the implicit and instance solvers, where we favor more predictable algorithms at the cost that the user must sometimes provide additional annotations.[^2]

Features:
- **Expressive types**: AnTT supports indexed and higher inductive types and univalence with computational content. Classical axioms, such as LEM, can be opted into on a project-by-project basis.
- **Good properties**: By design, typing and definitional equality are stable under substitution and conversion. Tactics (such as `rw`, `simp`, or AnTT's linear arithmetic solver, `omega`) implement checking or synthesis rules in the sense of a bidirectional type checker. Tactics can depend on the expected type and the context, but, importantly, unlike in Lean, there is no mutable goal state. Opacity/reducibility is handled via [the _controlled unfolding_ of Gratzer et al.](https://doi.org/10.1017/S0960129525100327), which is more flexible than Lean's `opaque` declarations or Lean modules and not ad hoc like Lean's `@[irreducible]`, which is merely an elaborator hint.
- **Scale**: Type checking is parallel and cached at the declaration level, taking into account whether or not callees were unfolded. Definitions are opaque by default, so that they are not unexpectedly unfolded in such a way as to inhibit caching. On a cold run, AnTT checks [a translation of nearly all of Mathlib](mathlib/README.md) in about six minutes on 16 cores (preliminary).
- **A small kernel**: Unlike (Cubical) Agda, but like many other proof assistants, AnTT features a minimal kernel that rechecks each term produced by its elaborator.
- **Embedding**: AnTT is packaged as a Rust library. A host can add its own modules, syntax, or tactics as plugins or call out to AnTT components such as the parser, elaborator, or kernel. NB: hosts should build AnTT with `overflow-checks = true` so that wrapping arithmetic does not yield proofs of `⊥`.

## Example

Below we show the AnTT code for the type of unordered, finite collections of naturals[^3] and a function summing over such collections:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/example-dark.svg">
  <img src="docs/images/example-light.svg" alt="AnTT code defining the higher inductive type `Bag` and `sum : Bag → ℕ`">
</picture>

<details>
<summary>Copy as text</summary>

```
from std.Nat use add_left_comm, zero, ℕ, ◌+◌
from std.Path use refl, ◌≡◌

infixr 5 ◌∷◌
data Bag : Type 0 where
  [] : Bag
  ◌∷◌ : ℕ → Bag → Bag
  -- A path constructor establishing that `Bag` is unordered
  swap : (x y : ℕ) (xs : Bag) → x ∷ y ∷ xs ≡ y ∷ x ∷ xs

sum : Bag → ℕ
sum [] = zero
sum (x ∷ xs) = x + sum xs
-- Goal               : sum (x ∷ y ∷ xs) ≡ sum (y ∷ x ∷ xs)
-- Goal (normal form) : x + (y + sum xs) ≡ y + (x + sum xs)
-- add_left_comm      : (n m k : ℕ) → n + (m + k) ≡ m + (n + k)
sum (swap x y xs i) = add_left_comm x y (sum xs) i

total : sum (7 ∷ 8 ∷ 9 ∷ []) ≡ 24
-- `sum` is opaque to the normalizer unless we ask to unfold it
unfolding sum
total = refl
```

</details>

## Getting started

You will need [rustup](https://rustup.rs/), which fetches the Rust 1.99 nightly[^4] pinned in `rust-toolchain.toml`, and a C compiler, which is used to build `mimalloc`. We have only extensively tested AnTT on x86-64 Linux and can't vouch for compilation on other targets. The build takes about 15 minutes and 9 GiB of memory.

```sh
cargo build --release -p antt -p antt-core
```

Start with [the primer](docs/primer.md). See [the index](docs/README.md) for the rest of the documentation. [The standard library](lib/README.md) is in `lib/`, `editors/` has grammars for AnTT, and `antt lsp` provides a language server. Files ported from other projects are under `third_party/` and symlinked into the correct locations, so copy folders such as `lib/` with `cp -rL`.

### The same bytes from two folders on macOS

A plain release build holds the time it was made, and an ID that depends on the folder. [`tools/repro/build.sh`](tools/repro/build.sh) builds without both, in `target/repro/release`. [`tools/repro/check.sh`](tools/repro/check.sh) builds two copies of `antt` that way and compares the programs, which takes two full builds:

```sh
tools/repro/check.sh /tmp/antt-repro          # exit 0: the same
tools/repro/check.sh --plain /tmp/antt-plain  # without the two settings: exit 1, they differ
```

This is about one Mac, with one Rust, Xcode and `CARGO_HOME`. It doesn't cover two Macs: the programs hold the path of `CARGO_HOME`, which has the user's name by default, and the versions of Apple's SDK and linker.

### Reading proof reports on Linux and Apple Silicon

Run this quick check from the `antt` directory. It uses the [primer](docs/primer.md), bypasses the cache and needs no Rattle compiler.

```sh
cargo test --locked -p antt --test antt_report -- primer_report_verdicts --exact
```

| Input to `antt report --no-cache` from `docs/primer` | Exit | Verdict | What an agent should do |
| --- | --- | --- | --- |
| `src/Toy.antt` | 0 | `accepted` | Check the target and trust record before reporting success. |
| `src/Holes.antt` | 1 | `rejected:user` | Inspect the three open goals. |
| `--allow-holes src/Holes.antt` | 0 | `accepted:with-holes` | Surface the three assumptions and keep the task open. |
| `--step-limit 1 src/Toy.antt` | 3 | `step-limit` | Report an inconclusive check. |

Read `verdict`, `holes.goals` and `trust` together. Even a stopped check can have `trust.clean` set to true. A missing or malformed report gives no usable verdict. This checks AnTT source files only. It says nothing about a compiled Rattle executable.

### Run the portability checks

From the repository root on Apple Silicon or x86-64 Linux, use the Rust and C toolchains described [above](#getting-started). Cargo builds the test binaries on the first run. A Rattle bootstrap is unnecessary.

```sh
bash antt/tools/check-portability.sh
```

The [automatic checks](../docs/ci.md) run the same tests on Linux, and on a Mac when AnTT changes. The command fails if Cargo fails or any named test fails to report a pass, including a renamed or ignored test.

- The primer checks the four verdicts above.
- Both platforms compare normalized JSON reports against the same [checked-in fixtures](fixtures/surface) and check the exit code for each verdict. Of the 62 current cases, 57 expect a user error and exit 1. The other five exit 0. Three are accepted outright, one relies on an axiom and one admits holes under `--allow-holes`. [Normalization](crates/antt/tests/report.rs) leaves out build IDs, timings, step counts and other variable details. The script unsets `ANTT_BLESS_REPORT_GOLDENS` to avoid updating the expected reports during a check.
- Four tests cover paths containing colons, a missing records directory, failing values in a proof report and a language server that cannot write its log.
- Two tests exercise imports on case-insensitive filesystems and invalid filenames. A third checks that a session doesn't open where the parts of an earlier run can't be moved away. To shorten compilation, the script builds `antt-elab` without optimization only for these three tests.
- Regression tests for rows of the [soundness record](docs/soundness-record.md): one command-line test of unreadable module texts, and five whole test files of `antt-elab` on operator fixities and unreadable module paths.

Three other tests of streams that cannot be written are left out. Two of them open `/dev/full`, which macOS lacks. This selection leaves cache reuse and invalidation open; the next section checks those. It does not build the Rattle compiler or establish native macOS support.

### Check what a second build reuses

Run these checks from `antt/` with Python 3 and trusted local binaries. The [comparison](tools/check-cache.py) copies the [incremental checking fixture](fixtures/surface/libraries/incr/src/Top.antt) and gives every run in one comparison the same temporary cache. It leaves your usual cache alone.

On x86-64 Linux, link the same sources twice with different ELF symbol hash tables. Use the same Cargo profile and target directory for both links. With the default target directory, run the following in Bash.

```sh
(
  set -eu
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  for style in gnu both; do
    cargo rustc --locked -j 2 -p antt --bin antt -- -C link-arg="-Wl,--hash-style=$style"
    cp target/debug/antt "$work/antt-$style"
  done
  python3 tools/check-cache.py "$work/antt-gnu" "$work/antt-both"
)
```

The first build should check `p` and its imports from scratch. A copy of that binary should reuse the results and disclose that trust. The second build must check everything again before it can reuse its own results. Its final `--no-cache` run must check everything afresh. Passing the same binary twice must fail. If the linker cannot produce distinct build IDs, the experiment cannot establish invalidation.

On Apple Silicon, the build ID is the Mach-O `LC_UUID`. Apple's linker derives it from the output, so relinking unchanged sources keeps it. Touch the binary's source so that each pass links again, and ask for a random one each time.

```sh
(
  set -eu
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  for n in 1 2; do
    touch crates/antt/src/main.rs
    cargo rustc --locked -j 2 -p antt --bin antt -- -C link-arg=-Wl,-random_uuid
    cp target/debug/antt "$work/antt-$n"
  done
  python3 tools/check-cache.py "$work/antt-1" "$work/antt-2"
)
```

Pass the flag after `--` as shown. `RUSTFLAGS` would also change the source stamp, and the comparison would stop at the second build. Run `python3 tools/test-check-cache.py` for the synthetic controls without building AnTT.

## Trusted base

This repository contains a fast AnTT kernel and a slow AnTT kernel, the latter of which was verified via [Aeneas](https://github.com/AeneasVerif/aeneas)[^5] (an interesting project would be to bootstrap, writing the fast AnTT kernel in Rattle). `antt check` trusts the fast kernel, the serializer and other code that pass terms to it, any cache from previous runs, any enabled native extensions, the third-party crates `libc`, `num-bigint`, and `mimalloc`, and the Rust toolchain. It also trusts that the elaborator and any plugins transform your source into the intended statement. As a final check for an important theorem, you can recheck it with a fresh cache and the slow kernel:

```sh
export ANTT_CACHE_DIR=$(mktemp -d)
antt check src
antt-core --show NAME $ANTT_CACHE_DIR
```

Here `NAME` is the fully qualified name of a definition, such as `std.Nat.add_comm`. `antt-core` rechecks the core terms that `antt check` wrote, using the slow kernel by default, and prints the elaborated form of the transitive closure of `NAME`'s type, so that you can check it against the intended statement. Note that:
- `antt-core` does not read the project file, so any native extensions and axioms that the project uses must be passed to it via `--allow-native-ext` and `--allow-axioms`. See [the reference](docs/core-checker.md).
- The slow kernel runs on Linux alone. On a Mac, `antt-core` stops and asks for `--kernel new`. That runs the fast kernel again, so it is not the slow-kernel check.
- We intentionally do not pass `--interfaces` or `--recheck-links` to `antt` above, since doing so pulls in so-called interface files (as used by Rattle's Bazel integration) that act as another sort of cache.

See [the overview](docs/overview.md) for a more detailed description of the trusted base and a comparison with other proof assistants.

[^1]: Pronounced "ant".
[^2]: That said, AnTT does support interactive editing via holes, as one would expect from Agda.
[^3]: For simplicity, `Bag` is not set-truncated here, so it is not quite the type of finite multisets one would expect.
[^4]: Stable would probably work too, since we don't use any nightly features, but we tested AnTT on nightly.
[^5]: For the slow kernel, we have proven that the axiom-free definitions that its rules accept, as translated to Lean, have a model, so that they include no proof of false. The proof does not cover the code around those rules. See [this page](docs/kernel/proved.md) for an exact statement. We have not published the proof itself.
