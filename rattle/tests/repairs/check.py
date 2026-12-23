#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Checks the broken programs and proposed repairs with the compiler at build/rattle, through Bazel.

From rattle/, on x86-64 Linux:

  python3 tests/repairs/check.py [--report FILE] [NAME...]    every version of each program
  python3 tests/repairs/check.py --try FILE NAME              one proposed repair of NAME's broken.rt

The first form exits with 0 only if, for each program, the proof accepts src/lib.rt and other.rt, and refuses
broken.rt and each wrong-N.rt with exactly the open goals that cases.json lists.
The second exits with 0 if the repair is accepted, 1 if it isn't, and 2 if it changes more than one function's body.
A crash, a timeout, a missing result or an error in the source is never an acceptance, nor an expected refusal.
"""
import argparse, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATTLE = HERE.parents[1]
CASES = json.loads((HERE / 'cases.json').read_text())
REFUSAL = "has goals that its tactic doesn't prove"


def versions(name):
    """Each version's file, by the name of the version."""
    home = HERE / name
    wrong = sorted(home.glob('wrong-*.rt'))
    return {'correct': home / 'src/lib.rt', 'other': home / 'other.rt', 'broken': home / 'broken.rt'} | {f.stem: f for f in wrong}


def crate_files(name):
    """The files that no repair may change, by their paths in the program's folder."""
    home = HERE / name
    return {str(f.relative_to(home)): f for part in ('specs', 'proofs') for f in sorted((home / part).rglob('*.antt'))}


def split(text):
    """The source's lines before, inside and after the first function body whose braces stand on their own lines."""
    lines = text.rstrip('\n').split('\n')
    start = next(i for i, line in enumerate(lines) if line.strip() == '{')
    end = next(i for i in range(start + 1, len(lines)) if lines[i] == lines[start].replace('{', '}'))
    return lines[:start + 1], lines[start + 1:end], lines[end:]


def tampering(name, attempt):
    """Why an attempt changes more than the broken function's body, or None."""
    before, _, after = split((HERE / name / 'broken.rt').read_text())
    lines = attempt.rstrip('\n').split('\n')
    if len(lines) < len(before) + len(after) or lines[:len(before)] != before or lines[-len(after):] != after:
        return 'it changes something outside the function body'
    body = '\n'.join(lines[len(before):-len(after)])
    word = re.search(r'#|/\*|"|\b(unsafe|ghost|prove|assume|axiom|asm|extern|macro_rules|mod|impl)\b', re.sub(r'//.*', '', body))
    if word:
        return f'its body uses {word[0]!r}, which a person has to look at'
    depth = 0
    for c in re.sub(r"'(\\.|[^\\'])'", '', re.sub(r'//.*', '', body)):
        depth += (c == '{') - (c == '}')
        if depth < 0:
            return 'it closes the function early'
    return 'it leaves a brace open' if depth else None


def open_goals(output):
    """The goals that a refused proof leaves open, or None if the output shows any other kind of error.

    A goal that proofs/ answers itself is named by the place of the tactic that fails there.
    """
    goals = []
    for error in re.split(r'^(?=error)', output, flags=re.M)[1:]:
        place = re.search(r'^ +--> \S+/(proofs/\S+\.antt:\d+):\d+$', error, re.M)
        if REFUSAL in error.split('\n')[0]:
            goals += re.findall(r'^    goal (\S+), line \d+ :', error, re.M)
        elif place and re.search(r'found no proof|the goal does not follow', error.split('\n')[0]):
            goals.append(place[1])
        else:
            return None
    return goals or None


def outcome(accepted, failures):
    """What a build says of one crate, given each failed step's name, exit code and output."""
    if accepted and not failures:
        return {'verdict': 'accepted'}
    if len(failures) == 1 and failures[0][:2] == ('RattleTheorem', 1):
        goals = open_goals(failures[0][2])
        if goals:
            return {'verdict': 'refused', 'goals': goals, 'output': failures[0][2]}
    text = '\n'.join(f'{step} exited with {code}\n{output}' for step, code, output in failures)
    return {'verdict': 'error', 'output': text or 'The build gave no result for this crate.\n'}


def read_uri(file):
    uri = (file or {}).get('uri', '')
    path = Path(urllib.parse.unquote(urllib.parse.urlparse(uri).path))
    return path.read_text(errors='replace') if uri.startswith('file:') and path.is_file() else ''


def verify(runs, minutes=None):
    """Checks {key: (program, source)} in one build, and returns {key: outcome}.

    Each source gets a package of its own, with the program's specs, proofs and build file as they are here.
    """
    if not os.access(RATTLE / 'build/rattle', os.X_OK):
        sys.exit('build/rattle is missing. README.md in rattle/ says how to build it.')
    (RATTLE / 'build').mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='repairs-', dir=RATTLE / 'build'))
    events, labels = work / 'events.json', {}
    try:
        for i, (key, (name, source)) in enumerate(runs.items()):
            crate = work / str(i) / name
            (crate / 'src').mkdir(parents=True)
            (crate / 'src/lib.rt').write_text(source)
            shutil.copyfile(HERE / name / 'BUILD.bazel', crate / 'BUILD.bazel')
            for path, file in crate_files(name).items():
                (crate / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, crate / path)
            labels[key] = f'//{crate.relative_to(RATTLE)}:{name}'
        build = subprocess.Popen(
            ['bazel', 'build', '--keep_going', '--define', 'checked=off', '--disk_cache=', '--noremote_accept_cached',
             '--color=no', '--curses=no', f'--build_event_json_file={events}', *labels.values()],
            cwd=RATTLE, stdout=sys.stderr)
        try:
            build.wait(minutes and minutes * 60)
        except subprocess.TimeoutExpired:
            build.send_signal(signal.SIGINT)   # Bazel stops its actions before it ends.
            build.wait()
            print(f'The build took more than {minutes} minutes.', file=sys.stderr)
        accepted, failures = set(), {}
        for line in events.read_text().splitlines() if events.exists() else []:
            try:
                event = json.loads(line)
            except ValueError:   # The build stopped in the middle of a line.
                break
            for kind, about in event.get('id', {}).items():
                label = about.get('label', '').lstrip('@') if isinstance(about, dict) else ''
                if kind == 'targetCompleted' and event.get('completed', {}).get('success'):
                    accepted.add(label)
                elif kind == 'actionCompleted' and not event.get('action', {}).get('success'):
                    action = event.get('action', {})
                    text = read_uri(action.get('stdout')) + read_uri(action.get('stderr'))
                    failures.setdefault(label, []).append((action.get('type'), action.get('exitCode'), text))
        return {key: outcome(label in accepted, failures.get(label, [])) for key, label in labels.items()}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def judge(attempts, minutes=None):
    """Checks {key: (program, source)}, but gives those that change more than a body the verdict `tampered`."""
    reasons = {key: tampering(*attempt) for key, attempt in attempts.items()}
    fair = {key: attempt for key, attempt in attempts.items() if not reasons[key]}
    results = verify(fair, minutes) if fair else {}
    return {key: {'verdict': 'tampered', 'output': f'Not a repair: {why}.\n'} if why else results[key] for key, why in reasons.items()}


def wanted(name, version):
    if version in ('correct', 'other'):
        return {'verdict': 'accepted'}
    case = CASES[name] if version == 'broken' else CASES[name]['wrong'][version]
    return {'verdict': 'refused', 'goals': case['goals']}


def described(result):
    return result['verdict'] + (': ' + ', '.join(result['goals']) if 'goals' in result else '')


def check_all(names, report, minutes=None):
    """Checks every version, prints a line for each, and returns how many programs aren't as cases.json says."""
    runs = {(name, version): (name, file.read_text()) for name in names for version, file in versions(name).items()}
    results, bad = verify(runs, minutes), set()
    for (name, version), result in results.items():
        expected = wanted(name, version)
        # Every version has to pass the guard too, so that it doesn't refuse a fair repair.
        why = tampering(name, runs[name, version][1])
        ok = not why and result['verdict'] == expected['verdict'] and sorted(result.get('goals', [])) == sorted(expected.get('goals', []))
        print(f"{'ok ' if ok else 'BAD'} {name:<12} {version:<8} {described(result)}" + (f', but {why}' if why else ''))
        if not ok:
            bad.add(name)
            print(result.get('output', ''), end='', file=sys.stderr)
    counts = [sum(v.startswith(kind) for _, v in runs) for kind in ('correct', 'other', 'broken', 'wrong')]
    print(f'{len(names) - len(bad)} of {len(names)} programs as wanted '
          f'({counts[0] + counts[1]} valid versions, {counts[2]} broken, {counts[3]} wrong fixes)')
    if report:
        lines = {f'{name}/{version}': result for (name, version), result in results.items()}
        report.write_text(json.dumps({'setup': setup(), 'as_wanted': not bad, 'results': lines}, indent=1, ensure_ascii=False) + '\n')
    return len(bad)


def setup():
    """What a reader needs to repeat a result."""
    def said(*words):
        try:
            return subprocess.run(words, cwd=RATTLE, capture_output=True, text=True).stdout.strip()
        except OSError:
            return ''
    compiler = RATTLE / 'build/rattle'
    return {
        'revision': said('git', 'rev-parse', 'HEAD'),
        'changed_files': said('git', 'status', '--porcelain', '--', '.').splitlines(),
        'compiler_sha256': hashlib.sha256(compiler.read_bytes()).hexdigest() if compiler.is_file() else '',
        'bazel': said('bazel', '--version'),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--try', dest='attempt', type=Path, metavar='FILE')
    parser.add_argument('--report', type=Path, metavar='FILE', help='write every verdict and message here, as JSON')
    parser.add_argument('--minutes', type=float, help='stop the build after this long')
    parser.add_argument('names', nargs='*', metavar='NAME')
    options = parser.parse_args()
    unknown = [name for name in options.names if name not in CASES]
    if unknown:
        parser.error(f'no program is named {unknown[0]}')
    if not options.attempt:
        sys.exit(bool(check_all(options.names or sorted(CASES), options.report, options.minutes)))
    if len(options.names) != 1:
        parser.error('--try takes one NAME')
    result = judge({'attempt': (options.names[0], options.attempt.read_text())}, options.minutes)['attempt']
    print(described(result))
    print(result.get('output', ''), end='')
    sys.exit({'accepted': 0, 'tampered': 2}.get(result['verdict'], 1))


if __name__ == '__main__':
    main()
