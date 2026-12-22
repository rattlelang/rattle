# Contributing to Rattle

Open issues and pull requests against [rattlelang/rattle](https://github.com/rattlelang/rattle). This community fork accepts contributions to the language, compiler, libraries, AnTT, x86 model and documentation. Maintainers review changes on a best-effort basis.

## Where to start

- [Report a bug](https://github.com/rattlelang/rattle/issues/new?template=bug.yml) with the smallest example that shows the problem. Include the commit, host and target, command and observed output.
- [Propose a change](https://github.com/rattlelang/rattle/issues/new?template=proposal.yml) before substantial changes to syntax, semantics, proof rules or compatibility. Explain which programs benefit and what existing code might need to change.
- For a small fix, open a focused pull request directly. Look at [open issues](https://github.com/rattlelang/rattle/issues) first to avoid duplicate work.

Keep reports free of secrets and private code. Use trusted inputs and isolated builds. The [threat model](rattle/docs/THREAT_MODEL.md) describes limitations of the research toolchain.

## Scope and credit

Choose one active goal from the [roadmap](ROADMAP.md). Put its ID on a line by itself, for example `Roadmap: MAC`. Fill in the change and verification sections. The automated check confirms that these fields are present. Maintainers review whether the change advances that goal and whether the evidence supports it.

For an upstream patch, link the original PR and exact commit, name the author and explain any adaptations. Preserve authorship when importing commits. Reproduce the problem and rerun the same check against the proposed fix. A revision needs fresh review when its code changes.

## Preparing a change

Fork **rattlelang/rattle** and create a branch from its latest `main`. Select **rattlelang/rattle → main** as the base when opening your pull request. GitHub may otherwise suggest the original repository.

| Area | Start here | Evidence to include |
| --- | --- | --- |
| Language and compiler | [Build and test instructions](rattle/README.md) | A small reproducer and the relevant Bazel targets. |
| Standard library | [Language guide](rattle/docs/GUIDE.md) | The public contract, examples and a focused test or proof. |
| AnTT | [Checker setup](antt/README.md) | A small example showing what the checker accepts and rejects. |
| Processor model | [Model documentation](x86-model/README.md) | The affected behavior and a comparison or regression test. |
| Documentation | [Getting started](README.md#getting-started) | Check links and examples. Say which commands you ran. |

Keep unrelated formatting changes out of the diff. Preserve copyright, license and notice files. Check the [license](LICENSE) and any directory-specific terms for the files you change.

## Running AnTT checks

Use a draft while iterating. Marking a qualifying PR ready for review starts the Linux and macOS checks. Overlapping review runs on the same PR can cancel each other. Changes confined to `antt/README.md` and Markdown under `antt/docs/` skip the matrix. Changes to the primer programs still trigger it.

Check the current PR description against the roadmap before merging. Each scope check sees the description at the time of its event, and several edits can share a commit.

Run `bash tools/check-portability.sh` from `antt/` for a local check. Hosted jobs also test cache behavior. They can reuse Cargo downloads, but build the checker afresh. Before merging a qualifying change, confirm both platforms passed on the latest revision. A skipped job provides no test evidence.

## Reviewing proofs

Explain the property being checked and its assumptions. For a fix, include a case that fails before the change and passes after it when practical. For a new contract, show an incorrect implementation it rules out.

Call out changed preconditions, weaker guarantees, added axioms, foreign calls and any skipped checks. Separate test results, standalone AnTT proofs and full verified builds in the pull request. A successful unproved build provides no proof verdict. If hardware or build time prevented a check, say so.

## Tracking upstream

The [upstream check](https://github.com/rattlelang/rattle/actions/workflows/upstream.yml) compares the tip of [anthropics/rattle](https://github.com/anthropics/rattle) with the last reviewed commit each Monday and on manual request. It runs read-only and never merges or executes upstream code. A change requests review through a failed check with a comparison link. A failed API request is reported separately in the run log.

1. Inspect the linked changes and [compare the branches](https://github.com/rattlelang/rattle/compare/main...anthropics:main). If upstream rewrote history, inspect both histories before proceeding.
2. Open a pull request against this fork. Bring in compatible changes on a branch, explain any adaptations and record any changes intentionally left out.
3. Test the affected areas. Update `REVIEWED_SHA` in [the workflow](.github/workflows/upstream.yml) to the full upstream commit reviewed in that pull request, even if all changes were deferred.
4. After merge, run the check again. Independent work continues on this fork’s `main`.

GitHub can pause scheduled workflows on inactive public repositories. The manual run and the branch comparison remain available to maintainers.
