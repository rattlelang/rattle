#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Lays out crates' specs as libraries that plain antt can load, in build/trial-mounts: the modules named, and all
that they use.

  python3 mounts.py RATTLE_FOLDER CRATE.MODULE...

It does for a few crates what bootstrap/mounts/generate.sh does for the bootstrap, without GNU tools. Specs are links to
the crates' own files. Types are translated from the crates' source, as bootstrap/mounts/types.awk does."""
import json, os, re, shutil, sys
from pathlib import Path

R = Path(sys.argv[1]).resolve()
OUT = R / 'build/trial-mounts'
FOLDER, TYPES = {}, {}
for line in (R / 'bootstrap/mounts/sources').read_text().splitlines():
    crate, kind, path, *_ = line.split()
    if kind == 'folder':
        FOLDER[crate] = path
    if kind == 'types':
        TYPES.setdefault(crate, []).append(path)
FOLDER['arm64'] = 'compiler/backend/arm64/encode'
TYPES['arm64'] = ['src/lib.rt']
FOLDER['table_listings'] = 'compiler/backend/abi/tables/listings'
TYPES['table_listings'] = ['line.rt']
# Crates that the bootstrap doesn't mount, by their names in the BUILD files.
for b in sorted((R / 'compiler').rglob('BUILD.bazel'), key=lambda b: ('tests' in b.parts, b)):
    for name in re.findall(r'rattle_library\(\s*name = "([a-z0-9_]+)"', b.read_text()):
        if name not in FOLDER:
            FOLDER[name] = str(b.parent.relative_to(R))
            TYPES[name] = [str(f.relative_to(b.parent)) for f in sorted((b.parent / 'src').rglob('*.rt'))]
ROOTS = [tuple(x.split('.', 1)) for x in sys.argv[2:]]
ROOTS = [(c, p.replace('.', '/')) for c, p in ROOTS]
STAND = R / 'bootstrap/mounts/stand-ins'

library = {}
for top in ('logic', 'compiler', 'antt/lib', 'antt/port'):
    for f in sorted((R / top).rglob('antt-project.json')):
        if 'tests' not in f.parts:
            library[json.loads(f.read_text())['name']] = f.parent
seen = {}


def locate(crate, path):
    for f in (STAND / crate / 'specs' / f'{path}.antt', R / FOLDER[crate] / 'specs' / f'{path}.antt'):
        if f.is_file():
            return f
    if path.startswith('Lemmas/'):
        f = R / FOLDER[crate] / 'lemmas' / f'{path[7:]}.antt'
        if f.is_file():
            return f


def add(crate, names):
    if crate not in FOLDER:  # the standard library's, which plain antt can't load
        return
    path = file = None
    for part in names:
        it = f'{path}/{part}' if path else part
        found = locate(crate, it)
        if not found:
            break
        path, file = it, found
    if file and (crate, path) not in seen:
        seen[crate, path] = file
        text = file.read_text()
        for m in sorted(set(re.findall(r'\bRattle\.([a-z0-9_]+)\.specs((?:\.[A-Za-z0-9]+)*)', text))):
            add(m[0], [x for x in m[1].split('.') if x])
        for m in re.findall(r'^(?:pub )?mod (\w+)(?: +--.*)?$', text, re.M):
            add(crate, path.split('/') + [m])


class Untranslated(Exception):
    pass


def sources(crate):
    return [('' if f in ('src/lib.rt', 'line.rt') else f[4:-3].replace('/', '-') + '-', (R / FOLDER[crate] / f).read_text())
            for f in TYPES.get(crate, []) if (R / FOLDER[crate] / f).is_file()]


def names_of(crate, memo={}):
    """What other crates call the types of this one, and those that are only another name for a number."""
    if crate not in memo:
        found, numbers, variants = {}, {}, set()
        for prefix, text in sources(crate):
            text = re.sub(r'//.*', '', text)
            for kind, name, body in re.findall(r'^pub (enum|struct) (\w+)(?:<\w+>)? \{\n(.*?)^\}', text, re.M | re.S):
                found[name] = prefix + name
                if kind == 'enum':
                    variants |= set(re.findall(r'^    (\w+)', body, re.M))
            for name in re.findall(r'^pub type (\w+) = u\w+;', text, re.M):
                numbers[name] = 'ℕ'
            for name, value in re.findall(r'^impl Model for (\w+) \{\s*ghost Value = \{ (.*?) \};', text, re.M | re.S):
                if value in ('ℕ', 'List ℕ', 'Bytes'):
                    numbers[name] = {'Bytes': 'List ℕ'}.get(value, value)
        own = {n: p + ('-Type' if n in variants else '') for n, p in found.items()}
        memo[crate] = own, numbers
    return memo[crate]


def translate(files, crate=None, imports=None):
    """The enums and structs of these files as AnTT types, each after those it uses."""
    types, variants = {}, set()
    outside, numbers = {}, {'SharedBytes': 'List ℕ'}
    if crate:
        numbers.update(names_of(crate)[1])
        for _, text in files:
            for other, what in re.findall(r'^(?:pub )?use (\w+)::(.*?);', text, re.M | re.S):
                other = {'crate': crate}.get(other, other)
                if other in FOLDER and other != crate:
                    own, theirs = names_of(other)
                    for word in re.findall(r'\w+', what):
                        if word in theirs:
                            numbers.setdefault(word, theirs[word])
                        elif word in own:
                            outside.setdefault(word, (other, own[word]))
    for prefix, text in files:
        text = re.sub(r'//.*', '', text)
        text = re.sub(r'#\[[^\]]*\]', '', text)
        for kind, name, parameter, body in re.findall(r'^pub (enum|struct) (\w+)(?:<(\w+)>)? \{\n(.*?)^\}', text, re.M | re.S):
            types[name] = (kind, prefix + name, parameter, re.sub(r'\bpub ', '', body))
            if kind == 'enum':
                variants |= set(re.findall(r'^    (\w+)', body, re.M))
    called = {n: t[1] + ('-Type' if t[1] in variants else '') for n, t in types.items()}

    def term(t):
        t = t.strip()
        if re.fullmatch(r'u(\d+|size)', t):
            return 'ℕ'
        if re.fullmatch(r'i(\d+|size)', t):
            return 'ℤ'
        t = re.sub(r"^&('\w+ )?", '', t)
        m = re.fullmatch(r'\[(.*)\]', t)
        if m:
            return f'List ({term(m[1])})'
        m = re.fullmatch(r'(\w+)(?:<(.*)>)?', t)
        if not m:
            raise Untranslated(t)
        if m[1] == 'Vec':
            return f'List ({term(m[2])})' if ' ' in term(m[2]) else 'List ' + term(m[2])
        if m[1] == 'Option':
            return f'Option ({term(m[2])})'
        if m[1] in ('Box', 'Rc', 'Arc'):
            return term(m[2])
        if m[2] and m[1] in called:
            return f'({called[m[1]]} {term(m[2])})'
        if t not in called and t in numbers:
            return f'({numbers[t]})' if ' ' in numbers[t] else numbers[t]
        if t not in called and t in outside:
            other, name = outside[t]
            imports.add(f'from Rattle.{other}.types use {name} as {other}-{name}')
            return f'{other}-{name}'
        return {'bool': 'The-Bool', 'ItemId': 'ℕ'}.get(t) or called.get(t) or ('the-' + t if t in variants else t)

    fields = lambda text: [(a, term(b)) for a, b in re.findall(r'(\w+): ([^,\n]+)', text)]
    out, done = [], set()

    def emit(name):
        if name in done:
            return
        done.add(name)
        kind, _, parameter, body = types[name]
        for word in re.findall(r'\w+', re.sub(r'^    \w+', '', body, flags=re.M)):
            if word in types:
                emit(word)
        out.append(f"\npub {'data' if kind == 'enum' else 'record'} {called[name]}" +
                   (f' ({parameter} : Type 0)' if parameter else '') + ' : Type 0 where')
        own = called[name] + (f' {parameter}' if parameter else '')
        if kind == 'struct':
            out.extend(f'  pub {a} : {b}' for a, b in fields(body))
            return
        for v, named, plain in re.findall(r'^    (\w+)(?:\s*\{(.*?)\}|\((.*?)\))?(?: = \d+)?,', body, re.M | re.S):
            parts = [f'({a} : {b})' for a, b in fields(named)] if named else [term(t) for t in plain.split(',') if t.strip()]
            out.append(f"  {v} : {''.join(p + ' → ' for p in parts)}{own}")
    for name in types:
        size = len(out)
        try:
            emit(name)
        except Untranslated as it:
            del out[size:]
            done.discard(name)
            print(f'  left out {called[name]}: {it}', file=sys.stderr)
    return '\n'.join(out) + '\n'


def constants(text):
    """The unsigned constants of a file, computed."""
    known, out = {f'{t}{b}::MAX': 2 ** (b - (t == 'i')) - 1 for t in 'ui' for b in (8, 16, 32, 64)}, ''
    text = re.sub(r'//.*', '', text)
    for name, value in re.findall(r'^(?:pub )?const ([A-Z0-9_]+): u\w+ = (.*?);', text, re.M | re.S):
        value = re.sub(r' as \w+', '', value)
        value = re.sub(r'\w+::MAX', lambda m: str(known[m[0]]), value).replace('/', '//')
        if not re.fullmatch(r'[\w\s()<*/+-]+', value):
            sys.exit(f"can't compute {name}")
        known[name] = eval(value, {'__builtins__': {}}, known)
        out += f'\nabbrev pub {name} : ℕ\n{name} = {known[name]}\n'
    return out


for crate, module in ROOTS:
    add(crate, module.split('/'))
shutil.rmtree(OUT, ignore_errors=True)
used = {c for c, _ in seen} | {'limits'}
model = os.environ.get('X86_MODEL')
if model:
    library['X86'], library['X86User'] = Path(model) / 'x86', Path(model) / 'x86-user'
uses = lambda text: set(re.findall(r'\bRattle\.([a-z0-9_]+)\.', text))
for file in seen.values():
    used |= {c for c in re.findall(r'\bRattle\.([a-z0-9_]+)\.', file.read_text()) if c in FOLDER}
for crate in sorted(used):
    src = OUT / crate / 'src'
    (src / 'specs').mkdir(parents=True)
    texts, parents = [], {}
    for (c, path), file in seen.items():
        if c != crate:
            continue
        to = src / 'specs' / f'{path}.antt'
        to.parent.mkdir(parents=True, exist_ok=True)
        to.symlink_to(os.path.relpath(file, to.parent))
        texts.append(file.read_text())
        full = f'specs/{path}'
        while '/' in full:
            parent, name = full.rsplit('/', 1)
            if (c, parent[6:]) not in seen:
                parents.setdefault(parent, set()).add(name)
            full = parent
    for parent, names in parents.items():
        (src / f'{parent}.antt').write_text(''.join(f'pub mod {n}\n' for n in sorted(names)))
    if crate == 'limits':
        (src / 'types.antt').write_text('from Prim.Native.Nat use ℕ\n' + constants((R / FOLDER[crate] / 'src/lib.rt').read_text()))
    if crate in TYPES or (STAND / crate / 'types.antt').exists():
        own = STAND / crate / 'types.antt'
        own = own.read_text().splitlines() if own.exists() else []
        head = ['from Prim.Native.Nat use ℕ', 'from RattleIntegers.Integer use ℤ', 'from std.Bool use Bool as The-Bool', 'from std.List use List', 'from std.Option use Option']
        imports = set()
        made = translate(sources(crate), crate, imports)
        text = '\n'.join(head + sorted(imports) + [l for l in own if re.match('(from|use) ', l)]) + '\n' + made + \
            '\n'.join(l for l in own if not re.match('(from|use) ', l)) + '\n'
        (src / 'types.antt').write_text(text)
        texts.append(text)
    (src / 'Lib.antt').write_text(''.join(f'pub mod {f.stem}\n' for f in sorted(src.glob('*.antt')) if f.stem != 'Lib'))
    mounts = {f'Rattle.{crate}': '.'}
    whole = '\n'.join(texts)
    for other in sorted((uses(whole) & used) - {crate}):
        mounts[f'Rattle.{other}'] = f'../{other}'
    for name in sorted(set(re.findall(r'\b(Rattle[A-Za-z0-9]+|std|native|text|collections|seplogic|reals|mathlib|X86|X86User)\.[A-Z]', whole))):
        if name in library:
            mounts[name] = os.path.relpath(library[name], OUT / crate)
    (OUT / crate / 'antt-project.json').write_text(json.dumps(
        {'name': f'Mounted_{crate}', 'mounts': mounts, 'native-extensions': ['nat', 'char', 'string']}, indent=2) + '\n')
# Our encoder's proof that each word comes back to its instruction.
src = OUT / 'arm64_proofs/src'
(src / 'proofs').mkdir(parents=True)
for name in ('Numbers', 'Roundtrip'):
    to = src / f'proofs/{name}.antt'
    to.symlink_to(os.path.relpath(R / FOLDER['arm64'] / f'proofs/{name}.antt', to.parent))
(src / 'proofs.antt').write_text('pub mod Numbers\npub mod Roundtrip\n')
(src / 'Lib.antt').write_text('pub mod proofs\n')
(src.parent / 'antt-project.json').write_text(json.dumps(
    {'name': 'Mounted_arm64_proofs', 'mounts': {
        'Rattle.arm64.crate': '.', 'Rattle.arm64': '../arm64',
        **{name: os.path.relpath(library[name], src.parent) for name in ('RattleGenerated', 'RattleIntegers', 'std')}},
     'native-extensions': ['nat', 'char', 'string']}, indent=2) + '\n')
print(f'{len(seen)} modules in {OUT}')
