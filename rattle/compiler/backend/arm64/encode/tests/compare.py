#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Compares the encoder with Apple's assembler, on a Mac with the command line tools.

  python3 compare.py PROGRAM [--each N] [--seed N] [--plant BIT]

PROGRAM is the build of src/main.rt. Each form gets N random questions besides those with edge values.
 1. Words: each instruction that the encoder accepts, written as text, assembles to the same word.
 2. Refusals: the assembler refuses what the encoder refuses, but for the differences in `allowed`.
 3. Decoding: each word comes back (the program checks it), and random words that decode assemble to themselves.
 4. Masks: every mask of a logical immediate, by its number, and random numbers that have none.
--plant flips one bit of one answer, which the comparison has to catch.
"""
import argparse
import itertools
import random
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

W = ('W32', 'W64')
CONDS = 'eq ne cs cc mi pl vs vc hi ls ge lt gt le'.split()
SHIFTS = 'lsl lsr asr ror'.split()
EXTENDS = 'uxtb uxth uxtw uxtx sxtb sxth sxtw sxtx'.split()
ADDS = 'add adds sub subs'.split()
LOADS = [('strb', 0, 1), ('ldrb', 0, 1), ('ldrsb', 1, 1), ('ldrsb', 0, 1), ('strh', 0, 2), ('ldrh', 0, 2), ('ldrsh', 1, 2),
         ('ldrsh', 0, 2), ('str', 0, 4), ('ldr', 0, 4), ('ldrsw', 1, 4), ('str', 1, 8), ('ldr', 1, 8)]
ATOMICS = 'ldadd ldclr ldeor ldset ldsmax ldsmin ldumax ldumin swp'.split()
FLOATS = 'fmul fdiv fadd fsub fmax fmin fmaxnm fminnm fnmul'.split()
ROUNDS = 'fmov fabs fneg fsqrt frintn frintp frintm frintz frinta frintx frinti'.split()
VECTORS = [('str', 'b', 1), ('ldr', 'b', 1), ('str', 'q', 16), ('ldr', 'q', 16), ('str', 'h', 2), ('ldr', 'h', 2),
           ('str', 's', 4), ('ldr', 's', 4), ('str', 'd', 8), ('ldr', 'd', 8)]
PAIRS = [('stp', 0, 4), ('ldp', 0, 4), ('ldpsw', 1, 4), ('stp', 1, 8), ('ldp', 1, 8)]


def r(n, wide):
    """A register as the assembler writes it: 31 is the stack pointer and 32 is zero."""
    return ('sp' if wide else 'wsp') if n == 31 else ('xzr' if wide else 'wzr') if n == 32 else f"{'x' if wide else 'w'}{n}"


def two(n):
    """A register and the next, which is zero after `x30`."""
    return f"{r(n, 1)}, {'xzr' if n == 30 else r(n + 1, 1)}"


def v(n, double):
    return f"{'d' if double else 's'}{n}"


def sized(name, size):
    """An atomic instruction with the letter for its size."""
    return name + ('b', 'h', '', '')[size]


def mask_number(wide_mask, turn, size, wide):
    bits = 64 if wide_mask else next((b for b, top in ((32, 32), (16, 48), (8, 56), (4, 60), (2, 62)) if size < top), 1)
    ones = size % bits + 1
    if ones >= bits or turn >= bits or size > 63 or (wide_mask and not wide):
        return None
    part = (1 << ones) - 1
    part = (part >> turn | part << (bits - turn)) & ((1 << bits) - 1)
    return sum(part << i for i in range(0, 64 if wide else 32, bits))


# The operands of each form: a number of choices, or a kind of operand.
REG, VREG, BOOL, WIDTH, FLOAT, COND, SHIFT, EXTEND, SIZE = 'reg', 'vreg', 2, 2, 2, 14, 4, 8, 4
S = lambda bits, unit=1: ('signed', bits, unit)
U = lambda top, *more: ('unsigned', top, more)
FORMS = [
    ('Move', [3, WIDTH, REG, U(65536), ('of', [0, 16, 32, 48, 1, 8, 64])],
     lambda o, w, d, v, s: f"{('movn', 'movz', 'movk')[o]} {r(d, w)}, #{v}, lsl #{s}"),
    ('AddImm', [4, WIDTH, REG, REG, U(4096), BOOL], lambda o, w, d, n, v, h: f'{ADDS[o]} {r(d, w)}, {r(n, w)}, #{v}, lsl #{12 * h}'),
    ('AddReg', [4, WIDTH, REG, REG, REG, SHIFT, U(64, 32)],
     lambda o, w, d, n, m, s, a: f'{ADDS[o]} {r(d, w)}, {r(n, w)}, {r(m, w)}, {SHIFTS[s]} #{a}'),
    ('AddExtended', [4, WIDTH, REG, REG, REG, EXTEND, U(5)],
     lambda o, w, d, n, m, e, a: f'{ADDS[o]} {r(d, w)}, {r(n, w)}, {r(m, w and e % 4 == 3)}, {EXTENDS[e]} #{a}'),
    ('LogicImm', [4, WIDTH, REG, REG, BOOL, U(64), U(64)],
     lambda o, w, d, n, wm, t, s: None if mask_number(wm, t, s, w) is None else
     f"{('and', 'orr', 'eor', 'ands')[o]} {r(d, w)}, {r(n, w)}, #{mask_number(wm, t, s, w):#x}"),
    ('LogicReg', [8, WIDTH, REG, REG, REG, SHIFT, U(64, 32)],
     lambda o, w, d, n, m, s, a: f"{'and bic orr orn eor eon ands bics'.split()[o]} {r(d, w)}, {r(n, w)}, {r(m, w)}, {SHIFTS[s]} #{a}"),
    ('Field', [3, WIDTH, REG, REG, U(64, 32), U(64, 32)],
     lambda o, w, d, n, t, l: f"{('sbfm', 'bfm', 'ubfm')[o]} {r(d, w)}, {r(n, w)}, #{t}, #{l}"),
    ('Extract', [WIDTH, REG, REG, REG, U(64, 32)], lambda w, d, n, m, l: f'extr {r(d, w)}, {r(n, w)}, {r(m, w)}, #{l}'),
    ('Two', [6, WIDTH, REG, REG, REG],
     lambda o, w, d, n, m: f"{'udiv sdiv lslv lsrv asrv rorv'.split()[o]} {r(d, w)}, {r(n, w)}, {r(m, w)}"),
    ('One', [6, WIDTH, REG, REG],
     lambda o, w, d, n: None if o == 3 and not w else
     f"{('rbit', 'rev16', 'rev32' if w else 'rev', 'rev', 'clz', 'cls')[o]} {r(d, w)}, {r(n, w)}"),
    ('Multiply', [2, WIDTH, REG, REG, REG, REG],
     lambda o, w, d, n, m, a: f"{('madd', 'msub')[o]} {r(d, w)}, {r(n, w)}, {r(m, w)}, {r(a, w)}"),
    ('MultiplyLong', [4, REG, REG, REG, REG],
     lambda o, d, n, m, a: f"{('smaddl', 'smsubl', 'umaddl', 'umsubl')[o]} {r(d, 1)}, {r(n, 0)}, {r(m, 0)}, {r(a, 1)}"),
    ('MultiplyHigh', [BOOL, REG, REG, REG], lambda s, d, n, m: f"{('umulh', 'smulh')[s]} {r(d, 1)}, {r(n, 1)}, {r(m, 1)}"),
    ('Select', [4, WIDTH, REG, REG, REG, COND],
     lambda o, w, d, n, m, c: f"{('csel', 'csinc', 'csinv', 'csneg')[o]} {r(d, w)}, {r(n, w)}, {r(m, w)}, {CONDS[c]}"),
    ('Memory', [13, REG, REG, U(32768, 4095, 4096, 8190, 8192, 16380, 16384, 32760, 2, 4, 8)],
     lambda a, t, n, o: f'{LOADS[a][0]} {r(t, LOADS[a][1])}, [{r(n, 1)}, #{o}]'),
    ('MemoryNear', [3, 13, REG, REG, S(9)],
     lambda k, a, t, n, o: f"{LOADS[a][0].replace('ld', 'ldu', 1).replace('st', 'stu', 1) if k == 0 else LOADS[a][0]} "
     f"{r(t, LOADS[a][1])}, {(f'[{r(n, 1)}, #{o}]', f'[{r(n, 1)}], #{o}', f'[{r(n, 1)}, #{o}]!')[k]}"),
    ('MemoryIndexed', [13, REG, REG, REG, EXTEND, BOOL],
     lambda a, t, n, m, e, s: f"{LOADS[a][0]} {r(t, LOADS[a][1])}, [{r(n, 1)}, {r(m, e % 4 == 3)}"
     f"{'' if e == 3 and not s else ', lsl' if e == 3 else ', ' + EXTENDS[e]}{f' #{LOADS[a][2].bit_length() - 1}' if s else ''}]"),
    ('Pair', [5, 3, REG, REG, REG, S(10, 4)],
     lambda p, k, t, u, n, o: f"{PAIRS[p][0]} {r(t, PAIRS[p][1])}, {r(u, PAIRS[p][1])}, "
     f"{(f'[{r(n, 1)}, #{o}]', f'[{r(n, 1)}], #{o}', f'[{r(n, 1)}, #{o}]!')[k]}"),
    ('Branch', [BOOL, S(28, 4)], lambda l, o: f"{('b', 'bl')[l]} #{o}"),
    ('BranchIf', [COND, S(21, 4)], lambda c, o: f'b.{CONDS[c]} #{o}'),
    ('BranchZero', [BOOL, WIDTH, REG, S(21, 4)], lambda z, w, t, o: f"{('cbz', 'cbnz')[z]} {r(t, w)}, #{o}"),
    ('BranchBit', [BOOL, REG, U(64, 32), S(16, 4)], lambda z, t, b, o: f"{('tbz', 'tbnz')[z]} {r(t, b > 31)}, #{b}, #{o}"),
    ('BranchReg', [3, REG], lambda o, n: f"{('br', 'blr', 'ret')[o]} {r(n, 1)}"),
    ('Address', [REG, S(21)], lambda d, o: f'adr {r(d, 1)}, #{o}'),
    ('AddressPage', [REG, S(21)], lambda d, o: f'adrp {r(d, 1)}, #{o * 4096}'),
    ('Break', [U(65536)], lambda c: f'brk #{c}'),
    ('SystemCall', [U(65536)], lambda c: f'svc #{c}'),
    ('Nop', [], lambda: 'nop'),
    ('LoadAcquire', [SIZE, BOOL, REG, REG], lambda s, x, t, n: f"{sized(('ldar', 'ldaxr')[x], s)} {r(t, s == 3)}, [{r(n, 1)}]"),
    ('StoreRelease', [SIZE, REG, REG], lambda s, t, n: f"{sized('stlr', s)} {r(t, s == 3)}, [{r(n, 1)}]"),
    ('StoreExclusive', [SIZE, REG, REG, REG], lambda s, d, t, n: f"{sized('stlxr', s)} {r(d, 0)}, {r(t, s == 3)}, [{r(n, 1)}]"),
    ('Atomic', [9, SIZE, REG, REG, REG],
     lambda o, z, s, t, n: f"{sized(ATOMICS[o] + 'al', z)} {r(s, z == 3)}, {r(t, z == 3)}, [{r(n, 1)}]"),
    ('CompareSwap', [SIZE, REG, REG, REG], lambda z, s, t, n: f"{sized('casal', z)} {r(s, z == 3)}, {r(t, z == 3)}, [{r(n, 1)}]"),
    ('Barrier', [], lambda: 'dmb ish'),
    ('ThreadPointer', [REG], lambda d: f'mrs {r(d, 1)}, TPIDRRO_EL0'),
    ('FloatTwo', [9, FLOAT, VREG, VREG, VREG], lambda o, f, d, n, m: f'{FLOATS[o]} {v(d, f)}, {v(n, f)}, {v(m, f)}'),
    ('FloatOne', [11, FLOAT, VREG, VREG], lambda o, f, d, n: f'{ROUNDS[o]} {v(d, f)}, {v(n, f)}'),
    ('FloatConvert', [FLOAT, VREG, VREG], lambda f, d, n: f'fcvt {v(d, not f)}, {v(n, f)}'),
    ('FloatCompare', [FLOAT, VREG, VREG], lambda f, n, m: f'fcmp {v(n, f)}, {v(m, f)}'),
    ('FloatSelect', [FLOAT, VREG, VREG, VREG, COND], lambda f, d, n, m, c: f'fcsel {v(d, f)}, {v(n, f)}, {v(m, f)}, {CONDS[c]}'),
    ('FloatFused', [4, FLOAT, VREG, VREG, VREG, VREG],
     lambda o, f, d, n, m, a: f"{('fmadd', 'fmsub', 'fnmadd', 'fnmsub')[o]} {v(d, f)}, {v(n, f)}, {v(m, f)}, {v(a, f)}"),
    ('FloatToInt', [4, BOOL, WIDTH, FLOAT, REG, VREG], lambda k, s, w, f, d, n: f"fcvt{'npmz'[k]}{'us'[s]} {r(d, w)}, {v(n, f)}"),
    ('IntToFloat', [BOOL, WIDTH, FLOAT, VREG, REG], lambda s, w, f, d, n: f"{'us'[s]}cvtf {v(d, f)}, {r(n, w)}"),
    ('FloatToBits', [WIDTH, REG, VREG], lambda w, d, n: f'fmov {r(d, w)}, {v(n, w)}'),
    ('BitsToFloat', [WIDTH, VREG, REG], lambda w, d, n: f'fmov {v(d, w)}, {r(n, w)}'),
    ('CountOnes', [VREG, VREG], lambda d, n: f'cnt v{d}.8b, v{n}.8b'),
    ('SumBytes', [VREG, VREG], lambda d, n: f'addv b{d}, v{n}.8b'),
    ('VectorMemory', [10, VREG, REG, U(65536, 4095, 4096, 8190, 8192, 16380, 16384, 32760, 65520, 2, 4, 8, 16)],
     lambda a, t, n, o: f'{VECTORS[a][0]} {VECTORS[a][1]}{t}, [{r(n, 1)}, #{o}]'),
    ('VectorMemoryNear', [3, 10, VREG, REG, S(9)],
     lambda k, a, t, n, o: f"{VECTORS[a][0].replace('ld', 'ldu').replace('st', 'stu') if k == 0 else VECTORS[a][0]} "
     f"{VECTORS[a][1]}{t}, {(f'[{r(n, 1)}, #{o}]', f'[{r(n, 1)}], #{o}', f'[{r(n, 1)}, #{o}]!')[k]}"),
    ('AddCarry', [4, WIDTH, REG, REG, REG], lambda o, w, d, n, m: f"{('adc', 'adcs', 'sbc', 'sbcs')[o]} {r(d, w)}, {r(n, w)}, {r(m, w)}"),
    ('CompareSwapPair', [REG, REG, REG], lambda s, t, n: f'caspal {two(s)}, {two(t)}, [{r(n, 1)}]'),
    ('VectorPair', [BOOL, 3, VREG, VREG, REG, S(11, 16)],
     lambda l, k, t, u, n, o: f"{('stp', 'ldp')[l]} q{t}, q{u}, {(f'[{r(n, 1)}, #{o}]', f'[{r(n, 1)}], #{o}', f'[{r(n, 1)}, #{o}]!')[k]}"),
]

# `forms`: the width, three registers, a number and a condition.
SHORTHANDS = [
    lambda w, d, n, m, k, c: f'mov {r(d, w)}, {r(n, w)}',
    lambda w, d, n, m, k, c: f'sub {r(d, w)}, {r(n, w)}, {r(m, w)}',
    lambda w, d, n, m, k, c: f'add {r(d, w)}, {r(n, w)}, #{k}',
    lambda w, d, n, m, k, c: f'eor {r(d, w)}, {r(n, w)}, {r(m, w)}',
    lambda w, d, n, m, k, c: f'cmp {r(n, w)}, {r(m, w)}',
    lambda w, d, n, m, k, c: f'cmp {r(n, w)}, #{k}',
    lambda w, d, n, m, k, c: f'cmn {r(n, w)}, #{k}',
    lambda w, d, n, m, k, c: f'tst {r(n, w)}, {r(m, w)}',
    lambda w, d, n, m, k, c: f'neg {r(d, w)}, {r(m, w)}',
    lambda w, d, n, m, k, c: f'mvn {r(d, w)}, {r(m, w)}',
    lambda w, d, n, m, k, c: f'lsl {r(d, w)}, {r(n, w)}, #{k}',
    lambda w, d, n, m, k, c: f'lsr {r(d, w)}, {r(n, w)}, #{k}',
    lambda w, d, n, m, k, c: f'asr {r(d, w)}, {r(n, w)}, #{k}',
    lambda w, d, n, m, k, c: f'ror {r(d, w)}, {r(n, w)}, #{k}',
    lambda w, d, n, m, k, c: f'ubfx {r(d, 0)}, {r(n, 0)}, #0, #{k}',
    lambda w, d, n, m, k, c: f'sbfx {r(d, w)}, {r(n, w)}, #0, #{k}',
    lambda w, d, n, m, k, c: f'mul {r(d, w)}, {r(n, w)}, {r(m, w)}',
    lambda w, d, n, m, k, c: f'umulh {r(d, 1)}, {r(n, 1)}, {r(m, 1)}',
    lambda w, d, n, m, k, c: f'smulh {r(d, 1)}, {r(n, 1)}, {r(m, 1)}',
    lambda w, d, n, m, k, c: f'cset {r(d, w)}, {CONDS[c]}',
    lambda w, d, n, m, k, c: f'csetm {r(d, w)}, {CONDS[c]}',
    lambda w, d, n, m, k, c: 'ret',
    lambda w, d, n, m, k, c: f'mov {r(29, w)}, {r(30, w)}',
]


def edges(kind):
    if kind == REG:
        return [0, 1, 29, 30, 31, 32, 33, 64]
    if kind == VREG:
        return [0, 1, 15, 16, 30, 31, 32, 64]
    if isinstance(kind, int):
        return list(range(kind))
    if kind[0] == 'of':
        return kind[1]
    if kind[0] == 'unsigned':
        return sorted({0, 1, kind[1] - 1, kind[1], kind[1] + 1, 2 * kind[1], 2 ** 31} | {m + d for m in kind[2] for d in (-1, 0, 1)})
    half, unit = 2 ** (kind[1] - 1), kind[2]
    return [0, 1, -1, 4, -4, 8, -8, half - unit, half - unit + 1, half, -half, -half - 1, -half - unit, half // 2, -half // 2 - 4]


def pick(rng, kind):
    if kind == REG:
        return rng.choice([rng.randrange(31), rng.randrange(31), rng.randrange(31), 31, 32])
    if kind == VREG:
        return rng.randrange(32)
    if isinstance(kind, int):
        return rng.randrange(kind)
    if rng.random() < 0.1:
        return rng.choice(edges(kind))
    if kind[0] == 'of':
        return rng.choice(kind[1])
    if kind[0] == 'unsigned':
        return rng.randrange(rng.choice([kind[1], *kind[2]]) + 1) if kind[2] else rng.randrange(kind[1])
    return rng.randrange(-2 ** (kind[1] - 1), 2 ** (kind[1] - 1)) // kind[2] * kind[2]


def questions(rng, each):
    for f, (_, kinds, _) in enumerate(FORMS):
        base = [0 if k in (REG, VREG) else edges(k)[0] for k in kinds]
        for i, k in enumerate(kinds):   # Each edge of each operand, among random others.
            for e in edges(k):
                yield (f, *base[:i], e, *base[i + 1:])
                for _ in range(20):
                    yield (f, *(pick(rng, q) for q in kinds[:i]), e, *(pick(rng, q) for q in kinds[i + 1:]))
        for _ in range(each if kinds else 1):
            yield (f, *(pick(rng, k) for k in kinds))


def ask(program, asked):
    data = b''.join(struct.pack('<10q', *q, *[0] * (10 - len(q))) for q in asked)
    p = subprocess.run([program], input=data, capture_output=True, check=True)
    assert len(p.stdout) == len(data), 'an answer is missing'
    return list(struct.iter_unpack('<10q', p.stdout))


def assemble(lines):
    """The word of each line, or None where the assembler reports an error."""
    out = [None] * len(lines)
    with tempfile.TemporaryDirectory() as d:
        s, o = Path(d, 'x.s'), Path(d, 'x.o')
        left = list(range(len(lines)))
        while left:
            s.write_text('.arch_extension lse\n' + '\n'.join(lines[i] for i in left) + '\n')
            p = subprocess.run(['as', '-arch', 'arm64', '-o', o, s], capture_output=True, text=True)
            if p.returncode == 0:
                break
            wrong = {int(n) - 2 for n in re.findall(r'^[^\n]*x\.s:(\d+):\d+: error', p.stderr, re.M)}
            assert wrong, p.stderr[-2000:]
            left = [i for k, i in enumerate(left) if k not in wrong]
        if left:
            text = subprocess.run(['otool', '-X', '-s', '__TEXT', '__text', o], capture_output=True, text=True, check=True).stdout
            words = [int(w, 16) for line in text.splitlines() if line[:1].strip() for w in line.split()[1:]]
            assert len(words) == len(left), (len(words), len(left))
            for i, w in zip(left, words):
                out[i] = w
    return out


def text(q):
    return FORMS[q[0]][2](*q[1:1 + len(FORMS[q[0]][1])])


def allowed(q, line):
    """The assembler takes some operands that no field holds, and writes another instruction for them."""
    name, a = FORMS[q[0]][0], q[1:]
    if name == 'AddImm' and not a[5] and a[4] >= 4096:
        return 'a constant that fits once shifted'
    if name in ('AddReg', 'LogicReg') and 31 in a[2:5]:
        return 'the stack pointer, for which it takes the extended form'
    if name == 'AddExtended' and a[5] in (2, 3, 6, 7) and 32 in a[2:4]:
        return 'zero as the base'
    if name == 'Pair' and a[0] in (1, 2, 4) and a[1] and a[2] == a[3]:
        return 'one register loaded twice, which has no defined result'
    if name == 'Pair' and a[:2] == (2, 1) and a[4] in a[2:4]:
        return 'ldpsw into its own base after moving it, which has no defined result'
    if name == 'StoreExclusive':
        return 'a status register that is also stored or the base, which has no defined result'
    if name in ('Memory', 'VectorMemory'):
        return 'an offset for which it takes the unscaled form'
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('program')
    ap.add_argument('--each', type=int, default=5000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--plant', type=int)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    bad = []
    asked = list(dict.fromkeys(questions(rng, a.each)))
    answers = ask(a.program, asked)
    if a.plant is not None:
        i = rng.choice([i for i, x in enumerate(answers) if x[0] == 1])
        answers[i] = (1, answers[i][1] ^ 1 << a.plant, *answers[i][2:])
    lines = [text(q) for q in asked]
    words = assemble([line or 'refused' for line in lines])
    same, refused, reasons, per = 0, 0, {}, {}
    for q, x, line, w in zip(asked, answers, lines, words):
        if x[0] == 2:
            bad.append((q, line, 'does not decode to itself'))
        elif x[0] == 1 and x[1] == w:
            same += 1
            per[FORMS[q[0]][0]] = per.get(FORMS[q[0]][0], 0) + 1
        elif x[0] == 1:
            bad.append((q, line, f'encoder {x[1]:08x}, assembler {w if w is None else format(w, "08x")}'))
        elif w is None:
            refused += 1
        elif allowed(q, line):
            reasons[allowed(q, line)] = reasons.get(allowed(q, line), 0) + 1
        else:
            bad.append((q, line, f'refused, but the assembler gives {w:08x}'))
    print(f'words: {same} the same in {len(per)} forms, the fewest {min(per.items(), key=lambda p: p[1])}')
    print(f'refusals: {refused} by both, {sum(reasons.values())} by the encoder alone: {reasons}')

    masks = [(w, t, s, wide) for w, t, s, wide in itertools.product((0, 1), range(65), range(65), (0, 1))]
    numbers = [mask_number(*m) for m in masks]
    got = ask(a.program, [(104, *m) for m in masks])
    whole = 0
    for m, n, x in zip(masks, numbers, got):
        have = x[1] % 2 ** 64 if x[0] else None
        whole += have is not None
        if have != n:
            bad.append((m, 'mask', f'{have} for {n}'))
    signed = lambda n: n - 2 ** 64 if n >= 2 ** 63 else n
    known = {(n, m[3]) for m, n in zip(masks, numbers) if n is not None}
    tries = sorted(known) + [(rng.getrandbits(64), 1) for _ in range(2000)] + [(rng.getrandbits(32), 0) for _ in range(2000)] \
        + [(n ^ 1 << rng.randrange(64 if w else 32), w) for n, w in sorted(known)] + [(0, 0), (0, 1), (2 ** 32 - 1, 0), (2 ** 64 - 1, 1), (2 ** 32, 0)]
    for (n, w), x in zip(tries, ask(a.program, [(101, signed(n), w) for n, w in tries])):
        if bool(x[0]) != ((n, w) in known) or x[0] and mask_number(*x[1:4], w) != n:
            bad.append((n, w, 'mask of a number', x))
    print(f'masks: {whole} numbers of masks, {len(tries)} masks of numbers')

    # Shorthands. The assembler may take the extended form for the stack pointer, and shifts a large constant.
    asked = [(105, i, rng.randrange(2), *(pick(rng, REG) for _ in range(3)), rng.choice([rng.randrange(66), rng.randrange(5000)]), rng.randrange(14))
             for i in range(len(SHORTHANDS)) for _ in range(a.each // 4 + 200)]
    lines = [SHORTHANDS[q[1]](*q[2:]) for q in asked]
    short, stricter = [0] * len(SHORTHANDS), 0
    for q, x, line, w in zip(asked, ask(a.program, asked), lines, assemble(lines)):
        if x[0] == 1 and x[1] == w:
            short[q[1]] += 1
        elif x[0] == 0 and w is not None and (q[6] >= 4096 or 31 in q[3:6]):
            stricter += 1
        elif x[0] or w is not None:
            bad.append((q, line, x[:2], w and hex(w)))
    print(f'shorthands: {sum(short)} the same, the fewest {min(short)}, and {stricter} refused by the encoder alone')

    # Another offset in a finished word gives the word with that offset.
    names = [f[0] for f in FORMS]
    patches = [('Branch', 102), ('BranchIf', 102), ('BranchZero', 102), ('BranchBit', 102), ('Address', 102), ('AddressPage', 102),
               ('Memory', 103), ('VectorMemory', 103)]
    pairs = []
    for name, how in patches:
        f = names.index(name)
        for _ in range(a.each // 4 + 200):
            q = (f, *(pick(rng, k) for k in FORMS[f][1]))
            pairs.append((how, q, (*q[:-1], pick(rng, FORMS[f][1][-1]) if how == 102 else rng.randrange(4200))))
    first, second = ask(a.program, [p[1] for p in pairs]), ask(a.program, [p[2] for p in pairs])
    patched = ask(a.program, [(how, x[1], q[-1]) for (how, _, q), x in zip(pairs, first)])
    count = 0
    for (how, old, new), x, y, z in zip(pairs, first, second, patched):
        if x[0] == 1:
            want = y[:2] if how == 102 or new[-1] < 4096 else (0, 0)
            count += want[0]
            if z[:2] != want:
                bad.append((old, new, 'patched', z[:2], want))
    print(f'patches: {count} the same')

    # Random words, half of them near a real one.
    good = [x[1] for x in answers if x[0] == 1]
    random_words = [rng.getrandbits(32) for _ in range(40 * a.each)] + [rng.choice(good) ^ 1 << rng.randrange(32) for _ in range(20 * a.each)]
    back = ask(a.program, [(100, w) for w in random_words])
    pairs = [(w, b, text(b)) for w, b in zip(random_words, back) if b[0] >= 0]
    for (w, b, line), again in zip(pairs, assemble([p[2] or 'refused' for p in pairs])):
        if again != w:
            bad.append((hex(w), line, 'decoded, but assembles to', again and hex(again)))
    print(f'decoding: {len(pairs)} of {len(random_words)} random words decode, and each assembles to itself' if not bad else 'decoding: see below')
    for b in bad[:40]:
        print('WRONG', *b)
    print(f'{len(bad)} wrong')
    sys.exit(bool(bad))


if __name__ == '__main__':
    main()
