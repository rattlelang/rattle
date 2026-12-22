# Reproducing a failed proof for `max`

The [implementation](a/src/lib.rt) returns the larger of two bytes. Change `x < y` to `x > y` and it returns 2 for inputs 2 and 7. The [specification](a/specs/Lib.antt) still requires 7. The [proof](a/proofs/Lib.antt) must establish that the return value satisfies this contract in both branches.

See [our result from 20 December 2026](repair-result.md), or repeat the experiment yourself.

## Check the inputs

From the repository’s `rattle/` directory, use a fresh output path.

```sh
work=$(mktemp -d)
bash tests/programs/separate/repair.sh --prepare-only "$work/inputs"
diff -u "$work/inputs/original/src/lib.rt" "$work/inputs/broken/src/lib.rt"
diff -r "$work/inputs/original" "$work/inputs/repaired"
```

The script pins the Git tree of the four fixture files and refuses local edits. The first diff should show only the reversed comparison and exit 1. The second should be empty and exit 0. Run `bash tests/programs/separate/repair_test.sh` to exercise the controls with simulated builds. Neither command checks a proof.

## Collect proof evidence on Linux

Use a clean, trusted checkout with [Bazel and a bootstrapped compiler](../../../README.md#building-from-source) at `build/rattle`. Run the experiment in an isolated environment on x86-64 Linux with AVX2.

```sh
bash tests/programs/separate/repair.sh "$work/run"
```

The target is `//tests/programs/separate/a:a`. Its [default build](../../../bazel/rules.bzl#L216-L226) includes [proof checks](../../../bazel/proofs.bzl#L261-L277). The flag [`--define checked=off`](../../../bazel/checked.bzl) disables reuse of release proof results. Asking for code alone would skip the checks.

The script builds each stage from a fresh archive of the recorded revision, using a separate Bazel output directory each time. Budget for three cold builds. It stops early if a required input or output is missing or a status is unexpected.

Inspect `status`, `original.log`, `broken.log` and `repaired.log` in the run directory. The experiment reports an inconclusive result (exit 3) even for statuses 0, 1 and 0. A failing build alone cannot identify which obligation failed.

1. Confirm the original and repaired builds checked the crate’s proofs with the same compiler, flags, specification and proof inputs.
2. Locate the broken build’s diagnostic for the `returns` obligation of `max`. Record the actual diagnostic and source location. A syntax error, missing dependency or timeout leaves the experiment inconclusive.
3. Keep `revision`, `compiler.blob` (the compiler’s Git blob ID), `bazel.version`, the logs and both `.typing` outputs together. Missing evidence or skipped proof steps leave the milestone open. This experiment covers a library contract. It makes no claim about a deployed executable.
