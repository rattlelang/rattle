# A small proved core for checking AnTT's proofs

This is a proof checker in Rattle for items that AnTT has already checked. It says yes only with a derivation by written rules, and Rattle proves that.

**It is an experiment, and it replaces nothing.** It runs beside AnTT's kernels. It has only some of the rules: functions, universes, definitions, the interval, cofibrations, partial elements, subtypes, sealed constants and proposition symbols. It has no records, data types or paths, so of a real library it accepts almost nothing.

It reads [AnTT's export format](../../../antt/docs/export-format.md).

## How it works

| Folder | What it is | Lines |
|---|---|---:|
| [`small_core/specs`](small_core/specs/Lib.antt) | The 71 rules, and what the bytes of an export spell | 490, trusted |
| `small_core/src` | One function for each rule, and one that accepts an item | 1,934, proved |
| `small_core/proofs` | The proofs | 661, checked by AnTT |
| [`model`](model/src/Model.antt) | A finite model in AnTT in which all the rules hold | 770, checked by AnTT |
| [`consistency`](consistency/src/Sound.antt) | A larger model in AnTT, with universes, that assumes excluded middle | 2,562, checked by AnTT |
| `small_search` | Looks for proofs | 1,966, neither trusted nor proved |
| `small_cli` | Reads a file and prints the answers | 42 |

A typing judgment (`Has` in `rules.rt`) is a value with private fields. A ghost field holds its derivation, of the type `Holds` in `specs/Lib.antt`. Only the functions in `rules.rt` make judgments, one function for each rule, and each has to prove that its rule allows the result. `small_search` can only call them. So a mistake there can lose a proof, but can't make a false one. Provers in the style of LCF work this way too. Here the derivation is part of the type.

`Accepted::accept` in `claim.rt` is the only way to accept an item. It compares a judgment with the item's bytes.

## What is proved

If `accept` says yes, then:

- the item's two messages spell an item by the format's rules, and that item only (`proofs/Once.antt`),
- the judgment is of that item, in no context, and has a derivation by the 71 rules,
- each name in it is that of an item accepted before, and its own name is new.

No rule assumes a type, so nothing can rest on an assumption that the answer doesn't show.

## What is trusted, or isn't proved

- **The rules.** They are written by hand from [`theory.md`](../../../antt/docs/kernel/theory.md), with the row beside each. No proof here notices every rule that is too lax, so please read them. The two models below catch some. Two readers in this project went through all 71, the first with a simple model in mind, in which every proposition symbol is true and a sealed constant is its body. Both found none too lax. That was informal, and no outside review.
- **Raw terms.** The rules are about terms without all the annotations of the theory. That nothing is lost rests on the theory's own claims K0, K1 and K3, which aren't proved.
- **Sealed constants.** A yes for one rests on "Unsealing" in section 8 of `theory.md`. That is argued there, not proved.
- **AnTT and Rattle.** AnTT's kernel checks these proofs and both models, so a fault there could hide one here. Rattle's front end and contracts are trusted too.
- **`small_cli` and the part of `small_search` that splits a file into items.** They choose which bytes `accept` gets.
- **`antt-export` and the file it writes.** A definition's name is in neither of its messages. So the file is believed for the name, and for which type and which body belong together.
- **Digests.** An export has a digest for each message. This checker doesn't look at them.
- **Finding a proof, and ending.** It can miss a proof, run out of steps or run out of stack.

## The finite model

[`model`](model/src/Model.antt) is a proof in plain AnTT, about the same `small_core/specs/Lib.antt` that the core uses. It gives each term one of ten or so values, such as "a type" or "a true cofibration", and shows that all 71 rules respect them.

- **What it shows:** `⊥` and `0 = 1` have no derivation in the empty context. Nor does any subtype, or any function type over the interval, have a universe as its type there.
- **What it doesn't show:** the model forgets levels, and forgets which term is which. So by itself it would allow `Type l : Type l`, and it says nothing about a closed term of the type `(X : Type 0) → X`. The next model rules out both. This one assumes nothing.

To check it with [`antt`](../../../antt/README.md), in this folder:

```sh
antt check --no-cache model/src/Model.antt
```

It should end with 82 declarations admitted, 0 rejected and 0 with holes. `model/src/Junk.antt` has examples of odd judgments that the rules allow and that no item can have, such as a constant whose type is a proof, under a false hypothesis.

## The model with universes

[`consistency`](consistency/src/Sound.antt) is a second proof in AnTT about the same rules file. A type in it is a relation on terms, which says when two terms are the same element. There is a universe for each level. All 71 rules hold in it.

**What it shows, if excluded middle holds for propositions.** By the 71 rules:

- no closed term has the type `(X : Type l) → X`, at any level `l` (`nothing_false`),
- `Type l : Type l` has no derivation (`no_type_in_type`),
- `⊥` has no proof in the empty context (`no_bottom_holds`).

**Why it assumes excluded middle.** "There is a relation such that" speaks of all relations, and those are one level above the terms. So each universe of the rules would use up one of AnTT's, and no single proof would cover all levels. With excluded middle a relation is a function to `Bool`, which is small, and all the universes fit. We know of no reasonable way without it. It's a hypothesis of each theorem (`lem`), and not an axiom. It's about the logic that we argue in, and not about the rules.

**What it doesn't show.** It's about our 71 written rules, and not about AnTT's theory or its kernel. It doesn't say that a rule is the one in `theory.md`, or that raw terms lose nothing. K0, K1, K3 and "Unsealing" are still not proved.

To check it, in this folder:

```sh
antt check --no-cache consistency/src
```

It should end with 9 modules, 283 declarations admitted and 0 not.

## Running it

Run this in `rattle/` on x86-64 Linux, with [the compiler](../../README.md#building-from-source) in `build/rattle`. It skips all proofs.

```sh
e=examples/small-core l=library
build/rattle build --unproved --crate-name small_cli --output build/small_cli \
    --library-crates core,os,access,heap,global,alloc,std \
    core=$l/core/src/lib.rt os=$l/os/src/lib.rt,core access=$l/access/src/lib.rt,core,os \
    heap=$l/heap/src/lib.rt,core,access,os global=$l/global/src/lib.rt,core,os,access,heap \
    alloc=$l/alloc/src/lib.rt,core,access,os,heap,global \
    std=$l/std/src/lib.rt,core,access,os,heap,global,alloc \
    small_core=$e/small_core/src/lib.rt,core,std \
    small_search=$e/small_search/src/lib.rt,core,std,small_core \
    small_cli=$e/small_cli/src/main.rt,core,std,small_core,small_search
python3 $e/tests/cases.py build/small_cli
build/small_cli items.exp all
```

`cases.py` makes 118 small files, 49 right and 69 wrong, and checks each answer. It also offers the proofs of 43 items as proofs of other items, and each must be refused. The last line is for a file that you made with `antt-export`. `accepted` is the only yes. `no` can mean that the item is wrong, or that it needs a rule or an item that isn't here.

**There are no `BUILD.bazel` files yet,** since we couldn't run Bazel where this was written. So there is no ready command to check the proofs of `small_core`. They need a `rattle_library` for `small_core`, with `//library/std` as its dependency.

**What we ran:** on an arm64 Mac, with a port of the compiler that isn't published. The proofs of `small_core` pass in about 7 seconds, given the standard library's. Both models pass with a released `antt`. The finite one fails for each of four rules that we made wrong on purpose, and the one with universes for each of six. A native Mac build passes `cases.py`. The command above builds a Linux program there, which we haven't run. Nothing was checked on Linux or with `antt-proved`.

## What was tested

| What | Result |
|---|---|
| Items of `antt/lib`, the native library and `antt/port/collections`, rewritten to use only the forms above | 10,056 of 10,291 are accepted. `antt-judge` refuses 93 of the others, and the last 142 rest on those |
| Items that `antt-judge` refuses, most of them made by changing a right one | None of 13,228 is accepted |
| Bugs planted in `small_search` | None of the 134 that build leads to a wrong yes |
| Bugs planted in `small_core` | The proof fails for 431 of the 523 that build. The other 92 only refuse more, change no answer or give none |
| Mistakes planted in what bytes should spell | The proof fails for 13 of 14. The last only allows more |

`antt-judge` agrees with 109 of the cases in `cases.py`. It wasn't asked about the 9 at the end, which are about bytes. The scripts for the other tests aren't here. They depend on how we work, and we can clean them up if they are useful. Such tests find mistakes and don't show that there are none.

On those rewritten items it takes 5 to 9 times as long as our larger checker without such proofs, and 3 to 5 times the memory: 1.6 s and 39 MiB for those from `antt/lib`.

## Others

Rattle Foundation has [a checker for AnTT in Rattle](https://github.com/rattle-foundation/rattle/tree/main/rattle/examples/kernel) with far more rules. We haven't run it or read its code. The idea of planting bugs with a script comes from its public description.
