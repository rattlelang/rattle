<!-- Copyright 2026 Rattle contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# sha256sum, with a promise that you can check

It prints the SHA-256 of its input, as the usual `sha256sum` does when you name no file:

```console
$ printf abc | ./sha256sum
ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  -
```

You can check that a downloaded copy keeps the promise below, without trusting whoever built it. [DOWNLOADS.md](../../bootstrap/recheck/DOWNLOADS.md) has the steps.

## The promise

For every input, however Linux cuts it up, of the calls that the program's `main` makes to Linux:

1. **It only reads its input and writes its output.** It opens no file, uses no network, and runs no other program.
2. **It writes nothing before the input has ended.**
3. **What it writes is the right line or the beginning of it**, at every moment. The right line is the SHA-256 of all the input in hexadecimal, two spaces, a `-` and a line end.
4. **If it exits with 0, the whole line was written.**
5. **If it exits with 1, it had to stop:** its last read or write failed, or the input has 2^61 bytes or more. The standard has no digest for such an input.
6. **It has no other exit status, and it never panics.**

So a wrong digest can't come out, not even after an error. Always look at the exit status: after a failed write, the line may be cut off.

A promise doesn't see the calls that set a program up before `main`, or those that map memory, start threads or wait on them. Before its first read, the program asks Linux about memory and limits and sets up signal handling.

**What it doesn't promise:** that it ends, how fast it is, or that it needs little memory. Linux may stop it at any time, and it may stop early by itself if it runs out of stack. The promise is about the calls that Linux has answered, so it says nothing of one that never returns. If you use the digest to compare files, you also rely on SHA-256 itself, which no proof here covers.

## How to read it in AnTT

The promise is in [`specs/Lib.antt`](specs/Lib.antt), about 100 lines. Start at the end, with `Always` and `Exits`, and look up what they name. You need this much of the language:

| It says | It means |
| --- | --- |
| `name : type`, and below it `name x = ...` | A definition |
| `f x y` | The function `f` of `x` and `y` |
| `a ≡ b` | A claim: `a` and `b` are the same |
| `A × B` | Both `A` and `B` hold |
| `A ⊎ B` | `A` or `B` holds |
| `(x : A) × B` | There is an `x` in `A` for which `B` holds |
| `[]`, `[ 1, 2 ]`, `x ∷ rest`, `a ++ b` | The empty list, a list, a list by its first item, and two lists after each other |
| `pos 5`, `negsuc 5` | The numbers 5 and -6. A negative answer from Linux is an error |
| `elim x [ a ↦ .. \| b ↦ .. ]` | The value for the case that `x` is |

An `Exchange` is one call to Linux with its answer. So `Always calls` is about all the calls so far, in order. A few names come from elsewhere:

- `is_transfer "read" 0 call`: it is a read from the standard input, of at least one byte.
- `bytes_in 0 calls`: all that those reads gave, one after the other. If a read asked for 4096 bytes and got 10, these are the 10. `bytes_out 1` is the same for writes. Both are in [the library](../../library/std/specs/System/Io.antt).
- `digest_of` is `sha256` in [`sha256/specs/Lib.antt`](sha256/specs/Lib.antt), which follows the standard, FIPS 180-4, section by section.

## Is that really SHA-256?

A proof can't tell you, so there are two things to look at:

- **The definition**, next to the standard. It takes about 150 lines.
- **Known digests.** [`sha256/specs/Examples.antt`](sha256/specs/Examples.antt) has the empty text and three examples from NIST. AnTT computes each digest from the definition and compares it. `verify.sh` checks this file each time.

## Test it

After the check, `python3 tests/compare.py ./sha256sum` runs it on 544 inputs and compares it with Python's `hashlib`. It also tries inputs and outputs that fail.
