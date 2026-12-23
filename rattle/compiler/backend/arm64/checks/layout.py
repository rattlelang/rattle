#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""layout.py RATTLE_FOLDER [model]: writes build/x86-model, build/call-table and build/mounts, as bootstrap/mounts/generate.sh
does, on a system without GNU tools. x86-model has to be beside RATTLE_FOLDER, as in a checkout.
With `model`, it leaves build/mounts out."""
import hashlib, os, re, shutil, subprocess, sys
from pathlib import Path

R = Path(sys.argv[1]).resolve()
MODEL, HERE, OUT = R.parent / 'x86-model', R / 'bootstrap/mounts', R / 'build/mounts'
for name in ('x86-model', 'call-table', 'mounts'):
    shutil.rmtree(R / 'build' / name, ignore_errors=True)


def split(text):
    """A file's license header, and what follows it, which is what the locks' sums are of."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if (i == 0 and not line.startswith('-- Copyright ')) or not re.match(r'--( [^\r]*)?$', line):
            break
        if re.match(r'-- (SPDX-License-Identifier: |Modified by )', line):
            return ''.join(lines[:i + 1]), ''.join(lines[i + 1:])
    return '', text


def write_locked(lock, out, place, edit, headers):
    for line in (R / lock).read_text().splitlines():
        total, file = line.split()
        header, body = split((MODEL / file).read_text())
        if hashlib.sha256(body.encode()).hexdigest() != total:
            sys.exit(f'{file} in the model of x86 differs from {lock}')
        to = out / place(file)
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_text(edit(body))
        with open(headers, 'a') as h:
            h.write(f'{place(file)}:\n{header}\n')


model, table = R / 'build/x86-model', R / 'build/call-table'
model.mkdir(parents=True)
write_locked('compiler/backend/refinement/model/source/model.lock', model,
             lambda f: f.split('/')[0] + '/' + f.split('/', 3)[3], lambda s: s, model / 'HEADERS')
(table / 'src').mkdir(parents=True)
write_locked('logic/linux/table/model.lock', table / 'src', lambda f: f.split('/', 3)[3],
             lambda s: re.sub(r'\bX86(User)?\.([A-Z])', r'RattleCallTable.\2', s), table / 'HEADERS')
for line in (R / 'logic/linux/table/model.lock').read_text().splitlines():
    parent = table / 'src'
    for part in line.split()[1].split('/', 3)[3].removesuffix('.antt').split('/'):
        lib = parent / 'Lib.antt'
        has = lib.read_text().splitlines() if lib.exists() else []
        if not Path(f'{parent}.antt').exists() and f'pub mod {part}' not in has:
            lib.write_text('\n'.join(has + [f'pub mod {part}']) + '\n')
        parent /= part

if sys.argv[2:] == ['model']:
    sys.exit()
folder, types, consts = {}, {}, {}
for line in (HERE / 'sources').read_text().splitlines():
    crate, kind, path, *names = line.split()
    if kind == 'folder': folder[crate] = path
    if kind == 'types': types.setdefault(crate, []).append((path, names[0]))
    if kind == 'constants': consts.setdefault(crate, []).append(path)
library = {}
for top in ('logic', 'compiler', 'antt/lib', 'antt/port'):
    for at, folders, files in os.walk(R / top, followlinks=True):
        if 'antt-project.json' in files and 'tests' not in Path(at).relative_to(R).parts:
            library[re.search(r'"name": *"([^"]*)', (Path(at) / 'antt-project.json').read_text())[1]] = at


def prefix(file):
    return '' if file == 'src/lib.rt' else file.removeprefix('src/').removesuffix('.rt').replace('/', '-') + '-'


known = {}


def constants(before, file):
    text = re.sub(r' as [a-z0-9]+', '', file.read_text())
    out = ''
    for name, value in re.findall(r'^(?:pub )?const ([A-Z0-9_]+): u[a-z0-9]+ = (.*);$', text, re.M):
        for kind, bits in (('u32', 32), ('i32', 31), ('i64', 63)):
            value = value.replace(f'{kind}::MAX', str(2 ** bits - 1))
        value = re.sub(r'(?<=[0-9a-f])_(?=[0-9a-f])', '', value).replace('/', '//')
        if not re.fullmatch(r'[A-Za-z0-9_ ()<*/+-]+', value): sys.exit(f"{file}: can't compute {name}")
        known[name] = eval(value, {'__builtins__': {}}, known)
        out += f'\nabbrev pub {before}{name} : ℕ\n{before}{name} = {known[name]}\n'
    return out


# BSD's awk wants brackets here that GNU's does without.
AWK = (HERE / 'types.awk').read_text()
for old, new in (('kind[name] == "enum" ? "data" : "record"', '(kind[name] == "enum" ? "data" : "record")'), ('/{[^}]*$/', '/[{][^}]*$/')):
    if AWK.count(old) != 1: sys.exit(f'types.awk has changed: {old}')
    AWK = AWK.replace(old, new)


def types_of(crate):
    own = HERE / f'stand-ins/{crate}/types.antt'
    own = own.read_text().splitlines(keepends=True) if own.exists() else []
    is_import = lambda l: re.match('(from|use) ', l)
    text = 'from Prim.Native.Nat use ℕ\nfrom RattleIntegers.Integer use ℤ\nfrom std.Bool use Bool\nfrom std.List use List\n'
    text += ''.join(l for l in own if is_import(l))
    source = ''.join(f'#file {prefix(f)}. {n}\n' + (R / folder[crate] / f).read_text() for f, n in types.get(crate, []))
    text += subprocess.run(['awk', AWK], input=source, capture_output=True, text=True, check=True).stdout
    text += ''.join(l for l in own if not is_import(l))
    constants('', R / 'compiler/limits/src/lib.rt')
    return text + ''.join(constants(prefix(f), R / folder[crate] / f) for f in consts.get(crate, []))


def locate(crate, path):
    places = [HERE / f'stand-ins/{crate}/specs/{path}.antt', R / folder[crate] / f'specs/{path}.antt']
    if path.startswith('Lemmas/'): places.append(R / folder[crate] / f'lemmas/{path[7:]}.antt')
    return next((p for p in places if p.is_file()), None)


seen = {}


def add(crate, names):
    if crate not in folder: sys.exit(f'{crate} has no folder in bootstrap/mounts/sources')
    path = file = None
    for part in names:
        it = f'{path}/{part}' if path else part
        if not (found := locate(crate, it)): break
        path, file = it, found
    if not file or (crate, path) in seen: return
    seen[crate, path] = file
    text = file.read_text()
    for other, rest in re.findall(r'\bRattle\.([a-z0-9_]+)\.specs((?:\.[A-Za-z0-9]+)*)', text):
        add(other, rest.split('.')[1:])
    for name in re.findall(r'^(?:pub )?mod (\w+)(?: +--.*)?$', text, re.M):
        add(crate, path.split('/') + [name])


sys.setrecursionlimit(20000)
for line in (HERE / 'modules').read_text().splitlines():
    if line and not line.startswith('#'):
        crate, *names = line.split('.')
        add(crate, names)
only_declare = {}
for (crate, path), file in seen.items():
    to = OUT / crate / f'src/specs/{path}.antt'
    to.parent.mkdir(parents=True, exist_ok=True)
    to.symlink_to(os.path.relpath(file, to.parent))
    while path is not None:
        parent, _, name = path.rpartition('/')
        if not parent or (crate, parent) not in seen:
            only_declare.setdefault((crate, f'specs/{parent}' if parent else 'specs'), set()).add(name)
        path = parent or None
for (crate, parent), names in only_declare.items():
    (OUT / crate / f'src/{parent}.antt').write_text(''.join(f'pub mod {n}\n' for n in sorted(names)))


def project(src, name, first, up='../../../'):
    text = '\n'.join(f.read_text() for f in src.rglob('*.antt'))
    used = {m for m in re.findall(r'\bRattle\.[a-z0-9_]+(?=\.)', text)}
    used |= set(re.findall(r'\b(Rattle[A-Za-z0-9]+|X86|X86User|std|native|text|reals|mathlib|seplogic)\.[A-Z]', text))
    lines = [f'    "{first}": "."'] if first else []
    for it in sorted(used):
        if it.startswith('Rattle.'):
            if it != first: lines.append(f'    "{it}": "../{it[7:]}"')
        elif it in library: lines.append(f'    "{it}": "{up}{os.path.relpath(library[it], R)}"')
    return f'{{\n  "name": "{name}",\n  "mounts": {{\n' + ',\n'.join(lines) + '\n  },\n  "native-extensions": ["nat", "char", "string"]\n}\n'


for crate in sorted(folder):
    src = OUT / crate / 'src'
    src.mkdir(parents=True, exist_ok=True)
    if crate in types or crate in consts: (src / 'types.antt').write_text(types_of(crate))
    (src / 'Lib.antt').write_text(''.join(f'pub mod {f.stem}\n' for f in sorted(src.glob('*.antt'))))
    (src.parent / 'antt-project.json').write_text(project(src, f'Mounted_{crate}', f'Rattle.{crate}'))
src = OUT / 'listing/src'
src.mkdir(parents=True)
(src / 'Listing.antt').symlink_to('../../../../bootstrap/mounts/listing/Listing.antt')
for name in ('Inputs', 'Launch', 'Routines', 'Vdso'):
    text = (R / folder['runtime'] / f'specs/{name}.antt').read_text()
    text = re.sub(r'Rattle\.assembler\.specs\.Assembler\b', 'RattleListing.Listing', text)
    (src / f'{name}.antt').write_text(text.replace('Rattle.runtime.specs.', 'RattleListing.'))
(src / 'Lib.antt').write_text(''.join(f'pub mod {n}\n' for n in ('Inputs', 'Launch', 'Listing', 'Routines', 'Vdso')))
runtime = (OUT / 'runtime/antt-project.json').read_text().replace('Mounted_runtime', 'RattleListing')
(src.parent / 'antt-project.json').write_text(re.sub(r'.*"Rattle.runtime".*\n', '', runtime))
print(f'{len(seen)} modules in {OUT}')
