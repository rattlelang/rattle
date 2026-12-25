#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Decides which jobs of checks.yml a change needs, from the paths that it touches.

  plan.py EVENT [BEFORE]           in a checkout of the change. BEFORE is the old tip, for a push.
  plan.py --paths EVENT [BEFORE]   prints the paths, one a line

Every job that may be left out gets a reason, and gate.py accepts no skipped job without one.
A path that no rule knows needs everything. The idea of planning from paths, with one job that
checks the plan, comes from rattle-foundation's CI.
"""
import json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCKS = ['rattle/logic/linux/table/model.lock', 'rattle/compiler/backend/refinement/model/source/model.lock']

# The first rule that matches a path decides. `mac`: the Mac job. `compiler`: build the compiler, then run the
# tests and proofs that the path reaches. `all`: run every one of them, since the compiler or the logic changes.
NOTHING, MAC, REACHED, ALL = (), ('mac',), ('compiler',), ('compiler', 'all')
RULES = [(re.compile(pattern), needs) for pattern, needs in [
    (r'docs/learn/', MAC),
    (r'rattle/compiler/proving/proof-terms/README\.md$', REACHED),  # a test reads it
    (r'.*\.md$', NOTHING),
    (r'(\.github|docs|skills)/|(LICENSE|NOTICE|\.gitignore|\.gitattributes)$', NOTHING),
    (r'antt/(docs|editors|bench|fixtures|mathlib|tools)/|antt/(crates|kernels)/(.*/)?tests/|antt/(devloop\.sh|rustfmt\.toml|LICENSE)$', MAC),
    (r'antt/', MAC + ALL),
    (r'x86-model/', NOTHING),  # but see `locked` below
    (r'rattle/(LICENSE|NOTICE|\.gitignore)$|rattle/docs/', NOTHING),
    (r'rattle/bootstrap/check-(cpu|stages)[^/]*$', NOTHING),  # the quick job runs these
    (r'rattle/(compiler|examples|tests|third_party|tools)/', REACHED),  # Bazel then says what they reach
    (r'rattle/', ALL),
]]
STAGE_1 = re.compile(r'rattle/(reference|bootstrap/(backend|proof|mounts|imports|skipped|uncompiled|modules\.sh|assemble\.sh))(/|$)')
OWN = re.compile(r'\.github/(workflows|ci)/')


def locked(root=ROOT):
    """The files of the processor model that Rattle uses. The rest of x86-model/ isn't built here."""
    return {'x86-model/' + line.split()[1] for lock in LOCKS for line in (root / lock).read_text().splitlines() if line.strip()}


def needs_of(path, model):
    if path in model:
        return ALL
    return next((needs for pattern, needs in RULES if pattern.match(path)), MAC + ALL)


def plan(changed, model=None):
    """`changed` is a list of paths, or None if everything has to run."""
    model = locked() if model is None else model
    found, notes = {}, []
    for path in changed or []:
        for need in needs_of(path, model):
            found.setdefault(need, re.sub(r'[^\w./+ -]', '?', path))  # it ends up in a table of the summary
    if changed is None:
        found = dict.fromkeys(['mac', 'compiler', 'all'], 'a run of everything')
    jobs = {'quick': {'run': True, 'why': 'always'}, 'antt': {'run': True, 'why': 'always'}}
    jobs['mac'] = {'run': 'mac' in found, 'why': found.get('mac', 'the change touches neither AnTT nor the course')}
    # A change to the checks can change what this job runs, so it is tried on the pull request that makes it.
    own = next((path for path in changed or [] if OWN.match(path)), None)
    jobs['tests'] = {'run': 'mac' in found or own is not None,
                     'why': found.get('mac') or (own and 'the change touches the checks') or 'the change touches neither AnTT, the course nor the checks'}
    if 'compiler' in found:
        notes.append('No job builds the compiler or runs its tests and proofs yet, so a green result says nothing about them.')
    if any(path.startswith('x86-model/') and path not in model for path in changed or []):
        notes.append('Files of x86-model/ that Rattle does not use were changed. No job builds or tests them.')
    if any(path.startswith('rattle/tests/outside/') for path in changed or []):
        notes.append('No job builds rattle/tests/outside.')
    if any(STAGE_1.match(path) for path in changed or []):
        notes.append('No job builds with the reference compiler that this changes. To try the change, build from source on x86-64 Linux.')
    if any(OWN.match(path) for path in changed or []):
        notes.append('This changes the checks themselves, and a pull request runs its own copy of them. Read those files with care.')
    return {'needs': sorted(found), 'jobs': jobs, 'notes': notes}


def git(*words):
    return subprocess.run(['git', *words], cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout.decode()


def changed_paths(event, before=''):
    """A pull request is checked out merged into its base, so the first parent is what it changes."""
    if event == 'pull_request':
        base = 'HEAD^1'
    elif event == 'push' and re.fullmatch('[0-9a-f]{40}', before) and before.strip('0'):
        try:
            git('fetch', '--quiet', '--depth=1', 'origin', before)
        except subprocess.CalledProcessError:
            return None
        base = before
    else:
        return None
    return [path for path in git('diff', '--name-only', '--no-renames', '-z', base, 'HEAD').split('\0') if path]


def main():
    if sys.argv[1] == '--paths':
        return print('\n'.join(changed_paths(*sys.argv[2:4])))
    result = plan(changed_paths(*sys.argv[1:3]))
    lines = [f'plan={json.dumps(result)}'] + [f'{job}={json.dumps(it["run"])}' for job, it in result['jobs'].items()]
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        out.write('\n'.join(lines) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
