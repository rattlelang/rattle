# 1. A promise, and why tests aren't enough

**Needs:** AnTT · **Time:** 10 minutes · **File:** [`antt/pages.antt`](antt/pages.antt)

You print 10 lines on a page. How many pages do `n` lines need? Here is one answer:

<!-- from: pages.antt -->
```antt
pages : ℕ → ℕ
pages n = n / 10 + 1
```

This is AnTT, the language in which Rattle's promises and proofs are written. The first line says that `pages` takes a whole number and gives back a whole number. `ℕ` is the type of the whole numbers 0, 1, 2 and so on, and `→` separates what goes in from what comes out. The second line is the code. You call a function without brackets, so `pages 25` is what you'd write as `pages(25)`. Division rounds down, so `25 / 10` is 2.

The code looks right, and the file has four tests that agree: 1 line needs 1 page, 9 lines need 1, 25 need 3, and 99 need 10. This is one of them:

<!-- from: pages.antt -->
```antt
test_25 : pages 25 ≡ 3
unfolding pages
test_25 = refl
```

`≡` means "is equal to". (A single `=` gives something its definition, as in the code above.) `refl` says: work out both sides, and you'll get the same thing. Lesson 2 comes back to it.

But it's wrong. Before you read on, can you find a number of lines for which it gives a bad answer?

## Promises

A test looks at one input. A **promise** is a statement about every input. The file makes two:

<!-- from: pages.antt -->
```antt
-- Two promises. Each one is about every n.
enough_room : (n : ℕ) → n ≤ pages n * 10
unfolding pages
enough_room n = omega

no_empty_page : (n : ℕ) → pages n * 10 < n + 10
unfolding pages
no_empty_page n = omega
```

Take the first one. A line that starts with `--` is a comment.

- **The name** is `enough_room`.
- **The statement** comes after the colon. Read `(n : ℕ) →` as "for every whole number n". So it says: for every `n`, there is room for `n` lines on `pages n` pages.
- **`unfolding pages`** lets the checker look inside `pages`. Without it, the checker only knows that `pages` is some function.
- **The proof** comes after the `=`. A proof is a reason that a machine can check. `omega` is a helper that is good at whole-number arithmetic. It looks for a proof, and if the statement is false, it usually names numbers that show it.

`≤` means "is at most". The `from … use …` lines at the top of the file bring in names from AnTT's library, like `use` in Rust. There, `◌` marks where a value goes, so `◌/◌` brings in `/`. You don't need to change these lines.

The second promise says that we don't waste a page: the pages have fewer than 10 lines to spare.

## Run it

Run all `antt` commands in the folder `docs/learn/antt`:

<!-- run: exit 1 -->
```console
$ antt check pages.antt
pages.antt:35:19: TacticRefused: in `no_empty_page`: `omega`: the goal does not follow from what it read. All of that holds, and the goal fails, at `n` = 0, …
  …
pages.antt: 6 declaration(s) admitted, 1 rejected, 0 with holes; …
```

`…` marks text that we left out, so you'll see more than this.

Read the first line from left to right:

| Part | Meaning |
|---|---|
| `pages.antt:35:19` | The file, the line and the column |
| `TacticRefused` | The kind of error. A **tactic** is a helper that looks for proofs, and `omega` is one. |
| ``in `no_empty_page` `` | The promise that isn't kept |
| ``the goal fails, at `n` = 0`` | An input that breaks it. **This is the part to look for.** |

The **goal** is the statement to prove. The last line counts what was accepted ("admitted") and what wasn't. The four tests, the function and the first promise are fine.

You can skip the rest of the output for now:

- **Advice**, such as "hand it over in the list, `omega h`", is for a statement that's true but that the helper couldn't prove. Try the input that it names. If that really breaks the promise, no advice will help, since the code or the promise is wrong.
- **"From the cache ON TRUST"** means that the checker reused a result from an earlier run, for text that hasn't changed since. It isn't a warning about your promise. To check everything again from the start, run `antt check --no-cache pages.antt`.
- **"Native code enabled"** says that a built-in program did the arithmetic, to make it fast. That program is trusted and not proved.

So the checker found an input that our tests missed. 0 lines need 0 pages, but `pages 0` is `0 / 10 + 1`, which is 1. The same goes for 10, 20 and 30 lines: each gets an extra, empty page.

## Fix it

Open `pages.antt` in any text editor, and change the code, but not the promises. Below, replace the line after `-` with the line after `+`, and leave out the `-` and `+` themselves:

<!-- edit: pages.antt -->
```diff
-pages n = n / 10 + 1
+pages n = (n + 9) / 10
```

<!-- run: exit 0 -->
```console
$ antt check pages.antt
pages.antt: 7 declaration(s) admitted, 0 rejected, 0 with holes; …
```

`0 rejected` is what you want to see. Both promises now hold for every `n`. Nobody had to think of the right test.

## Your turn

Three people share some coins. [`antt/coins.antt`](antt/coins.antt) gives each of them a third. Its test passes, but its promise is refused.

1. Run `antt check coins.antt`. Which number of coins breaks the promise? With that many coins, what does each person get, and how many coins does nobody get?
2. Repair the line marked `change me`. The three shares have to add up to `n`. Leave the test and the promise alone. `n % 3` is what's left over when you divide `n` by 3, so `7 % 3` is 1. Put spaces around `/`, `%` and `+`: the checker reads `n/3` as one name.

You may see a `warning` about a name that nothing uses. It isn't an error, and here it's a hint: the file brings in `%`, and the broken code doesn't use it.

You're done when the last line says `0 rejected`. [One solution](solutions/coins.antt).

**What you learned:** a test checks one input, and a promise covers them all. When a promise is false, the checker can often name an input that breaks it.

Next: [2. Your first definition and proof](2-first-proof.md)
