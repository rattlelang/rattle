# Result: breaking and repairing `max`

On 20 December 2026 we ran [the repair experiment](repair.md) on x86-64 Linux. **The proof checker accepted `max`, refused it with the comparison reversed, and accepted it again once repaired.** The promise and the proof stayed the same throughout.

| Version | Code | Build result |
|---|---|---|
| Original | `if x < y { y } else { x }` | Passed (exit 0) |
| Broken | `if x > y { y } else { x }` | **Refused** (exit 1) |
| Repaired | `if x < y { y } else { x }` | Passed (exit 0) |

## Why the broken version was refused

The checker stopped in the proof that `max` returns the larger value:

```
error: change the statement, or bring in a hypothesis that rules out the values shown — `grind_qf`: the goal does not follow.
  --> tests/programs/separate/a/proofs/Lib.antt:22:72
```

It also gave an example that breaks the promise. For `x = 1` and `y = 0` the larger value is 1, but the broken code returns 0:

```
at `larger known.args.x known.args.y` = `1`, `known.if-x-y.value` = `0`, `known.args.x` = `1`, …, `known.args.y` = `0`
```

This was the only error.

## What was held fixed

- **Inputs.** Only line 28 of `src/lib.rt` changed. The specification, proof and build file were identical in all three versions, and the repaired folder matched the original exactly.
- **Compiler.** All three builds used the compiler from [this Linux build](../../../bootstrap/records/2026-12-20-x86-64-linux.md). Its Git blob ID is `8b1568092d56143c0b09069dfec29d7a06315f00`.
- **Settings.** Source `4a2baade8e2a8d87479eac222285cfb88cc8144f` and Bazel 9.3.1. Each build started from fresh sources and an empty output folder, with saved proof results turned off.
- **Output.** The two accepted builds produced the same `a.typing` file, with SHA-256 `2b7406af8b22f87a781832883f4db3109ef00ab7b9a65854f89fdc880aacd543`.

The script itself ends with "inconclusive" (exit 3) by design, because a person has to read the error and confirm that the right proof failed. We did that review afterwards.

## What this doesn't show

- **An agent's skill.** The repair put the original line back. No agent had to find it.
- **A verified program.** The result covers the promise of one small library function, not a finished executable.
- **A correct checker or compiler.** The result depends on both, and on the rest of the [trusted base](../../../docs/THREAT_MODEL.md).

## Repeat it

Follow [the experiment's guide](repair.md) with a compiler built from the source commit above. The three builds took about three minutes each on 16 processors.
