# ARM64 carries out the baseline's small machine

The baseline code generator is proved against a small machine (`compiler/backend/x86/assembler/specs/Machine.antt`), and x86-64 is proved to do what that machine says. Here is the start of the same for ARM64: a model of the processor, and a proof that the words our encoder gives do what the small machine says, one instruction at a time.

The idea of proving that ARM64 follows this machine, so that the generator's proof can carry over, was used before by another public port, [roscopeco/rattle](https://github.com/roscopeco/rattle). The model, the statement and the proofs here are our own, written without reading its files.

## What is proved

`Proofs/Covered.antt` has `executes : (i : Instruction) → Executes i`. If the words of `lower i` are at the program counter, the registers show a state of the small machine, and that machine can execute `i` within its rights, then the processor can take one step or more, each without a fault and within the same rights. It then shows the state that the small machine reaches, with the same memory. `Proofs/Unique.antt` says that no run of as many steps ends elsewhere. `Proofs/Encodes.antt` says that every instruction that `lower` gives has a word.

`lower` takes these so far, and gives nothing for the rest, of which `executes` therefore says nothing:

- `Mov`, `MovAbs`, `Lea`, `LeaWide`, `Load` and `Store` of every width, `ZeroExtend`, `SignExtend`, `LoadAddress`
- `Add`, `Sub`, `Cmp`, `Adc`, `Sbb`, `And`, `Or`, `Xor` and `Imul`, with a register, memory or a constant
- `Mul`, `Div` with any dividend that the small machine allows, `Idiv`, `Cqo`, `Bits`, `Rorx`, and shifts by `cl` or a constant
- `Jump`, `JumpIf`, `Set` and `Cmov`, but for the two parity conditions
- `Call`, `CallIndirect`, `JumpIndirect`, `Ret`, `Pause`
- `Ud2` and `Syscall`, which become two different `brk`. There is nothing to prove of them, since the small machine can't execute them

Floats, the 32-byte register and the parity conditions are missing. Jumps reach 128 MB.

ARM64 divides 64 bits by 64 and no more. So `Div` takes one word for it where `rdx` is 0, and otherwise a loop of 64 rounds, one for each bit. `Proofs/Division.antt` has its invariant.

`Proofs/Atomics.antt` has `executes_atomic : (i : Instruction) → ExecutesAtomic i`, for the words of `lower_atomic i`: loads, stores, and the locked swap, add, and compare and swap. One step makes the whole access, if its address is a multiple of its size, which upstream's `Allows` promises. The steps before and after it leave memory alone, whatever it holds by then, so other threads may change it in between.

## What is trusted

`State`, `Arithmetic`, `Execute` and `Processor`, which say what the processor does, and `decode`, our encoder's specification of what a word means. So is AnTT. `Lowering`, `Follows` and `Proofs` aren't trusted, but `Follows` is the statement, so read it.

| To believe that a linked ARM64 program does what the small machine says, trust | What speaks for it |
|---|---|
| that a processor does what `State`, `Arithmetic`, `Execute` and `Processor` say | the comparison below, on one processor |
| that a word means what `decode` says | the same comparison, and that of our encoder with Apple's assembler |
| that no other thread, signal or fault changes what the program sees, and that atomic accesses are ordered as x86 orders them | nothing here. The words are chosen for it: `ldar`, `stlr`, the `al` forms, `dmb ish` |
| that the code is in memory as linked, at the right addresses, and doesn't change | nothing here: `HasCode` is a premise |
| the small machine's own statement, where a proof uses it | upstream's proof for the x86-64 generator |
| AnTT, and the translation of the crates' types that plain `antt` needs | the checks of its authors |

The model has one thread. It leaves out:

- other threads and the order in which they see memory. So nothing here can tell `ldaddal` from `ldadd`, or whether a barrier is needed
- faults and what handles them, and signals
- code that changes, and the instruction cache
- exclusive accesses, the thread's pointer, traps and system calls
- arithmetic on floats, and most of the vector instructions
- pointer authentication, tagged addresses, and everything after ARMv8.1 that our encoder doesn't have

It was written from memory of Arm's manual (DDI 0487), and cites chapters and names of instructions, not page numbers. Three points were then looked up in what Arm publishes:

| Point | What Arm says | Here |
|---|---|---|
| Must the address of an atomic access be a multiple of its size? | [B2.8.2](https://support.arm.com/documentation/ddi0487/mb/-Part-B-The-AArch64-Application-Level-Architecture/-Chapter-B2-The-AArch64-Application-Level-Memory-Model/-B2-8-Alignment-support/-B2-8-2-Alignment-of-data-accesses): without FEAT_LSE2, yes. With it, an access to ordinary memory may lie anywhere within 16 bytes, and may or may not fault across them. | always a fault, which is stricter |
| When is `sp` checked? | [C1.3.3](https://support.arm.com/documentation/ddi0487/mb/-Part-C-The-AArch64-Instruction-Set/-Chapter-C1-The-A64-Instruction-Set/-C1-3-Address-generation/-C1-3-3-Load-store-addressing-modes) and [`CheckSPAlignment`](https://support.arm.com/documentation/ddi0602/2026-06/Shared-Pseudocode/aarch64-functions-memory): where it is the base of an access, it has to be a multiple of 16, if the system has the check on. We didn't find the section of D1 on it. | the same, with the check on |
| Is an atomic with acquire and release a full fence, as x86's locked instructions are? | [Arm's memory model](https://support.arm.com/architectures/tools/herd7/weblib/aarch64hwreqs.cat), `bob`: accesses before it are ordered before its write, and its write before accesses after it. So a swap or an addition is. A compare and swap that fails writes nothing, and we couldn't tell what holds then. | `dmb ish` before all three, which is safe. Swap and add could do without |

The third says nothing about the proofs, whose model has one thread.

## Checks

`tests/compare.py` compares the model with the processor of an ARM64 Mac. It makes words with random and edge-case operands and states, runs each natively, and has AnTT evaluate the model on the same state. It compares x0 to x30 but for x18, sp, pc, the flags, v0 to v31 and 96 bytes of memory, and whether the access faults. It needs a Mac with Apple silicon, since `harness.c` uses macOS's signals. The proofs need only `antt`.

It compares single words. That a sequence of `lower` has the right effect is what the proofs show.

With `--faults` it plants wrong rules in copies of the model, and each has to be caught. Some rules look right as long as an input never changes, so these change from case to case, and each has planted faults that a fixed one would hide:

| Input | What it takes | Wrong rule that a fixed one hides |
|---|---|---|
| The word's place in its page | any of the 4,096 in 16 KB, the first and last more often | `adrp` that rounds to 16 KB |
| The page of code | three, the highest above 2^46, one that ends at a multiple of 4 GB | an address or a jump cut to 42 bits, a next pc without its carry |
| The page of data | four, each with a read-only one | an address cut to 42 bits |
| The end of that page | its start or its end, with nothing mapped beyond | an access that counts from its last byte |
| `sp` | any 64 bits, aligned or not | an `sp` cut to 48 bits, or rounded down to 16 |
| An atomic access's alignment | aligned, or across a multiple of 16 | atomics that need no alignment |

`tests/broken.py` breaks the lowering or the model, and AnTT has to refuse the proofs.

What the comparison doesn't show:

- `x18`. macOS keeps it for itself, so no word names it. A planted fault there isn't caught, and `--faults` says that it is open.
- An atomic access that isn't aligned but stays within 16 bytes. Our rule calls it a fault, and processors with FEAT_LSE2 allow it. No case has one, and the looser rule is open too.
- The registers and the memory after a fault. The model gives no state then, and only the fault itself is compared.
- Addresses above 2^47 as places of code or data, and jumps to them. An address may still wrap around on the way.
- The conditions 14 and 15, which mean always, and pairs whose registers overlap in ways that Arm leaves open.
- Other processors, other threads, and pages of 4 KB.

`compiler/backend/arm64/checks/check.sh` runs all of the checks that need only `antt`. They need a Mac with Apple silicon, its command line tools, and the [public preview of AnTT](https://github.com/rattlelang/rattle/releases/tag/antt-v0.1.0-alpha.1). From the top of a checkout of the whole repository:

```
curl -LO https://github.com/rattlelang/rattle/releases/download/antt-v0.1.0-alpha.1/antt-0.1.0-alpha.1-aarch64-apple-darwin.tar.gz
tar -xzf antt-0.1.0-alpha.1-aarch64-apple-darwin.tar.gz
export ANTT=$PWD/antt-0.1.0-alpha.1-aarch64-apple-darwin/bin/antt JOBS=1
sh=rattle/compiler/backend/arm64/checks/check.sh
bash $sh layout boot theory refinement
bash $sh swap assembler generator model
bash $sh breaks lowering
python3 -B armed/compiler/backend/arm64/model/tests/compare.py --antt $ANTT --work compared
```

The first `bash` line is x86-64, the second ARM64, and the third makes edits that `antt` has to refuse. The last line compares the model with the processor.

The specs of the crates, and their types, first have to be laid out as libraries. `layout` does that for x86-64. `swap` does it for ARM64, in `armed/`, a copy of the tree in which ARM64's assembler and target stand in the place of x86-64's. After these two, each step can be run alone. It prints how many declarations were admitted and how many not, and its exit code is 0 only if none was refused. For the edits it is 0 only if each one was. `breaks` edits the assembler's specs, and `lowering` edits the lowering and the model. Both work in `armed/` and put every file back, so run nothing else there at the same time. To make `armed/` again, delete it first.

The most memory that each step took, with one thread: `boot` 1.3 GB, `theory` 0.8 GB, `refinement` 0.5 GB, `assembler` 0.3 GB, `generator` 0.6 GB, `model` 0.6 GB, `breaks` 0.5 GB, `lowering` 0.2 GB. `JOBS` sets the number of threads, 3 if it isn't set, and more threads take more.

There is no Bazel target, because `antt_library` takes only other AnTT libraries and not the specs of a Rattle crate.
