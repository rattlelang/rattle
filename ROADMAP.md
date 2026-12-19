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

AnTT is the proof assistant used by Rattle. Running it on a Mac is useful even while the [full compiler bootstrap](rattle/README.md#building-from-source) requires x86-64 Linux. We’re evaluating [cache identity](https://github.com/anthropics/rattle/pull/83) and [portable tests](https://github.com/anthropics/rattle/pull/134) together. Native Apple Silicon code generation and end-to-end verification on Darwin would need a separate design.

## Later

- **Faster iteration.** Measure cold builds, edit-to-feedback time, proof time and peak memory. Require repeatable gains on two workloads with unchanged proof results.
- **Language design.** Explore embedding data with a checkable contract. A prototype must invalidate old results when an input changes.

## How work gets selected

Choose one active ID per pull request. State what changes for users and how someone else can check it. We apply the same test to original work and to [upstream proposals](https://github.com/anthropics/rattle/pulls). Linked proposals still need review.

We finish one maintainer-led change at a time. New goals, breaking changes, weaker guarantees and changes to trusted code need a design decision before implementation. If a proposal doesn’t fit, [open a discussion in an issue](https://github.com/rattlelang/rattle/issues/new?template=proposal.yml) before writing a patch.

[Contributing](CONTRIBUTING.md) · [Open pull requests](https://github.com/rattlelang/rattle/pulls) · [Known limitations](rattle/docs/THREAT_MODEL.md)
