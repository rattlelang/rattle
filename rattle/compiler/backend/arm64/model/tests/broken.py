#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Shows that the proofs can fail: breaks a copy of the lowering or of the model, and AnTT has to refuse each.

  python3 -B broken.py --antt ANTT --work FOLDER [--capped CAPPED]"""
import argparse, os, re, shutil, subprocess, sys
from pathlib import Path

MODEL = Path(__file__).resolve().parent.parent
BREAKS = [
    ('Lowering', 'opposite Above = some Cond.Ls', 'opposite Above = some Cond.Cc', 'a condition whose test forgets equality'),
    ('Lowering', 'Inst.Address first (pos 12)', 'Inst.Address first (pos 8)', 'a return address one word early'),
    ('Lowering', '(negsuc 7)', '(negsuc 15)', 'a push of 16 bytes'),
    ('Lowering', '(pos (d + 4))', '(pos d)', 'a branch that counts from the wrong address'),
    ('Lowering', 'Inst.Select SelectOp.Csinc w64 first Reg.Zr Reg.Zr Cond.Cc', 'Inst.Select SelectOp.Csinc w64 first Reg.Zr Reg.Zr Cond.Cs',
     "an addition's carry the wrong way round"),
    ('Lowering', 'Inst.Move MoveOp.Movk w64 rd (part n 32) 32', 'Inst.Move MoveOp.Movk w64 rd (part n 32) 16', 'a constant with a part in the wrong place'),
    ('Lowering', 'load_of Bits32 = Access.Load32', 'load_of Bits32 = Access.Signed32To64', 'a load that extends the sign'),
    ('Lowering', 'cond (eqb (number r) 4) none', 'cond (eqb (number r) 99) none', 'a call through rsp after rsp has changed'),
    ('Lowering', 'first = Reg.X 16', 'first = Reg.X 15', 'a scratch register that the small machine uses'),
    ('Lowering', 'Inst.Select SelectOp.Csinc w64 first Reg.Zr Reg.Zr Cond.Cs', 'Inst.Select SelectOp.Csinc w64 first Reg.Zr Reg.Zr Cond.Cc',
     'a carry taken the wrong way round'),
    ('Lowering', 'shift_by Shl rd rn count = Inst.Field FieldOp.Ubfm w64 rd rn ((64 - count) % 64) (63 - count)',
     'shift_by Shl rd rn count = Inst.Field FieldOp.Ubfm w64 rd rn (64 - count) (63 - count)', 'a shift by 0 that takes one of 64'),
    ('Lowering', 'Inst.Field FieldOp.Bfm w64 (x r) first 0 7 ]', 'Inst.Field FieldOp.Ubfm w64 (x r) first 0 7 ]', 'a `Set` that clears the rest of its register'),
    ('Lowering', 'Inst.Select SelectOp.Csel w64 (x r) (x r) (x from) test', 'Inst.Select SelectOp.Csel w64 (x r) (x from) (x r) test', 'a `Cmov` that moves if the condition fails'),
    ('Lowering', 'first second Extend.Sxtw 0', 'first second Extend.Uxtw 0', 'an address in the code that is never behind'),
    ('Lowering', 'counter = record { n = 18 }', 'counter = record { n = 17 }', 'a count that writes half of ymm15'),
    ('Lowering', 'times first (x Rax) (x r), Inst.MultiplyHigh false (x Rdx) (x Rax) (x r),', 'Inst.MultiplyHigh false (x Rdx) (x Rax) (x r), times first (x Rax) (x r),',
     'a product of rdx that reads rdx after writing it'),
    ('Lowering', 'Inst.AddCarry AddOp.Adds w64 (x Rdx) (x Rdx) (x Rdx)', 'Inst.AddCarry AddOp.Add w64 (x Rdx) (x Rdx) (x Rdx)', 'a long division that loses the 65th bit'),
    ('Lowering', 'Inst.Move MoveOp.Movz w64 first 64 0', 'Inst.Move MoveOp.Movz w64 first 63 0', 'a long division of 63 bits'),
    ('Lowering', 'copy second by', 'copy first by', 'a divisor in the wrong register'),
    ('Lowering', 'some (divide TwoOp.Sdiv (x r))', 'some (divide TwoOp.Udiv (x r))', 'a signed division without signs'),
    ('Lowering', 'Inst.Field FieldOp.Ubfm w64 second (x Rax) 0 (last_of w)', 'Inst.Field FieldOp.Ubfm w64 second (x Rax) 0 63', 'a compare and swap that compares all of rax'),
    ('Lowering', 'Inst.CompareSwap (size_of w) (x Rax) (x r) first', 'Inst.CompareSwap (size_of w) (x r) (x Rax) first', 'a compare and swap with its operands exchanged'),
    ('Lowering', 'size_of Bits32 = Size.B4', 'size_of Bits32 = Size.B8', 'an atomic access that is too wide'),
    ('Lowering', 'Inst.StoreRelease (size_of w) (x r) first', 'Inst.StoreRelease (size_of w) first (x r)', 'an atomic store of its address'),
    ('Arithmetic', 'c = leb (2 ^ bits) (a + b + carry);', 'c = ltb (2 ^ bits) (a + b + carry);', 'a processor with a wrong carry'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--antt', required=True)
    ap.add_argument('--work', required=True, type=Path)
    ap.add_argument('--capped', default='')
    a = ap.parse_args()
    copy = a.work.resolve() / 'broken'

    def check(change=None):
        """How many declarations AnTT refuses, with those that rest on them."""
        shutil.rmtree(copy, ignore_errors=True)
        shutil.copytree(MODEL, copy)
        project = copy / 'antt-project.json'
        project.write_text(re.sub(r'"(\.\.[^"]+)"', lambda m: f'"{os.path.relpath((MODEL / m[1]).resolve(), copy)}"', project.read_text()))
        if change:
            f = copy / f'src/{change[0]}.antt'
            text = f.read_text()
            if text.count(change[1]) != 1:
                sys.exit(f'the text to break is there {text.count(change[1])} times: {change[1]}')
            f.write_text(text.replace(change[1], change[2]))
        p = subprocess.run([*([a.capped, '-m', '5', '-t', '1200'] if a.capped else []), a.antt, 'check', '-j', '2', '.'],
                           cwd=copy, capture_output=True, text=True)
        m = re.search(r'library `RattleArm64`:.*? (\d+) declaration\(s\) admitted, (\d+) not', p.stdout + p.stderr)
        if not m:
            sys.exit(f'antt gave no summary: {(p.stdout + p.stderr)[-800:]}')
        where = sorted(set(re.findall(r'src/(\S+?)\.antt:\d+:\d+: \w+: in `([^`]+)`', p.stdout + p.stderr)))
        return p.returncode, int(m[2]), ', '.join(n for _, n in where[:3])

    code, refused, _ = check()
    if code or refused:
        sys.exit(f'the proofs fail as they are: {refused} refused')
    failed = False
    for change in BREAKS:
        code, refused, where = check(change)
        failed |= not (code and refused)
        print(f'{"refused" if code and refused else "ACCEPTED"}: {change[3]} ({refused} declarations not admitted, first in {where})', flush=True)
    sys.exit(failed)


main()
