#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""breaks.py CHECKOUT: each of these edits to CHECKOUT/armed must be refused, by the assembler's lemmas or by the model's
instance. ANTT is the checker, and JOBS its threads."""
import os, re, subprocess, sys
T=sys.argv[1].rstrip('/')+'/'
A=T+'armed/compiler/backend/x86/assembler/'
O=T+'armed/compiler/backend/object/'
L=A+'lemmas/'
S=A+'specs/'
# Each case is a name and its edits. Where a lemma writes out what the edited line gives, that copy changes with it. So
# what refuses the case is a proof about what the words do, and not that two copies differ.
CASES=[
 ('a jump may go twice as far',(S+'Here.antt','(target < place + 2 ^ 27) × (place < target + 2 ^ 27)','(target < place + 2 ^ 28) × (place < target + 2 ^ 27)')),
 ('code may be twice as long',(S+'Here.antt','SIZE_LIMIT = 2 ^ 27 - 3','SIZE_LIMIT = 2 ^ 28 - 3')),
 ('a label may be anywhere',(S+'Here.antt','(offset < 2 ^ 27) × (offset % 4 ≡ 0)','(offset < 2 ^ 27) × (offset % 2 ≡ 0)')),
 ('any number of bytes',(S+'Here.antt','CanAdd size = size % 4 ≡ 0','CanAdd size = size % 2 ≡ 0')),
 ('a branch counts from its end',(O+'specs/Code.antt','field_value Branch place target = 0x14000000 + distance place target / 4 % 2 ^ 26','field_value Branch place target = 0x14000000 + distance (place + 4) target / 4 % 2 ^ 26')),
 ('an address counts from its start',
  (O+'specs/Code.antt','let value = distance (place + 16) target in','let value = distance place target in'),
  (O+'specs/Code.antt','field_value field place target = distance','field_value Moves place target = distance place target\nfield_value field place target = distance'),
  (O+'lemmas/Relocate.antt','(distance (place + 16) target % 2 ^ 16)','(distance place target % 2 ^ 16)'),
  (O+'lemmas/Relocate.antt','(distance (place + 16) target / 2 ^ 16)','(distance place target / 2 ^ 16)')),
 ('an address counted from the wrong instruction',
  (S+'Lowering.antt','Inst.Address first (pos 8)','Inst.Address first (pos 12)'),
  (L+'Fills.antt','high_word gap, 0x10000050, sum_word r','high_word gap, 0x10000070, sum_word r')),
 ('halves swapped',
  (S+'Lowering.antt','Inst.Move MoveOp.Movk w64 second (part distance 16) 16','Inst.Move MoveOp.Movk w64 second (part distance 0) 16'),
  (L+'Fills.antt','(encode (Inst.Move MoveOp.Movk w64 second (part gap 16) 16)','(encode (Inst.Move MoveOp.Movk w64 second (part gap 0) 16)')),
 ('a call pushes nothing',
  (S+'Lowering.antt','also push_link (jump distance)','also [] (jump distance)'),
  (L+'Fills.antt','front = [ 0x10000070, 0xF81F8C90 ];','front = [];'),
  (L+'Fills.antt','lead Call = 8','lead Call = 0')),
 ('refused code can be loaded',(S+'Here.antt','CanReach Near _ _ = ⊥','CanReach Near _ _ = Unit')),
 ('less room than an instruction takes',(S+'Writes.antt','MAX_BYTES = 128','MAX_BYTES = 64')),
 ('a word for what has none',(S+'Translated.antt','are_words _ = false','are_words _ = true')),
 ('code at any address',
  (S+'Translated.antt','eqb (address % 4) 0 && ','eqb (address % 2) 0 && '),
  (L+'Emits.antt','(rw (can_start, has_words) refl);','(let even : from % 2 ≡ 0 = omega only can_start in rw (even, has_words) refl);')),
 ('a return address one word early',
  (S+'Lowering.antt','Inst.Address first (pos 12)','Inst.Address first (pos 8)'),
  (L+'Fills.antt','front = [ 0x10000070, 0xF81F8C90 ];','front = [ 0x10000050, 0xF81F8C90 ];')),
 ('a condition whose test forgets equality',
  (S+'Lowering.antt','opposite Above = some Cond.Ls','opposite Above = some Cond.Cc'),
  (L+'Fills.antt','front = [ 0x54000049 ];','front = [ 0x54000043 ];')),
 ('an atomic load that is a plain one',
  (S+'Translated.antt','words_for true i = lower_atomic i','words_for true i = lower i'),
  (L+'Sizes.antt','is_brief true i = omega only (given_size (lower_atomic i), few_atomic i)','is_brief true i = omega only (given_size (lower i), few i)')),
]
def check():
    out=''
    bad=False
    for d,a in ((T+'armed/build/trial-mounts','assembler'),(T+'armed/compiler/backend/arm64/trial','.')):
        r=subprocess.run([os.environ.get('ANTT','antt'),'check','-j',os.environ.get('JOBS','3'),a],cwd=d,capture_output=True,text=True)
        out+=r.stdout+r.stderr; bad|=r.returncode==1
        if r.returncode not in (0,1): sys.exit(out[-800:])
    return bad,out
bad,out=check()
if bad: sys.exit('refused as it is: '+out[-800:])
print('accepted as it is',flush=True)
failed=0
only=sys.argv[2:]
for name,*edits in CASES:
    if only and name not in only: continue
    before={f:open(f).read() for f,_,_ in edits}; now=dict(before)
    for f,old,new in edits:
        assert now[f].count(old)==1,(name,old,now[f].count(old)); now[f]=now[f].replace(old,new)
    try:
        for f in now: open(f,'w').write(now[f])
        ok,out=check()
    finally:
        for f in before: open(f,'w').write(before[f])
    failed+=not ok
    where=re.findall(r'(\w+)\.antt:\d+:\d+: (?!DependsOn)([A-Z]\w+): in `([^`]+)`',out)
    print('refused' if ok else 'ACCEPTED',name+':',', '.join(dict.fromkeys(f'{a}.{c} ({b})' for a,b,c in where))[:400],flush=True)
sys.exit(failed)
