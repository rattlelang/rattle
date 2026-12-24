# Automatic checks

These run on GitHub's free machines, in public. `main` accepts a change only when **`required`** and **`scope`** are green.

## What runs

| Workflow | When | What | Time |
|---|---|---|---|
| [Checks](../.github/workflows/checks.yml) | Every pull request, forks included | Builds AnTT and runs its quick tests, checks the [broken programs](../rattle/tests/repairs/README.md) and the bootstrap script with simulated builds, and tests these checks | About 13 minutes |
| | If AnTT or the course changes | The AnTT checks again on a Mac | 16 to 21 minutes, once GitHub has a Mac free |
| [Roadmap](../.github/workflows/roadmap.yml) | Every pull request | `scope`: the description names one goal and says how to check the change | Seconds |

A first pull request from a new contributor waits until a maintainer lets it run.

## What a green result means

- Every job that the change needed ran and passed. `required` fails if one failed, was cancelled or was skipped without a reason, and its summary gives the reasons.

## What it doesn't mean

- **Anything about the compiler.** No pull request builds it yet or runs its tests and proofs.
- **That all of AnTT's tests pass.** The Checks workflow runs a selection of them, some soundness regression tests among these, and the cache tests. `antt/devloop.sh` has the rest.
- **Anything about the processor model's own Lean proofs, `x86-model/x86-run`, `rattle/tests/outside` or a Mac compiler.** No job builds these.
- **That the checks weren't weakened.** A pull request runs its own copy of the workflow. If it changes `.github/`, the summary says so, and a reviewer has to read those files.

## If a check is red

- **`mac` was cancelled.** GitHub had no Mac within 15 minutes. Choose **Re-run failed jobs**.
- **Anything else.** The job's summary names each target without a good result. A flaky test counts as a failure.

Run the tests of these checks with `python3 .github/ci/test_ci.py`. It takes seconds and needs no compiler.

## Where the ideas come from

We read how others do this, and wrote our own. Choosing jobs by what changed, and one job that checks the plan, are from [rattle-foundation/rattle](https://github.com/rattle-foundation/rattle).
