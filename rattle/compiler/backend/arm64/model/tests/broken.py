#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Shows that the proofs can fail: breaks the lowering or the model, and the model's proofs have to refuse each.

  python3 -B broken.py [--antt ANTT] [--capped CAPPED]

It edits the tree that it is in and puts it back, so it runs only in the copy that `checks/check.sh swap` makes."""
import argparse, os, re, subprocess, sys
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
    ('Lowering', 'call_through (eqb (number r) 4) r', 'call_through (eqb (number r) 99) r', 'a call through rsp after rsp has changed'),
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
    ap.add_argument('--antt', default='antt')
    ap.add_argument('--capped', default='', help='a program that runs the checker within limits')
    a = ap.parse_args()
    if not (MODEL.parent / 'assembler/SWAPPED').exists():
        sys.exit('this edits the tree that it is in, and runs only in the copy that `check.sh swap` makes')
    specs = MODEL.parent.parent / 'x86/assembler/specs'

    def check():
        """Whether AnTT refuses the model as it is now, and where in its own files."""
        p = subprocess.run([*([a.capped, '-m', '5', '-t', '1200'] if a.capped else []), a.antt, 'check', '-j', os.environ.get('JOBS', '3'), '.'],
                           cwd=MODEL, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        out = p.stdout + p.stderr
        if 'checked together' not in out:
            sys.exit(f'antt gave no summary: {out[-800:]}')
        where = re.findall(r'^\./src/(\S+?)\.antt:\d+:\d+: (?!warning|note|DependsOn|Scope|Parse)(\w+): in `([^`]+)`', out, re.M)
        return p.returncode, list(dict.fromkeys(f'{f}.{name} ({kind})' for f, kind, name in where))

    code, where = check()
    if code:
        sys.exit(f'the proofs fail as they are: {where[:3]}')
    print('accepted as it is', flush=True)
    failed = 0
    for file, old, new, what in BREAKS:
        f = next(d / f'{file}.antt' for d in (MODEL / 'src', specs) if (d / f'{file}.antt').exists())
        text = f.read_text()
        if text.count(old) != 1:
            sys.exit(f'the text to break is there {text.count(old)} times: {old}')
        try:
            f.write_text(text.replace(old, new))
            code, where = check()
        finally:
            f.write_text(text)
        ok = code == 1 and bool(where)
        failed += not ok
        print(f'{"refused" if ok else "ACCEPTED"} {what}: {", ".join(where[:3])}', flush=True)
    sys.exit(bool(failed))


main()
