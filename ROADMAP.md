# Rattle roadmap

We want people and coding agents to write fast systems software and show exactly which promises the code keeps. Our first milestone is a repair that another developer can reproduce with the contract held fixed.

## Active work

| ID | What we want to make possible | How we’ll know it works |
| --- | --- | --- |
| `AGENT` | An agent can tell why a check failed and repair the implementation. | Reproduce a failure, repair and successful check with the same specification, proof inputs and settings. Report scope and assumptions separately from compilation. |
| `MAC` | Developers on Apple Silicon can run AnTT locally and rely on its reports. | Build from a clean checkout. Compare accepted and rejected examples with Linux. Check cache reuse, invalidation after a rebuild and uncached runs. Keep Linux coverage intact. |
| `BASE` | A contributor can reproduce the Linux build and catch regressions. | Record the toolchain and commands on x86-64 Linux with AVX2. Compare bootstrap stages 4 and 5, run compiler tests and report proof checks separately. |

### The first repair

Start with [maximum](rattle/tests/programs/separate/a/src/lib.rt), its [specification](rattle/tests/programs/separate/a/specs/Lib.antt) and its [proof](rattle/tests/programs/separate/a/proofs/Lib.antt). Reverse the comparison so that the function returns 2 for inputs 2 and 7. Show which proof obligation fails. Repair only the function body and replay the check from a clean checkout.

Tools must distinguish a verified result, a conditional result, a failed obligation, an unchecked build and an inconclusive run. A timeout, a missing report or an accepted proof with holes must never appear as an unconditional success.

### Where macOS stands

You can [run eight standalone AnTT checks](antt/README.md#run-the-portability-checks) on Apple Silicon and x86-64 Linux. Both platforms compare normalized reports and exit codes against the same examples. The other checks cover the primer, command-line diagnostics, filesystem differences and language server logging.

In the [cache comparison](antt/README.md#check-what-a-second-build-reuses) on x86-64 Linux, a copy of the first AnTT binary reused its results for `incr.Top` and its imports. Relinking unchanged sources with a different build ID forced a fresh check. The next run reused those results, and `--no-cache` checked everything afresh.

On Apple Silicon, every run checked from scratch. Cache reuse and invalidation remain untested there. Before relying on a proposed [cache identity](https://github.com/anthropics/rattle/pull/83), repeat the comparison on macOS and pass the three stream tests that still need a working cache.

The [full Rattle bootstrap](rattle/README.md#building-from-source) still requires x86-64 Linux. Native Apple Silicon code generation and end-to-end verification on Darwin need a separate design.

## Later

- **Faster iteration.** Measure cold builds, edit-to-feedback time, proof time and peak memory. Require repeatable gains on two workloads with unchanged proof results.
- **Language design.** Explore embedding data with a checkable contract. A prototype must invalidate old results when an input changes.

### From Rust to Rattle

After the first repair, we want to see how much of a real Rust project an agent can port while keeping its behavior and making its guarantees explicit. These are candidates for future work.

1. **Rust porting tools.** Start with one small Rust library. Have an agent identify unsupported features and dependencies, port one function and run the same tests against both versions. Show which contracts Rattle proved and which still need work.
2. **JSON parsing.** Support JSON arrays of integers from 0 to 255. Prove that serializing a byte array and parsing it again returns the original bytes. Test that `[0,255]` succeeds and that `[256]` and `[1]x` fail.
3. **TLS integration with [Rustls](https://github.com/rustls/rustls).** Model a client that sends application data only after Rustls reports a successful, authenticated handshake. Prove that rule for the client and test that a rejected certificate stops the request. List the [foreign-code assumptions](rattle/docs/THREAT_MODEL.md#with-foreign-code). The proof would cover the client’s decision to send and leave certificate validation and cryptography to Rustls and its providers.

## How work gets selected

Choose one active ID per pull request. State what changes for users and how someone else can check it. We apply the same test to original work and to [upstream proposals](https://github.com/anthropics/rattle/pulls). Linked proposals still need review.

We keep at most one maintainer pull request open per active goal, up to three in total. Independent work can proceed in parallel. We merge one change at a time and recheck the others against the updated branch. New goals, breaking changes, weaker guarantees and changes to trusted code need a design decision before implementation. If a proposal doesn’t fit, [open a discussion in an issue](https://github.com/rattlelang/rattle/issues/new?template=proposal.yml) before writing a patch.

[Contributing](CONTRIBUTING.md) · [Open pull requests](https://github.com/rattlelang/rattle/pulls) · [Known limitations](rattle/docs/THREAT_MODEL.md)
