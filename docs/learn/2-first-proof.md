# 2. Your first definition and proof

**Needs:** AnTT · **Time:** 10 minutes · **File:** [`antt/lights.antt`](antt/lights.antt)

In lesson 1, `omega` found the proofs for you. Now you'll write one yourself, to see what a proof is. As before, run the commands in `docs/learn/antt`.

## Define something

<!-- from: lights.antt -->
```antt
-- A traffic light is one of three things.
data Light : Type 0 where
  red green yellow : Light

-- The light that comes next.
next : Light → Light
next red = green
next green = yellow
next yellow = red
```

`data` makes a new type and lists its values, like an `enum` in Rust. You can read `Type 0` as "an ordinary type". The function `next` has one line for each value, like the arms of a `match`.

## State something, and prove it

<!-- from: lights.antt -->
```antt
-- After three steps, every light is back where it started.
three_steps : (l : Light) → next (next (next l)) ≡ l
unfolding next
three_steps red = refl
three_steps green = refl
three_steps yellow = refl
```

`≡` means "is equal to". So the statement reads: for every light `l`, the light three steps after `l` is `l`.

**The proof is a function too.** You give it a light, and it gives you back a proof about that light. It has one line for each light, so no light is left out.

`refl` is the simplest proof there is. It proves that a thing is equal to itself. (`refl` and `≡` come from AnTT's library, through the line at the top of the file.) On the line for `red`, the checker works out `next (next (next red))` step by step: `next (next green)`, then `next yellow`, then `red`. Both sides are now `red`, so `refl` will do. The line `unfolding next` is what lets the checker look inside `next`.

<!-- run: exit 0 -->
```console
$ antt check lights.antt
lights.antt: 3 declaration(s) admitted, 0 rejected, 0 with holes; …
```

The three declarations are `Light`, `next` and `three_steps`.

## Break the code

Make a mistake in `next`:

<!-- edit: lights.antt -->
```diff
-next yellow = red
+next yellow = green
```

<!-- run: exit 1 -->
```console
$ antt check lights.antt
lights.antt:19:19: TypeMismatch: in `three_steps`: expected type `next (next (next red)) ≡ red`, but this has type `next (next (next red)) ≡ next (next (next red))`
  computed as far as they go, the two types are `Path Light green red` (expected) and `Path Light green green` (found)
lights.antt: 2 declaration(s) admitted, 1 rejected, 0 with holes; …
```

`TypeMismatch` means that a proof proves something other than what was asked. The second line is the useful one. `Path Light green red` is a longer way to write `green ≡ red`, "green equals red, as lights".

- **Expected:** a proof of `green ≡ red`. Three steps after red, the broken code is at green, and the promise says red.
- **Found:** a proof of `green ≡ green`, which is all that `refl` can give.

Two different values of a type like `Light` are never equal. So no proof of `green ≡ red` exists, and there is nothing you could write in place of `refl`. The code has to change. Put it back:

<!-- edit: lights.antt -->
```diff
-next yellow = green
+next yellow = red
```

## Leave out a case

Delete the last line of the proof:

<!-- edit: lights.antt -->
```diff
-three_steps yellow = refl
```

<!-- run: exit 1 -->
```console
$ antt check lights.antt
lights.antt:19:13: MissingCases: no clause covers the case `three_steps yellow`, and its index equations do not rule it out; write the clause `three_steps yellow = …` (in `three_steps`)
lights.antt: 2 declaration(s) admitted, 1 rejected, 0 with holes; …
```

A **clause** is one line of a function, like `three_steps red = refl`. The checker won't take a proof that skips a case, and it tells you which one to add. Put the line back before you go on.

## Your turn

[`antt/compass.antt`](antt/compass.antt) has four directions and a function that turns right. Replace each `?` in the file.

1. Write `left`, which turns left: from north to west, from west to south, and so on. Use the four names from the top of the file.
2. Prove that turning right and then left changes nothing. The proof has the same form as `three_steps`: one line for each case, and in each case the checker can work out both sides. What you write after `=` is a proof, not a direction.

Check your work with `antt check compass.antt`. A `?` that you haven't replaced yet is called a **hole**. The check lists it as a `goal`, with what has to go there after a `⊢`:

- `⊢ Direction` asks for a direction.
- `⊢ left (right north) ≡ north` asks for a proof that the two sides are equal. If `(computed: north ≡ north)` follows, the checker has already worked out both sides, and they're the same.

The last line counts declarations, not question marks, so the four in `left` count as `1 with holes`. Until `left` is finished, the check also says that `right_then_left` wasn't checked (`DependsOnUnadmitted`) and counts one declaration as rejected. That's expected. You're done when the last line says `0 rejected, 0 with holes`. [One solution](solutions/compass.antt).

If the checker refuses your proof with a `TypeMismatch`, find what it says:

- **"is a point constructor of `Direction`"** or **"this has type `Direction`"**: you gave a direction where a proof belongs. Skip the advice about `λ`, and look at what `three_steps` has after its `=`.
- **"computes no further"**: one line is trying to cover several directions. Write one line for each.
- **Two different directions, such as `Path Direction east west`**: look at `left`. The proof may be right, and the code wrong. If the line for `west` is refused, the mistake is in `left north`, because `right west` is `north`.

**What you learned:** a statement is a type, and a proof is a value of that type. You can prove something about every value of a small type by going through the cases.

Next: [3. Read goals and errors](3-goals.md)
