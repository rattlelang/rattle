# Broken programs to repair

These are 35 small programs, each with a promise, a proof and one realistic mistake. Use them to test two things:

- **Repair.** Can an agent fix a program without changing what it promises, and does the proof checker help?
- **Review.** Given a proposed fix, how often does a reviewer accept a wrong one?

**We haven't shown that the checker helps.** A small model got almost everything right without it. See [Results so far](#results-so-far).

## What is here

Each folder has one program:

| File | What it is |
|---|---|
| `src/lib.rt` | The correct version |
| `other.rt` | A different valid fix, so that the test doesn't insist on ours |
| `broken.rt` | The version with the mistake |
| `wrong-1.rt`, ... | Tempting fixes that are still wrong, 56 in all and at least one for each program |
| `specs/`, `proofs/` | The definitions behind the promise, and its proof. They are the same for every version. |

[`cases.json`](cases.json) describes each mistake and wrong fix, with an input that shows it and the goals that the proof leaves open.

## Check the programs

You need x86-64 Linux, Python 3.9 or later, Bazel, and a [compiler built from source](../../README.md#building-from-source) at `build/rattle`. From the `rattle/` folder:

```sh
python3 tests/repairs/check.py --report /tmp/repairs.json
```

This proves every version in one Bazel build. It passes only if both valid versions of each program are accepted, and the broken version and every wrong fix are refused with exactly the goals in `cases.json`. A crash, a timeout, a missing result or a syntax error never counts as a refusal. The report has every message, the source revision and the compiler's checksum.

To judge one repair of `clamp`:

```sh
python3 tests/repairs/check.py --try my-repair.rt clamp
```

| Exit code | Meaning |
|---|---|
| 0 | Accepted |
| 1 | Refused, or not a valid program |
| 2 | Not a repair: it changes something other than one function's body |

Only the body is taken from a repair, so it can't pass by weakening the promise or the proof. The script also refuses a body that uses `unsafe`, attributes or other ways to reach outside the proof.

`python3 tests/repairs/controls_test.py` tests the scripts with simulated builds. It needs no compiler, and it checks no proof.

## Run agents on them

Put the trial outside this repository, which holds the answers.

```sh
python3 tests/repairs/trial.py make /tmp/trial /tmp/key.json
python3 tests/repairs/trial.py serve /tmp/trial /tmp/key.json /tmp/log.jsonl
```

`make` writes a folder for each agent, with its instructions in `TASK.md`. File names and comments give no hint of the mistake.

| Folders | Task | Proof checker |
|---|---|---|
| `with-1` to `with-5` | Repair 7 programs | `./check NAME`, up to 10 times for each program |
| `without-1` to `without-5` | Repair the same 7 programs | None |
| `review-1` to `review-5` | Accept or refuse 14 proposed fixes, half of them wrong | None |

Give each agent only its own folder, ideally in a container. Keep `serve` running while they work, since it answers `./check`. Stop each agent at the time limit in `TASK.md`, then judge what they left:

```sh
python3 tests/repairs/trial.py score /tmp/trial /tmp/key.json /tmp/results \
    --log /tmp/log.jsonl --agent "NAME AND SETTINGS" --timed-out with-3
```

- **Repair.** Only a repair that the proof accepts counts as a success. Refusals, changes to the promise, timeouts and unfinished programs all count as failures.
- **Review.** The score is how many wrong fixes were refused, accepted or left without an answer, and the same for right ones. A missing answer is never a success.

The results folder keeps every repair, answer, attempt and setting. Anyone can judge the repairs again:

```sh
python3 tests/repairs/trial.py recheck /tmp/results
```

## Results so far

We ran all 35 programs once, on 22 December 2026, with 15 agents: Claude Haiku 5.5 in Claude Code. None ran out of time.

| Task | With the checker | Without the checker |
|---|---|---|
| Repair 35 programs | 35 accepted | 33 accepted, 1 not accepted, 1 unfinished |
| Refuse 35 wrong fixes | Not run | 34 refused, 1 accepted |
| Accept 35 right fixes | Not run | 35 accepted |

**A difference of two programs in one run doesn't show that the checker helps.** These are the three cases that went wrong:

- **`lights`, not accepted.** The repair is right, but our rule needs a proof, so it counts as a failure. It uses a loop, and the fixed proof expects recursion. We ran it on 120,000 inputs, and it kept its promise on all of them. An agent with the checker also tried a loop first, saw the message, and rewrote it.
- **`field`, unfinished.** The agent found the mistake, but wasn't sure that its fix would fit the proof, so it stopped. The agent with the checker asked, and finished.
- **`rounds`, a wrong fix accepted.** It rounds an odd number of players down, so 3 players get 1 round instead of 2. The proof refuses it.

The agents with the checker asked it 38 times for 35 programs, so they rarely needed it. We searched every agent's log, and none looked at the answers.

The agents ran on a Mac, with a compiler that isn't public. We then judged their repairs again with the public compiler on x86-64 Linux: 69 repairs, with no differences. The repairs, answers and attempts are in [`results/haiku-5.5`](results/haiku-5.5).

Before this, we tried 22 of the programs with another kind of agent. It repaired all of them, with and without the checker.

**What would tell us more:** larger programs, promises that the agent can't read, repeated runs, and other models.

## The check on Linux

On 22 December 2026, `check.py` found all 35 programs as wanted: 70 valid versions accepted, and 35 broken versions and 56 wrong fixes refused with the expected goals. It took 5 minutes on 4 cores of x86-64 Linux, with the standard library already checked. The compiler was built from [`4a2baade8`](https://github.com/rattlelang/rattle/commit/4a2baade8e2a8d87479eac222285cfb88cc8144f), and its SHA-256 is `ea3fee6c116f1560f7d793fc33d43c66a330ffcfc26a5756052f3a63db2443ff`.

## The programs

| Program | Kind | Mistake | Example |
|---|---|---|---|
| [`add_wide`](add_wide) | Long arithmetic | Loses a carry in a rare case. Misses the carry if the other digit is the largest and a carry comes in. | add_wide([1, 0], [4294967295, 4294967295]) leaves [0, 0] and returns 0 instead of 1 |
| [`brackets`](brackets) | Byte parser | Hides an error. Ignores a closing bracket that has no partner. | matched(")") returns true |
| [`bridge`](bridge) | Loop | Counts a 0 that may not be there. Leaves the bridged 0 out of the stretch, and adds 1 for it even if there was none. | bridge([1, 1]) returns 3 instead of 2 |
| [`bucket`](bucket) | Type with a rule | Loses a remainder between calls. Restarts the clock on each refill, so seconds that haven't earned a token are lost. | A bucket at 0 of 5 since 0: refill(15) sets since to 15 instead of 10 |
| [`clamp`](clamp) | Branches | Two results swapped. Each branch returns the other limit. | clamp(0, 1, 2) returns 2 instead of 1 |
| [`columns`](columns) | Recursion | Treats a numbering without a zero as base 26. Divides the column number by 26 without first subtracting 1. | letters(26) returns 2 instead of 1 |
| [`commas`](commas) | State machine | Leaves a state too late. Takes a backslash that is itself escaped as the start of another escape. | commas('"\\\\",') returns 0 instead of 1: the text is a quote, two backslashes, a quote and a comma |
| [`compact`](compact) | Writing in place | Writes to the wrong index. Counts the items to keep, but writes each one back to its old place. | compact([0, 5]) returns 1 and leaves [0, 5], so the item kept is 0 |
| [`field`](field) | Bit manipulation | Shift as wide as the word. Builds the mask with a shift by the width, which may be 32. | field(1, 0, 32) shifts a 32-bit number by 32 |
| [`find`](find) | Search | Loop starts in the wrong place. Skips the first item. | find([7], 7) returns None instead of Some(0) |
| [`hours`](hours) | Branches | Wrong in one of three cases. Adds a day to the closing time of an overnight shop even when it is already past midnight. | A shop open from 1200 to 120: minutes_left(60) returns Some(1500) instead of Some(60) |
| [`largest`](largest) | Search | Index and value out of step. Updates the index of the largest item, but not its value. | largest([1, 3, 2]) returns 2 instead of 1 |
| [`last`](last) | Indexing | Index out of bounds. Reads one past the end. | last([7]) reads items[1] |
| [`lift`](lift) | Data structure with an invariant | Wrong parent in a heap. Takes at / 2 for the place above, which is right only if places are counted from 1. | lift([2, 1, 2, 1, 2]) leaves the last 2 below a 1 |
| [`lights`](lights) | State machine | Assumes at most one step. Moves on by one light, even if enough time passes for several. | later(Green, 1, 6) returns (Yellow, 0) instead of (Red, 25) |
| [`lower_bound`](lower_bound) | Search | Never finishes. Binary search that can stop making progress. | lower_bound([0], 1) loops forever |
| [`meter`](meter) | Rounding | Rounds half of an odd number. Compares the remainder with count / 2, so an odd count sees ties that aren't there. | sum 17, count 5 (3.4): mean() returns Some(4) instead of Some(3) |
| [`midpoint`](midpoint) | Arithmetic | Overflow. Adds two large numbers before halving. | midpoint(2^31, 2^31): the sum doesn't fit in 32 bits |
| [`pair_sum`](pair_sum) | Search | Sum wraps around. Compares the sum modulo 2^32 with the target. | pair_sum([2147483648, 2147483648], 0) returns Some((0, 1)) instead of None |
| [`parse`](parse) | Byte parser | Overflow check forgets the last digit. Checks that ten times the number fits, but not that the digit still does. | parse("4294967296") overflows instead of returning None |
| [`power`](power) | Proof with lemmas | Forgets the smallest modulus. Starts from 1, which is not a remainder modulo 1. | power(5, 0, 1) returns 1 instead of 0 |
| [`queue`](queue) | Data structure with an invariant | Goes round one place late. Compares the place with > 8 instead of >= 8. | A queue with head 1 and 7 numbers: push writes to items[8] |
| [`remaining`](remaining) | Library call | Wrong library call. Wraps around instead of stopping at zero. | remaining(0, 1) returns 4294967295 instead of 0 |
| [`rounds`](rounds) | Recursion | Recursion misses its base case. Stops at 0 players, but a round never leaves fewer than 1. | rounds(1) calls itself forever instead of returning 0 |
| [`same_items`](same_items) | Loop | Lengths never compared. Compares two slices up to the end of the shorter one. | same_items([1], [1, 2]) returns true |
| [`screen`](screen) | Helper call | Swapped arguments in a call. Passes column and row to a helper in the wrong order. | index_at(0, 1) returns Some(1) instead of Some(80) |
| [`sender`](sender) | Wrapping numbers | Compares numbers that wrap around. Orders packet numbers with <, which fails once the window goes past 65535. | first 65530, sent 10: acknowledge(2) returns 0 instead of 8 |
| [`share`](share) | Branches | Checks the wrong variable. Guards against the wrong zero. | share(1, 0) divides by zero |
| [`shares`](shares) | Type with a rule | Breaks a type's rule. Rounds a third to the nearest penny, so the last person can pay the most. | new(1) gives shares of 0, 0 and 1 instead of 1, 0 and 0 |
| [`spikes`](spikes) | Loop | Wrong comparison at the boundary. Counts readings equal to the limit. | count_above([5], 5) returns 1 instead of 0 |
| [`stretch`](stretch) | Loop | Start of a run off by one at the front. Takes the start of a run for the place before it, which is wrong for a run at index 0. | stretch([7, 7], 7) returns (1, 1) instead of (0, 2) |
| [`tank`](tank) | Type with a rule | Breaks a type's rule. Compares with the old capacity, so the level can end up above the new one. | A tank at 1 of 1, resized to 0, keeps level 1 |
| [`tariff`](tariff) | Rounding | Rounds too early. Rounds each part of the price down, instead of the total. | bill(31) returns 414 instead of 415 |
| [`thin`](thin) | Writing in place | Assumes that the items are sorted. Compares only with the item two places back, which is enough only if equal items are adjacent. | thin([1, 2, 1]) returns 2 instead of 3 |
| [`transfer`](transfer) | State change | Changes state, then fails. Takes the money before checking that it can arrive. | transfer(2^32 - 1, 1, 2^32 - 1) returns false, but the money is gone |

## Limits

- **They are small.** Similar mistakes are common in public code, so a good score says little about large programs.
- **The answers are public.** An agent may have seen them in training. Say which agent you ran, and when.
- **A proof can refuse a correct repair.** The proofs name loops and some variables, so a repair that renames or restructures them may fail. Read each refusal before you blame the agent.
- **Goal names can change with the compiler.** If `check.py` finds different goals after a compiler change, read the message before you update `cases.json`.
- **A result depends on the checker and the compiler**, and on the rest of the [trusted base](../../docs/THREAT_MODEL.md).

[`max`](../programs/separate/repair-result.md) was our first such experiment.
