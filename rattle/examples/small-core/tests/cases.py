# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Small exports for the checker, each with the answer that it must get.

    python3 cases.py PROGRAM

PROGRAM is the built small_cli. A case is a list of items, and `yes` means that each of them is right. It exits with 1
if an answer is wrong or missing.
"""
import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

# A tree is (number of its form, data, parts), as antt/docs/export-format.md numbers them. Variables are counted from
# the innermost binder.
ALONE = {20: "𝕀", 21: "0", 22: "1", 23: "𝔽", 27: "⊤", 28: "⊥", 30: "*"}
Dim, Zero, One, Cof, Top, Bottom, Star = ((form, None, ()) for form in ALONE)
BINDS_ALL = (7, 32, 33)
BINDS_LAST = (6, 34)
# These don't say how many parts they have.
FIXED = (6, 7, 8)


def var(n):
    return (1, n, ())


def Type(n):
    return (5, n, ())


def Const(name):
    return (2, name, ())


def Symbol(name):
    return (53, name, ())


def form(number):
    return lambda *parts: (number, None, parts)


Pi, Lam, App = form(6), form(7), form(8)
Eq, And, Or, Proof = form(24), form(25), form(26), form(29)
LamDim, LamCof, LamProof = form(32), form(33), form(34)
Sub, Ins, Outs = form(38), form(39), form(40)


def raised(tree, by=1, bound=0):
    """The tree with `by` more variables around it."""
    number, data, parts = tree
    if number == 1:
        return var(data + by if data >= bound else data)
    under = lambda k: number in BINDS_ALL or number in BINDS_LAST and k == 1
    return (number, data, tuple(raised(p, by, bound + under(k)) for k, p in enumerate(parts)))


def product(domains, end):
    for d in reversed(domains):
        end = Pi(d, end)
    return end


def function(domains, body):
    for d in reversed(domains):
        if d == Dim:
            body = LamDim(body)
        elif d == Cof:
            body = LamCof(body)
        elif d[0] == 29:
            body = LamProof(d[2][0], body)
        else:
            body = Lam(body)
    return body


def u32(n):
    return struct.pack("<I", n)


def text(s):
    b = s if isinstance(s, bytes) else s.encode()
    return struct.pack("<Q", len(b)) + b


def level(n):
    return struct.pack("<Q", n) + u32(0)


def tree_bytes(tree):
    """A tree's bytes. The second time that a tree comes, its place stands for it."""
    out, met = [], {}

    def go(tree):
        if tree in met:
            out.append(b"\0" + u32(met[tree]))
            return
        met[tree] = len(met)
        number, data, parts = tree
        out.append(bytes([number]))
        if number == 1:
            out.append(u32(data))
        elif number == 2:
            out.append(text(data) + u32(0))
        elif number == 5:
            out.append(level(data))
        elif number == 53:
            out.append(text(data))
        elif number not in FIXED:
            out.append(u32(len(parts)))
        for part in parts:
            go(part)

    go(tree)
    return b"".join(out) + b"\xff"


def define(name, ty, body):
    return name, text("antt def iface") + u32(0) + tree_bytes(ty), text("antt def body") + tree_bytes(body)


def seal(name, ty, cofibration, body):
    return name, text("antt sealed iface") + u32(0) + tree_bytes(Sub(ty, cofibration, body)), text("antt def sealed")


def declare(name, bound):
    return name, text("antt symbol iface") + u32(0) + tree_bytes(Cof) + tree_bytes(bound), text("antt def symbol")


def export(items):
    out = [text("antt stored items 2"), text("a test"), text("a test"), b"\0", u32(len(items))]
    for number, (name, *messages) in enumerate(items):
        out += [b"\1", text(name), u32(number), b"\1"]
        for m in messages:
            out += [hashlib.sha256(m).digest(), text(m)]
        out.append(text(u32(0) + u32(0)))
    return b"".join(out)


cases = []


def yes(*items):
    cases.append((True, items))


def no(*items):
    cases.append((False, items))


def takes(domains, ty, element):
    """Over `domains`, a function from `ty` is applied to `element`. No product ends in 𝕀, 𝔽, [φ] or a subtype, so
    `element` can't be the body itself."""
    domains = domains + [Pi(ty, Type(0))]
    return define("x", product(domains, Type(0)), function(domains, App(var(0), raised(element))))


def along(cofibration, follows, dims=2, to=None):
    """From an element of `family` at the second last dimension to one at the last, or at `to`."""
    domains = [family] + [Dim] * dims + [Proof(cofibration)] + [App(var(dims + 1), var(dims))]
    ty = product(domains, App(var(dims + 2), to or var(2)))
    (yes if follows else no)(define("x", ty, function(domains, var(0))))


def entails(one, other, follows, domains=(Dim, Dim, Dim)):
    (yes if follows else no)(takes(list(domains) + [Proof(one)], Proof(raised(other)), Star))


family = Pi(Dim, Type(0))
# Transport along an equation, only where it follows from the hypothesis.
along(Eq(var(1), var(0)), True)
along(Eq(var(0), var(1)), True)
along(Eq(var(1), var(1)), False)
along(Top, False)
along(Bottom, True)
along(Eq(Zero, One), True)
along(Eq(One, Zero), True)
along(And(Eq(var(1), Zero), Eq(var(0), Zero)), True)
along(And(Eq(var(1), Zero), Eq(var(0), One)), False)
along(And(Eq(var(1), Zero), Eq(var(1), One)), True)
along(Or(Eq(var(1), var(0)), Bottom), True)
along(Or(Eq(var(1), var(0)), Eq(var(1), Zero)), False)
along(Or(Eq(var(1), var(0)), And(Eq(var(1), Zero), Eq(var(0), Zero))), True)
along(Or(Eq(var(1), var(0)), Top), False)
along(And(Eq(var(2), var(1)), Eq(var(1), var(0))), True, 3)
along(And(Eq(var(1), var(2)), Eq(var(0), var(1))), True, 3)
along(Or(Eq(var(2), var(1)), Eq(var(1), var(0))), False, 3)
along(And(Eq(var(2), var(1)), Or(Eq(var(1), var(0)), Eq(var(2), var(0)))), True, 3)
along(Eq(var(2), var(1)), False, 3)
along(Eq(var(1), Zero), True, 2, Zero)
along(Eq(var(1), Zero), False, 2, One)
along(Or(Eq(var(1), Zero), Eq(var(1), One)), False, 2, Zero)

# One cofibration follows from another.
i, j, k = var(2), var(1), var(0)
entails(Eq(i, j), Eq(j, i), True)
entails(Or(Eq(i, j), Eq(j, k)), Or(Eq(j, k), Eq(i, j)), True)
entails(And(Or(Eq(i, Zero), Eq(j, Zero)), Eq(k, One)), Or(And(Eq(i, Zero), Eq(k, One)), And(Eq(j, Zero), Eq(k, One))), True)
entails(Or(And(Eq(i, Zero), Eq(k, One)), And(Eq(j, Zero), Eq(k, One))), And(Or(Eq(i, Zero), Eq(j, Zero)), Eq(k, One)), True)
entails(Eq(i, Zero), Or(Eq(i, Zero), Eq(i, One)), True)
entails(Top, Or(Eq(i, Zero), Eq(i, One)), False)
entails(Or(Eq(i, Zero), Eq(i, One)), Eq(i, Zero), False)
entails(Top, Eq(i, j), False)
entails(Eq(i, j), Eq(i, k), False)
entails(var(0), var(0), True, (Cof,))
entails(var(0), var(1), False, (Cof, Cof))
entails(And(var(0), var(1)), var(1), True, (Cof, Cof))
entails(var(0), Or(var(1), var(0)), True, (Cof, Cof))
entails(Or(var(0), var(1)), var(0), False, (Cof, Cof))
entails(var(0), Eq(Zero, One), False, (Cof,))
entails(Bottom, var(0), True, (Cof,))
entails(And(var(1), Eq(var(0), Zero)), var(1), True, (Cof, Dim))

# Partial elements that agree, and that don't.
ends = Or(Eq(var(0), Zero), Eq(var(0), One))
yes(define('x', Pi(Dim, Pi(Proof(ends), Type(1))), LamDim(LamProof(ends, Type(0)))))
no(takes([Dim], Proof(Eq(var(0), var(0))), LamProof(Top, Star)))
yes(takes([Dim], Proof(Eq(var(0), var(0))), Star))

# Proofs of one cofibration are equal, and a function's domain is written up to equality.
yes(define('x', Pi(Cof, Pi(Pi(Proof(var(0)), Type(0)), Pi(Proof(var(1)), Pi(Proof(var(2)), Pi(App(var(2), Star), App(var(3), Star)))))), LamCof(Lam(LamProof(var(1), LamProof(var(2), Lam(var(0))))))))
yes(define('x', Pi(Cof, Pi(Proof(And(var(0), var(0))), Type(1))), LamCof(LamProof(var(0), Type(0)))))
no(define('x', Pi(Cof, Pi(Cof, Pi(Proof(var(0)), Type(1)))), LamCof(LamCof(LamProof(var(1), Type(0))))))
yes(define('x', Pi(Cof, Pi(Proof(Or(var(0), Bottom)), Type(1))), LamCof(LamProof(var(0), Type(0)))))
yes(define('x', Pi(Cof, Pi(Proof(var(0)), Type(1))), LamCof(LamProof(Or(var(0), Bottom), Type(0)))))
yes(define('x', Pi(Dim, Pi(Proof(Or(Eq(var(0), Zero), Bottom)), Type(1))), LamDim(LamProof(Eq(Zero, var(0)), Type(0)))))
no(define('x', Pi(Dim, Type(1)), LamCof(Type(0))))
no(define('x', Pi(Cof, Type(1)), LamDim(Type(0))))
yes(takes([Dim], Dim, var(0)))
no(takes([Dim], Cof, var(0)))
no(takes([Cof], Dim, var(0)))
no(define('x', Pi(Type(0), Type(0)), LamDim(var(0))))
no(define('x', Pi(Dim, Type(0)), Lam(var(0))))

# Subtypes.
yes(takes([Type(0), var(0), Cof], Sub(var(2), var(0), var(1)), Ins(var(1))))
no(takes([Type(0), var(0), var(1), Cof], Sub(var(3), var(0), var(1)), Ins(var(2))))
yes(takes([Type(0), var(0), var(1)], Sub(var(2), Bottom, var(1)), Ins(var(0))))
yes(takes([Type(0), var(0), var(1), Dim, Pi(Proof(Eq(var(0), Zero)), Pi(Pi(var(4), Type(0)), Pi(App(var(0), var(4)), App(var(1), var(4)))))], Sub(var(4), Bottom, var(3)), Ins(var(2))))
yes(takes([Type(0), var(0), Cof, Sub(var(2), var(0), var(1))], Sub(var(3), And(var(1), var(1)), var(2)), var(0)))
yes(takes([Type(0), var(0), Cof, Sub(var(2), var(0), var(1))], Sub(var(3), var(1), var(2)), Ins(Outs(var(0)))))
no(takes([Type(0), var(0), Cof, Sub(var(2), var(0), var(1))], Sub(var(3), Top, var(2)), Ins(Outs(var(0)))))
no(takes([Type(0), var(0), Cof, Cof, Sub(var(3), var(1), var(2))], Sub(var(4), var(1), var(3)), var(0)))
yes(takes([Type(0), var(0), Cof, Cof, Sub(var(3), And(var(0), var(1)), var(2)), Proof(var(1)), Proof(var(3))], Sub(var(6), Top, var(5)), Ins(Outs(var(2)))))
yes(define('x', product([Type(0), var(0), Cof, Sub(var(2), var(0), var(1))], var(3)), function([Type(0), var(0), Cof, Type(0)], Outs(var(0)))))
# Where the cofibration is true, an element is the given part.
yes(define('x', product([Type(0), var(0), Sub(var(1), Top, var(0)), Pi(var(2), Type(0)), App(var(0), Outs(var(1)))], App(var(1), var(3))), function([Type(0)] * 5, var(0))))
no(define('x', product([Type(0), var(0), Sub(var(1), Bottom, var(0)), Pi(var(2), Type(0)), App(var(0), Outs(var(1)))], App(var(1), var(3))), function([Type(0)] * 5, var(0))))
# What went out and in again is the same.
yes(define('x', product([Type(0), var(0), Sub(var(1), Bottom, var(0)), Pi(Sub(var(2), Bottom, var(1)), Type(0)), App(var(0), var(1))], App(var(1), Ins(Outs(var(2))))), function([Type(0)] * 5, var(0))))
no(define('x', Sub(Type(1), Top, Type(0)), Type(0)))
no(define('x', Type(1), Ins(Type(0))))
no(define('x', product([Type(0), var(0)], var(1)), function([Type(0)] * 2, Outs(var(0)))))
# Where nothing holds, text must still be of its class.
no(define('x', Sub(Type(1), Bottom, Zero), Ins(Type(0))))
yes(define('x', Sub(Type(1), Bottom, App(Type(0), Type(0))), Ins(Type(0))))
no(define('x', Sub(Type(1), Top, Zero), Ins(Type(0))))

# 𝕀, 𝔽 and [φ] are in no universe, and no definition has them as its type.
no(define('x', Type(1), Dim))
no(define('x', Type(1), Cof))
no(define('x', Type(5), Proof(Top)))
no(define('x', Dim, Zero))
no(define('x', Cof, Top))
no(define('x', Proof(Top), Star))
no(define('x', Pi(Type(0), Dim), Lam(Zero)))
no(define('x', Pi(Dim, Dim), LamDim(var(0))))
no(define('x', Type(2), Pi(Dim, Type(0))))
no(define('x', Sub(Dim, Bottom, Zero), Ins(Zero)))
no(define('x', Type(3), Sub(Type(0), Bottom, Type(0))))

# Sealed constants and proposition symbols.
id_type, id_body = (Pi(Type(0), Pi(var(0), var(1))), Lam(Lam(var(0))))
yes(declare('s', Top), seal('f', id_type, Symbol('s'), id_body))
yes(declare('s', Top), seal('f', Type(1), Symbol('s'), Type(0)), define('x', Pi(Proof(Symbol('s')), Pi(Const('f'), Type(0))), LamProof(Symbol('s'), Lam(var(0)))))
no(declare('s', Top), seal('f', Type(1), Symbol('s'), Type(0)), define('x', Pi(Const('f'), Type(0)), Lam(var(0))))
no(declare('s', Top), declare('t', Top), seal('f', Type(1), Symbol('s'), Type(0)), define('x', Pi(Proof(Symbol('t')), Pi(Const('f'), Type(0))), LamProof(Symbol('t'), Lam(var(0)))))
# Whatever makes t true makes s true.
yes(declare('s', Top), declare('t', Symbol('s')), seal('f', Type(1), Symbol('s'), Type(0)), define('x', Pi(Proof(Symbol('t')), Pi(Const('f'), Type(0))), LamProof(Symbol('t'), Lam(var(0)))))
no(declare('s', Top), declare('t', Symbol('s')), seal('f', Type(1), Symbol('t'), Type(0)), define('x', Pi(Proof(Symbol('s')), Pi(Const('f'), Type(0))), LamProof(Symbol('s'), Lam(var(0)))))
# A type that is one only where the seal is open.
yes(declare('s', Top), seal('g', Type(2), Symbol('s'), Type(1)), seal('f', Const('g'), Symbol('s'), Type(0)))
no(declare('s', Top), seal('g', Type(2), Symbol('s'), Type(1)), seal('f', Const('g'), Bottom, Type(0)), define('x', Const('g'), Type(0)))
yes(seal('f', Type(1), Top, Type(0)))
no(seal('f', Type(1), Eq(Zero, One), Type(0)))
no(seal('f', Pi(Type(0), var(0)), Bottom, Type(0)))
no(seal('f', Pi(Type(0), var(0)), Eq(Zero, One), Type(0)))
no(declare('s', Top), seal('f', Pi(Type(0), var(0)), Symbol('s'), Type(0)))
no(declare('s', Top), seal('f', Pi(Type(0), var(0)), And(Symbol('s'), Eq(Zero, One)), Type(0)))
no(declare('s', Bottom), seal('f', Pi(Type(0), var(0)), Symbol('s'), Type(0)))
no(declare('s', Type(0)))
no(declare('s', Eq(Zero, One)))
no(declare('s', Symbol('s')))
no(declare('s', Top), seal('f', Type(1), Const('s'), Type(0)))
no(declare('s', Top), seal('f', Type(1), Symbol('s'), Const('f')))
no(declare('s', Top), define('x', Proof(Symbol('s')), Star))
no(declare('s', Top), define('x', Pi(Proof(Symbol('s')), Pi(Type(0), var(0))), LamProof(Symbol('s'), Lam(var(0)))))
yes(declare('s', Top), declare('t', Top), seal('f', Type(1), And(Symbol('s'), Symbol('t')), Type(0)), define('x', Pi(Proof(Symbol('s')), Pi(Proof(Symbol('t')), Pi(Const('f'), Type(0)))), LamProof(Symbol('s'), LamProof(Symbol('t'), Lam(var(0))))))
no(declare('s', Top), declare('t', Top), seal('f', Type(1), And(Symbol('s'), Symbol('t')), Type(0)), define('x', Pi(Proof(Symbol('s')), Pi(Const('f'), Type(0))), LamProof(Symbol('s'), Lam(var(0)))))

# The bytes must be those of the item that was proved, with nothing before, between or after.
name, first, second = define("x", id_type, id_body)
yes((name, first, second))
no((name, first, second + b"\xff"))
no((name, first + b"\0", second))
no((name, first, second[:-1]))
no((name, first, text("antt def body") + tree_bytes(id_type)))
no((name, text("antt sealed iface") + first[22:], second))
no((name, first, text("antt def bodx") + tree_bytes(id_body)))
no((name, first, second), (name, first, second))
yes((name, first, second), ("y", first, second))


def answer(program, *args):
    """Whether each item is accepted, or None if the program gave no full answer."""
    p = subprocess.run([program, *args], capture_output=True, text=True, timeout=60)
    said = [line.split()[1] for line in p.stdout.splitlines() if line[0].isdigit()]
    if p.returncode not in (0, 1) or not p.stdout:
        return None
    return bool(said) and all(word == "accepted" for word in said)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    program, bad, pairs = str(Path(sys.argv[1]).resolve()), 0, 0
    with tempfile.TemporaryDirectory() as folder:
        one, other = Path(folder, "one.exp"), Path(folder, "other.exp")
        for number, (right, items) in enumerate(cases):
            one.write_bytes(export(items))
            said = answer(program, one, "all")
            if said is not right:
                bad += 1
                print(f"case {number}: wanted {right}, got {said}")
        # A right proof is no proof of another item, so the core has to refuse each of these by itself.
        alone = list(dict.fromkeys(items[0] for right, items in cases if right and len(items) == 1))
        for a, b in zip(alone, alone[1:] + alone[:1]):
            if a[1:] == b[1:]:
                continue
            pairs += 1
            one.write_bytes(export([a]))
            other.write_bytes(export([b]))
            if answer(program, one, "as", one) is not True or answer(program, one, "as", other) is not False:
                bad += 1
                print(f"pair {pairs}: one item's proof was taken for another, or not for its own")
        # Nor is a proof that still needs its hypothesis a proof of an item. The program makes one and offers it.
        if subprocess.run([program, "open"], capture_output=True, text=True, timeout=60).stdout.strip() != "refused":
            bad += 1
            print("a proof with a hypothesis was taken for an item")
    accepted = sum(right for right, _ in cases)
    print(f"{accepted} right and {len(cases) - accepted} wrong cases, {pairs} pairs, {bad} bad answers")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
