#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Compares the model with the processor of an ARM64 Mac.

  python3 -B compare.py --antt ANTT --work FOLDER [--count N] [--seed N] [--capped CAPPED] [--faults] [FAMILY...]

For each family of instructions it makes N words with random and edge-case operands and states. `harness.c` runs each
word natively. Then AnTT itself evaluates the model on the same states, by `Compare.judge`, and compares every general
and vector register, sp, pc, the flags and the memory around the access. Words are made here and decoded by our encoder's
spec, so a wrong `decode` shows too. --faults plants wrong rules in copies of the model instead, and each has to be caught.
"""
import argparse, os, random, re, shutil, struct, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent
M64 = 2 ** 64 - 1
DATA = [0x9000000000, 0x12FFFFFC000, 0x5A5A5A5A4000, 0x2AAAAAAA8000]  # as in harness.c and Compare.antt
CODE = [0x10020000000, 0x13FFFFFC000, 0x5B5A5A5A8000]
CHUNK = 1000


def value(r):
    kind = r.random()
    if kind < 0.35:
        return r.getrandbits(64)
    if kind < 0.5:
        return r.choice([0, 1, 2, M64, M64 - 1, 2 ** 63, 2 ** 63 - 1, 2 ** 63 + 1, 2 ** 31, 2 ** 31 - 1, 2 ** 32 - 1, 2 ** 32,
                         2 ** 31 + 1, 0xFF, 0x80, 0x7F, 0x8000, 0x7FFF, 0xFFFF, 0xFFFFFFFF80000000, 0xFFFFFFFF7FFFFFFF])
    if kind < 0.65:
        return r.getrandbits(r.randrange(1, 64))
    if kind < 0.75:
        return -r.getrandbits(r.randrange(1, 63)) & M64
    if kind < 0.85:
        return (1 << r.randrange(64)) - r.randrange(2) & M64
    if kind < 0.95:
        return r.getrandbits(32) | r.choice([0, 0xFFFFFFFF]) << 32
    return r.getrandbits(8) * 0x0101010101010101


def register(r, top=32):
    """A register's number that isn't x18. 31 comes up more than its share."""
    if top == 32 and r.random() < 0.08:
        return 31
    n = r.randrange(31)
    return n if n != 18 else 17


class Case:
    def __init__(self, r):
        self.r, self.word, self.read_only = r, 0, r.random() < 0.03
        self.flags, self.seed, self.sp = r.getrandbits(4), r.getrandbits(64), value(r)
        self.code, self.slot = r.randrange(len(CODE)), r.choice([0, 4095, r.randrange(4096), r.randrange(4096)])
        self.data, self.at_start = r.randrange(len(DATA)), r.random() < 0.3
        self.at = {0: value(r), 5: value(r), 10: value(r), 16: value(r)}  # by the field that names the register
        if r.random() < 0.15:
            self.at[16] = self.at[5]
        self.memory = [value(r) for _ in range(4)]

    def field(self, place, n):
        self.word |= n << place

    def end(self):
        """Where the 32 bytes that the case sets end."""
        return DATA[self.data] + self.read_only * 0x100000 + (32 if self.at_start else 16384)

    def base(self, rn, address):
        """Gives the base register an address. The others keep out of its way."""
        if rn == 31:
            self.sp = address & M64
        else:
            self.at[5] = address & M64

    def numbers(self):
        head = self.word | self.flags << 32 | self.read_only << 40 | self.code << 41 | self.data << 43
        head |= self.at_start << 45 | self.slot << 48
        return [head, self.seed, self.sp, self.at[0], self.at[5], self.at[10], self.at[16], *self.memory]


def plain(top, *fields):
    """A family whose words are `top` with these random fields: (place, bits), or (place, a list of values)."""
    def make(r):
        c = Case(r)
        c.word = r.choice(top) if isinstance(top, list) else top
        for place, what in fields:
            c.field(place, register(r) if what == 'reg' else r.choice(what) if isinstance(what, list) else r.getrandbits(what))
        return c
    return make


D, N, A, M = (0, 'reg'), (5, 'reg'), (10, 'reg'), (16, 'reg')


def move(r):
    c = plain(37 << 23, (29, [0, 2, 3]), (31, 1), (5, 16), D)(r)
    c.field(21, r.randrange(4) if c.word >> 31 else r.randrange(2))
    return c


def by_width(top, *fields, places=()):
    """`places` are fields below the width: 6 bits, or 5 if the word has bit 31 clear."""
    def make(r):
        c = plain(top, (31, 1), *fields)(r)
        for place in places:
            c.field(place, r.getrandbits(6 if c.word >> 31 else 5))
        return c
    return make


def with_n(make):
    """Bitfields repeat bit 31 at bit 22."""
    def made(r):
        c = make(r)
        c.word |= c.word >> 31 << 22
        return c
    return made


def mask(r):
    c = plain(36 << 23, (29, 2), (31, 1), D, N)(r)
    wide = r.getrandbits(1) if c.word >> 31 else 0
    size = 64 if wide else r.choice([2, 4, 8, 16, 32])
    ones, turn = r.randrange(size - 1), r.randrange(size)
    c.word |= wide << 22 | turn << 16 | ((0 if wide else -2 * size & 63) | ones) << 10
    return c


def mixed(*parts):
    return lambda r: r.choice(parts)(r)


def address(c, count):
    """Where `count` bytes start, for the most part in the case's 32 bytes, at times past that edge of the page."""
    r = c.r
    if r.random() < 0.04 and count > 1:
        return c.end() - 32 - r.randrange(1, count) if c.at_start else c.end() - r.randrange(0, count)
    return c.end() - r.randrange(count, 33)


def for_stack(c, start, base):
    """The stack pointer has to be a multiple of 16, so the access moves, but stays in the last 32 bytes."""
    down = base % 16
    return base - down + (16 if start - down < c.end() - 32 else 0)


def distinct(r, *others):
    while True:
        n = register(r, 31)
        if n not in others:
            return n


ACCESSES = [(0, 0), (0, 1), (0, 2), (0, 3), (1, 0), (1, 1), (1, 2), (1, 3), (2, 0), (2, 1), (2, 2), (3, 0), (3, 1)]


def memory(kind, vector=False):
    def make(r):
        c = Case(r)
        size, op = r.choice([(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1), (3, 0), (3, 1), (0, 2), (0, 3)] if vector else ACCESSES)
        count = 16 if vector and op > 1 else 1 << size
        rn = register(r)
        aligned = r.random() < 0.95
        start = address(c, count)
        c.word = size << 30 | (7 << 27) | vector << 26 | op << 22 | rn << 5
        scale = size if count < 16 else 4
        if kind == 'offset':
            offset = r.choice([0, r.randrange(4096), r.randrange(8)])
            c.word |= 1 << 24 | offset << 10
            base = start - (offset << scale)
        elif kind == 'near':
            offset, mode = r.randrange(-256, 256), r.choice([0, 1, 3])
            c.word |= (offset & 511) << 12 | mode << 10
            base = start - (offset if mode != 1 else 0)
        else:
            option, scaled = r.choice([2, 3, 6, 7]), r.getrandbits(1)
            index = r.choice([value(r), r.randrange(64), -r.randrange(64) & M64])
            wide = index & M64 if option & 1 else index & 0xFFFFFFFF if option == 2 else ((index & 0xFFFFFFFF) ^ 2 ** 31) - 2 ** 31
            rm = distinct(r, rn)
            c.word |= 1 << 21 | rm << 16 | option << 13 | scaled << 12 | 2 << 10
            c.at[16] = index
            base = start - (wide << (scale if scaled else 0))
        if rn == 31 and aligned:
            base = for_stack(c, start, base)
        c.base(rn, base)
        writes_back = kind == 'near' and c.word >> 10 & 3
        c.word |= (r.randrange(32) if vector else distinct(r, rn) if writes_back else register(r))
        return c
    return make


def pair(r):
    c = Case(r)
    opc, load = r.choice([(0, 0), (0, 1), (1, 1), (2, 0), (2, 1)])
    size = 8 if opc == 2 else 4
    rn, mode, offset = register(r), r.choice([1, 2, 3]), r.randrange(-64, 64)
    start = address(c, 2 * size)
    base = start - (offset * size if mode != 1 else 0)
    if rn == 31 and r.random() < 0.95:
        base = for_stack(c, start, base)
    c.base(rn, base)
    rt = distinct(r, rn)
    c.word = opc << 30 | 5 << 27 | mode << 23 | load << 22 | (offset & 127) << 15 | distinct(r, rn, rt) << 10 | rn << 5 | rt
    return c


def offset(r, bits):
    """A branch's field: words, not 0, for the most part near."""
    n = 0
    while n == 0:
        n = r.randrange(-1 << bits - 1, 1 << bits - 1) if r.random() < 0.6 else r.randrange(-64, 64)
    return n & (1 << bits) - 1


def branch(r):
    kind = r.randrange(5)
    c = Case(r)
    if kind == 0:
        c.word = r.getrandbits(1) << 31 | 5 << 26 | offset(r, 26)
    elif kind == 1:
        c.word = 84 << 24 | offset(r, 19) << 5 | r.randrange(14)
    elif kind == 2:
        c.word = r.getrandbits(1) << 31 | 26 << 25 | r.getrandbits(1) << 24 | offset(r, 19) << 5 | register(r)
        c.at = dict.fromkeys(c.at, r.choice([0, 2 ** 32, 1, value(r)]))
    elif kind == 3:
        c.word = r.getrandbits(1) << 31 | 27 << 25 | r.getrandbits(1) << 24 | r.getrandbits(5) << 19 | offset(r, 14) << 5 | register(r)
    else:
        c.word = 107 << 25 | r.choice([0, 1, 2]) << 21 | 31 << 16 | register(r, 31) << 5
        to = CODE[c.code] + 4 * c.slot
        while to == CODE[c.code] + 4 * c.slot:
            to = r.choice(CODE) + 4 * r.randrange(-2 ** 24, 2 ** 24)
        c.at[5] = c.at[0] = to
    return c


def atomic(r):
    c = Case(r)
    size, rn = r.randrange(4), register(r)
    kind = r.randrange(4)
    if rn == 31 and size < 3 or kind == 0:
        rn = register(r, 31)
    start = c.end() - r.randrange(1 << size, 33) >> size << size
    if size and rn != 31 and r.random() < 0.04:  # across a multiple of 16, which no processor takes as one access
        start = c.end() - 16 - r.randrange(1, 1 << size)
    c.base(rn, start & ~15 if rn == 31 else start)
    rs, rt = register(r), register(r)
    if r.random() < 0.3:  # the same register for both, as our lowering has it
        rt = rs
    if kind == 0:
        c.word = size << 30 | 0x38E00000 | rs << 16 | r.randrange(9) << 12 | rn << 5 | rt  # ldaddal to swpal
    elif kind == 1:
        c.word = size << 30 | 0x08E0FC00 | rs << 16 | rn << 5 | rt                          # casal
        if r.random() < 0.6:                                                                  # expects what is there
            at = (start if rn != 31 else c.sp) - (c.end() - 32)
            whole = b''.join(m.to_bytes(8, 'little') for m in c.memory)
            c.at[16] = int.from_bytes(whole[at:at + (1 << size)], 'little') | r.choice([0, value(r) << (8 << size) & M64])
    else:
        c.word = size << 30 | (0x08DFFC00 if kind == 2 else 0x089FFC00) | rn << 5 | rt     # ldar, stlr
    return c


def vector(r):
    return plain([0x1E260000, 0x9E660000, 0x1E270000, 0x9E670000, 0x0E205800, 0x0E31B800], D, N)(r)


FAMILIES = {
    'move': move,
    'add_imm': plain(17 << 24, (29, 2), (31, 1), (22, 1), (10, 12), D, N),
    'add_reg': by_width(11 << 24, (29, 2), (22, [0, 1, 2]), D, N, M, places=[10]),
    'add_extended': plain(89 << 21, (29, 2), (31, 1), (13, 3), (10, [0, 1, 2, 3, 4]), D, N, M),
    'add_carry': plain(208 << 21, (29, 2), (31, 1), D, N, M),
    'logic_imm': mask,
    'logic_reg': by_width(10 << 24, (29, 2), (21, 1), (22, 2), D, N, M, places=[10]),
    'field': with_n(by_width(38 << 23, (29, [0, 1, 2]), D, N, places=[10, 16])),
    'extract': with_n(by_width(39 << 23, D, N, M, places=[10])),
    'divide': plain(214 << 21, (31, 1), (10, [2, 3]), D, N, M),
    'shift': plain(214 << 21, (31, 1), (10, [8, 9, 10, 11]), D, N, M),
    'one': mixed(plain(726 << 21, (31, 1), (10, [0, 1, 2, 4, 5]), D, N), plain(1 << 31 | 726 << 21, (10, [3]), D, N)),
    'multiply': mixed(plain(216 << 21, (31, 1), (15, 1), D, N, A, M), plain(1241 << 21, (15, 1), (23, 1), D, N, A, M),
                      plain([1242 << 21, 1246 << 21], (10, [31]), D, N, M)),
    'select': plain(212 << 21, (31, 1), (30, 1), (10, 1), (12, list(range(14))), D, N, M),
    'memory': memory('offset'), 'memory_near': memory('near'), 'memory_indexed': memory('indexed'), 'pair': pair,
    'branch': branch,
    'address': plain(16 << 24, (31, 1), (29, 2), (5, 19), D),
    'atomic': atomic,
    'nothing': plain([0xD503201F, 0xD5033BBF]),
    'vector': vector, 'vector_memory': mixed(memory('offset', True), memory('near', True)),
}

# Wrong rules: the file, what to replace, what with, and a family that has to notice.
FAULTS = [
    ('Arithmetic', 'c = leb (2 ^ bits) (a + b + carry);', 'c = ltb (2 ^ bits) (a + b + carry);', 'add_reg'),
    ('Arithmetic', 'v = ltb raised half || leb (3 * half) raised;', 'v = leb (3 * half) raised;', 'add_reg'),
    ('Arithmetic', 'z = eqb (sum bits a b carry) 0;', 'z = eqb (a + b + carry) 0;', 'add_reg'),
    ('Arithmetic', 'holds Cond.Hi f = f.c && not f.z', 'holds Cond.Hi f = f.c', 'select'),
    ('Arithmetic', 'holds Cond.Gt f = cond f.n f.v (not f.v) && not f.z', 'holds Cond.Gt f = not f.n && not f.z', 'select'),
    ('Arithmetic', 'cond (eqb b 0) 0 (', 'cond (eqb b 0) (2 ^ bits - 1) (', 'divide'),
    ('Arithmetic', '(record { part = a % 2 ^ (last + 1); length = last + 1; at = bits - turn })',
     '(record { part = a % 2 ^ (last + 1); length = last + 1; at = bits - turn - 1 })', 'field'),
    ('Arithmetic', 'leading_zeros bits a = cond (eqb a 0) bits', 'leading_zeros bits a = cond (eqb a 0) (bits - 1)', 'one'),
    ('State', 'write _ Reg.Zr _ r = r', 'write _ Reg.Zr word r = record r { x = updated r.x 30 word }', 'add_reg'),
    ('State', "write width Reg.Sp word r = record r { sp = word % 2 ^ bits_of width }",
     "write width Reg.Sp word r = record r { sp = word % 2 ^ 32 }", 'add_imm'),
    ('Execute', 'loaded Access.Signed8To32 word = sign_extended 8 32 word', 'loaded Access.Signed8To32 word = sign_extended 8 64 word', 'memory'),
    ('Execute', 'near_address Near.Post base _ = base', 'near_address Near.Post base offset = moved base offset', 'memory_near'),
    ('Execute', 'two_result TwoOp.Lsl bits a b = shifted Rattle.arm64.types.Shift.Lsl bits a (b % bits)',
     'two_result TwoOp.Lsl bits a b = shifted Rattle.arm64.types.Shift.Lsl bits a (b % (2 * bits))', 'shift'),
    ('Execute', 'write Width.W64 (Reg.X 30) (r.pc + 4) r', 'write Width.W64 (Reg.X 30) (r.pc + 8) r', 'branch'),
    ('Execute', 'let page = r.pc / 4096 * 4096 in', 'let page = r.pc in', 'address'),
    ('Execute', '(store count address (cond is_same (read Width.W64 rt r) old) s.bytes)',
     '(store count address (read Width.W64 rt r) s.bytes)', 'atomic'),
    ('Execute', 'count_of Access.Store16 = 2', 'count_of Access.Store16 = 4', 'memory'),
    ('Execute', '(2 * pair_count op))', '(pair_count op))', 'pair'),
    ('Execute', '[ Reg.Sp ↦ eqb (base % 16) 0 | _ ↦ true ]', '[ Reg.Sp ↦ true | _ ↦ true ]', 'memory_near'),
    ('Execute', 'atomic_result AtomicOp.Add bits old operand = (old + operand) % 2 ^ bits',
     'atomic_result AtomicOp.Add bits old operand = (old + operand) % 2 ^ bits / 2 * 2', 'atomic'),
    ('Execute', 'atomic_result AtomicOp.Swap _ _ operand = operand', 'atomic_result AtomicOp.Swap _ old _ = old', 'atomic'),
    ('Execute', 'onward (write Width.W64 rt old r) (store count address new s.bytes)', 'onward (write Width.W64 rt new r) (store count address new s.bytes)', 'atomic'),
    ('Execute', 'let is_same = eqb old (read Width.W64 rs r % 256 ^ count) in', 'let is_same = eqb old (read Width.W64 rs r) in', 'atomic'),
    ('Execute', 'onward (write Width.W64 rs old r)', 'onward (cond is_same r (write Width.W64 rs old r))', 'atomic'),
    ('Execute', 'carried_result AddOp.Subs width a b carry = sum (bits_of width) a (inverted (bits_of width) b) carry',
     'carried_result AddOp.Subs width a b carry = sum (bits_of width) a (inverted (bits_of width) b) 1', 'add_carry'),
    ('Execute', 'carried_flags AddOp.Adds width a b carry _ = sum_flags (bits_of width) a b carry',
     'carried_flags AddOp.Adds width a b carry _ = sum_flags (bits_of width) a b 0', 'add_carry'),
    ('Arithmetic', 'let top = 2 ^ (f.at + f.length) in old / top * top + f.part * 2 ^ f.at + old % 2 ^ f.at',
     'f.part * 2 ^ f.at + old % 2 ^ f.at', 'field'),
    ('Arithmetic', 'signed_field bits f = sign_extended f.length (bits - f.at) f.part * 2 ^ f.at', 'signed_field bits f = f.part * 2 ^ f.at', 'field'),
    ('Execute', 'high_result false a b = a * b / 2 ^ 64', 'high_result false a b = a * b / 2 ^ 63', 'multiply'),
    ('Execute', 'multiply_result MulOp.Msub bits a b c = (c + negated bits (a * b % 2 ^ bits)) % 2 ^ bits',
     'multiply_result MulOp.Msub bits a b c = (a * b + negated bits c) % 2 ^ bits', 'multiply'),
    ('Execute', 'one_result OneOp.Rbit bits a = reversed 2 bits a', 'one_result OneOp.Rbit bits a = reversed 2 (bits - 1) a', 'one'),
    ('Execute', 'let pair = read width rn r * 2 ^ bits_of width + read width rm r in',
     'let pair = read width rm r * 2 ^ bits_of width + read width rn r in', 'extract'),
    ('Arithmetic', 'cond (is_negative bits a) (inverted bits (inverted bits a / 2 ^ amount)) (a / 2 ^ amount)', 'a / 2 ^ amount', 'shift'),
    ('Execute', '(sum_of_bytes 8 (read_vector rn.n r) % 256)', '(sum_of_bytes 16 (read_vector rn.n r) % 256)', 'vector'),
    # Each of these agrees with every case if one input stays the same: named at the end of the line.
    ('Execute', 'let page = r.pc / 4096 * 4096 in', 'let page = r.pc / 16384 * 16384 in', 'address'),          # the word's place in its page
    ('Execute', 'let page = r.pc / 4096 * 4096 in', 'let page = r.pc / 4096 * 4096 % 2 ^ 42 in', 'address'),   # the page of code
    ('Execute', 'pc = (r.pc + 4) % 2 ^ 64', 'pc = r.pc / 2 ^ 32 * 2 ^ 32 + (r.pc + 4) % 2 ^ 32', 'add_imm'),   # a page of code that ends no 4 GB
    ('Execute', 'jump_to address s = some (record s { registers = record s.registers { pc = address } })',
     'jump_to address s = some (record s { registers = record s.registers { pc = address % 2 ^ 42 } })', 'branch'),   # the page of code
    ('Execute', 'some (access_at (stores access) ((read Width.W64 rn r + offset) % 2 ^ 64) (count_of access))',
     'some (access_at (stores access) ((read Width.W64 rn r + offset) % 2 ^ 42) (count_of access))', 'memory'),       # the page of data
    ('Execute', '(access_at (stores access) (near_address near (read Width.W64 rn r) offset) (count_of access))',
     '(access_at (stores access) (near_address near (read Width.W64 rn r) offset + count_of access - 1) 1)', 'memory_near'),   # the page's end, without its start
    ('Execute', 'unit_of (Inst.LoadAcquire size _ _ _) = size_count size', 'unit_of (Inst.LoadAcquire size _ _ _) = 1', 'atomic'),  # aligned atomics
    ('State', 'read width Reg.Sp r = r.sp % 2 ^ bits_of width', 'read width Reg.Sp r = r.sp % 2 ^ 48 % 2 ^ bits_of width', 'add_imm'),   # sp below 2 ^ 48
    ('State', 'read width Reg.Sp r = r.sp % 2 ^ bits_of width', 'read width Reg.Sp r = r.sp / 16 * 16 % 2 ^ bits_of width', 'add_imm'),  # sp a multiple of 16
    ('Execute', 'run Inst.Nop s = onward s.registers s.bytes', 'run Inst.Nop s = onward (write Width.W64 (Reg.X 0) 0 s.registers) s.bytes', 'nothing'),
    ('Execute', 'run Inst.Barrier s = onward s.registers s.bytes', 'run Inst.Barrier s = onward (record s.registers { sp = 0 }) s.bytes', 'nothing'),
]

# Wrong or doubtful rules that no case here can tell from ours. The README says why.
OPEN = [
    ('State', 'read width (Reg.X n) r = r.x n % 2 ^ bits_of width', 'read width (Reg.X n) r = cond (eqb n 18) 0 (r.x n) % 2 ^ bits_of width', 'add_reg'),
    ('Execute', 'cond (eqb (base % unit_of i) 0) (', 'cond (ltb (base % 16 + unit_of i) 17) (', 'atomic'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--antt', required=True, type=Path)
    ap.add_argument('--work', required=True, type=Path)
    ap.add_argument('--count', type=int, default=10000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--capped', default='')
    ap.add_argument('--faults', action='store_true')
    ap.add_argument('families', nargs='*')
    a = ap.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)
    a.work = a.work.resolve()
    capped = lambda memory, seconds: [a.capped, '-m', str(memory), '-t', str(seconds)] if a.capped else []
    harness = a.work / 'harness'
    subprocess.run(['clang', '-O1', '-Wall', '-Werror', '-o', harness, HERE / 'harness.c'], check=True)

    def natively(name, count):
        r = random.Random(f'{a.seed} {name}')
        cases = [FAMILIES[name](r).numbers() for _ in range(count)]
        given, left = a.work / f'{name}.in', a.work / f'{name}.out'
        given.write_bytes(b''.join(struct.pack('<11Q', *c) for c in cases))
        p = subprocess.run([*capped(1, 60), harness, given, left], capture_output=True, text=True)
        if p.returncode or p.stdout != f'{count} cases\n':
            sys.exit(f'{name}: the harness failed: {p.stdout}{p.stderr}')
        out = left.read_bytes()
        both = [c + list(struct.unpack_from('<18Q', out, 144 * i)) for i, c in enumerate(cases)]
        given.unlink(), left.unlink()
        return [sum(n << 64 * i for i, n in enumerate(c)) for c in both]

    def project(folder, model):
        """A project whose modules are lists of cases, over the model's folder."""
        shutil.rmtree(folder, ignore_errors=True)
        (folder / 'src').mkdir(parents=True)
        text = (MODEL / 'antt-project.json').read_text()
        mounts = dict(re.findall(r'"([^"]+)": "(\.\.[^"]+)"', text))
        lines = ',\n'.join(f'    "{n}": "{os.path.relpath((MODEL / p).resolve(), folder.resolve())}"' for n, p in mounts.items())
        lines += f',\n    "RattleArm64": "{os.path.relpath(model, folder.resolve())}"'
        (folder / 'antt-project.json').write_text(
            '{\n  "name": "Cases",\n  "mounts": {\n' + lines + '\n  },\n  "native-extensions": ["nat", "char", "string"]\n}\n')

    def evaluate(folder, module, cases):
        """What `tally` gives for these cases: counts of each answer, and the last that is wrong."""
        f = folder / f'src/{module}.antt'
        f.write_text('from Prim.Native.Nat use ℕ\nfrom RattleArm64.Compare use Tally, empty, tally\nfrom std.List use List, [], ◌∷◌\n\n'
                     'cases : List ℕ\ncases = [\n' + ',\n'.join(f'    {c:#x}' for c in cases) + '\n  ]\n\n'
                     'result : Tally\nunfolding cases tally\nresult = tally cases 0 empty\n')
        p = subprocess.run([*capped(4, 1200), a.antt, 'nf', '--whole', '--step-limit', '100000000000', f, 'result'],
                           capture_output=True, text=True)
        m = re.search(r'counts = (\d+); wrong = (\d+); answer = (\d+)', p.stdout)
        if p.returncode or not m:
            sys.exit(f'{module}: antt failed ({p.returncode}): {p.stdout[-1500:]}{p.stderr[-1500:]}')
        f.unlink()
        counts, first, answer = map(int, m.groups())
        return [counts >> 32 * k & 0xFFFFFFFF for k in range(5)], first, answer

    def compare(folder, name, cases):
        parts = [cases[k:k + CHUNK] for k in range(0, len(cases), CHUNK)]
        modules = [f'{name.title().replace("_", "")}{k}' for k in range(len(parts))]
        (folder / 'src/Lib.antt').write_text(''.join(f'pub mod {m}\n' for m in modules))
        total, wrong = [0] * 5, None
        with ThreadPoolExecutor(a.jobs) as pool:
            for part, (counts, first, answer) in zip(parts, pool.map(lambda x: evaluate(folder, *x), zip(modules, parts))):
                total = [x + y for x, y in zip(total, counts)]
                if answer:
                    wrong = wrong or (part[first], answer)
        return total, wrong

    failed = False
    if a.faults:
        for k, (module, old, new, family) in enumerate(FAULTS + OPEN):
            if a.families and family not in a.families:
                continue
            copy = a.work / 'fault'
            shutil.rmtree(copy, ignore_errors=True)
            shutil.copytree(MODEL, copy)
            text = (copy / 'antt-project.json').read_text()
            text = re.sub(r'"(\.\.[^"]+)"', lambda m: f'"{os.path.relpath((MODEL / m[1]).resolve(), copy)}"', text)
            (copy / 'antt-project.json').write_text(text)
            f = copy / f'src/{module}.antt'
            source = f.read_text()
            if source.count(old) != 1:
                sys.exit(f'fault {k}: its text is in the model {source.count(old)} times')
            f.write_text(source.replace(old, new))
            project(a.work / 'cases', copy)
            total, wrong = compare(a.work / 'cases', family, natively(family, a.count))
            caught = total[3] + total[4]
            is_open = k >= len(FAULTS)
            failed |= bool(caught) == is_open
            said = ('NO LONGER OPEN' if caught else 'open') if is_open else 'caught' if caught else 'MISSED'
            print(f'{said}: {family}: {caught} of {a.count} cases differ with: {new}', flush=True)
        sys.exit(failed)
    project(a.work / 'cases', MODEL)
    for name in a.families or FAMILIES:
        start = time.time()
        cases = natively(name, a.count)
        ran = time.time()
        total, wrong = compare(a.work / 'cases', name, cases)
        same, refused, missing, differ, faults = total
        failed |= bool(missing or differ or faults or same < a.count * 0.9 or sum(total) != a.count)
        stops = sum(c >> 64 * 12 & 1 for c in cases)
        print(f'{name}: {same} agree ({stops} of all by a fault), {refused} words refused, {missing} not modelled, {differ + faults} differ. '
              f'{ran - start:.1f} s native, {time.time() - ran:.1f} s in AnTT', flush=True)
        if wrong:
            c = wrong[0]
            print(f'  one of them ({wrong[1]}): word {c & 0xFFFFFFFF:#010x}, ' + ' '.join(f'{k}:{c >> 64 * k & M64:x}' for k in range(29)))
    sys.exit(failed)


main()
