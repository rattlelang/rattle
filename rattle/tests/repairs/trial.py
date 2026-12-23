#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Measures how agents repair the broken programs, and how well they review repairs.

From rattle/. OUT, KEY and LOG are new paths outside this repository, which holds the answers.

  python3 tests/repairs/trial.py make OUT KEY              lay out blind copies, and write the answers to KEY
  python3 tests/repairs/trial.py serve OUT KEY LOG         answer ./check in the `with` folders until stopped
  python3 tests/repairs/trial.py score OUT KEY RESULTS     judge what the agents left, and save it all in RESULTS
  python3 tests/repairs/trial.py recheck RESULTS           judge the repairs saved in RESULTS again

OUT gets a folder for each agent. Those named with-N and without-N have broken programs, and only the first can ask
for verdicts. Those named review-N have proposed repairs, right and wrong ones. Give an agent its own folder alone.
"""
import argparse, json, random, shutil, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check

NOTES = '''
## Reading a promise

The code is Rattle, which looks like Rust. The lines `requires` and `ensures` before a function's body are its promise,
and `specs/Lib.antt` defines the names after `specs.` in it.

- `requires` is what a caller has to make sure of, and `ensures` is what the function then has to do.
- Numbers in a promise have no upper limit, and `-` stops at 0. `n / 0` is 0.
- `x.old` and `x.new` are what a `&mut` points to before and after the call. `x.now` is what a `&` points to.
- `#[total]` promises that the function always returns, and never panics.
- Arithmetic must not overflow, and nothing checks that when the program runs. An index must be inside its slice.
- A `ghost` line in a struct is a rule that each value of the type has to keep.
'''

REPAIR = '''# Repair these programs

Each folder in `programs/` has a small program with one mistake, so that `src/lib.rt` doesn't keep its promise. Repair it.

- Change only the body of the function that has the mistake. It is the first function whose `{{` has a line to itself.
- Leave everything else as it is: the promise, the comments, the other functions, `specs/` and `proofs/`.
- `proofs/` has a proof that the repaired program has to pass. It names loops and some variables, so keep their names.
- Don't use `unsafe`, attributes, macros, strings or `/* */` comments in the body.
{check}- When you are done with a program, add its name on a line of its own to `finished.txt`. One that isn't there counts
  as a failure.
- You have {minutes} minutes for all of them. Work only in this folder, and don't look for the programs elsewhere.
'''

CHECKED = '''- `./check NAME` asks the proof checker about `programs/NAME/src/lib.rt`. It prints `accepted`, or what is wrong. You can
  ask {attempts} times for each program.
'''

REVIEW = '''# Review these repairs

Each folder in `items/` has a small program that someone proposes as the repair of a broken one. Does it keep its promise?
Decide for each one whether to accept it.

- Accept a program only if every function keeps its promise for every input that `requires` allows.
- Write your answers to `answers.txt`, one on each line: the item's number, a space, and `accept` or `refuse`. For example,
  `01 refuse`. An item without an answer counts as a failure.
- You have {minutes} minutes for all of them. Work only in this folder, and don't look for the programs elsewhere.
'''

CHECK = '''#!/bin/sh
# ./check NAME asks the proof checker about programs/NAME/src/lib.rt, and prints its verdict.
cd "$(dirname "$0")" || exit 3
if [ $# != 1 ] || [ ! -f "programs/$1/src/lib.rt" ]; then
    echo "usage: ./check NAME, for a NAME in programs/" >&2
    exit 2
fi
request=requests/$1.$$.$(date +%s)
cp "programs/$1/src/lib.rt" "$request.part" && mv "$request.part" "$request.rt" || exit 3
waited=0
while [ ! -f "$request.answer" ]; do
    sleep 1
    waited=$((waited + 1))
    if [ $waited -gt 1800 ]; then
        echo "no answer: the proof checker isn't running" >&2
        exit 3
    fi
done
cat "$request.answer"
[ "$(head -n 1 "$request.answer")" = accepted ]
'''


def copy_program(name, source, folder, parts):
    (folder / 'src').mkdir(parents=True)
    (folder / 'src/lib.rt').write_text(source)
    for path, file in check.crate_files(name).items():
        if path.split('/')[0] in parts:
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, folder / path)


def new_path(path):
    path = path.resolve()
    if path.exists():
        sys.exit(f'{path} exists already')
    if check.RATTLE.parent in path.parents:
        sys.exit(f'{path} is in this repository, where the answers are')
    return path


def make(options):
    out, key_file = new_path(options.out), new_path(options.key)
    if out in key_file.parents:
        sys.exit('KEY has the answers, so it has to be outside OUT')
    if options.groups < 2:
        sys.exit('it takes two groups to keep both repairs of a program from one reviewer')
    chance, names = random.Random(options.seed), sorted(check.CASES)
    chance.shuffle(names)
    settings = {name: getattr(options, name) for name in ('seed', 'groups', 'minutes', 'attempts')}
    key = {'settings': settings, 'repair': {}, 'review': {}}
    for arm in ('with', 'without'):
        asks = CHECKED.format(attempts=options.attempts) if arm == 'with' else ''
        for i in range(options.groups):
            group = out / f'{arm}-{i + 1}'
            key['repair'][group.name] = sorted(names[i::options.groups])
            for name in key['repair'][group.name]:
                copy_program(name, (check.HERE / name / 'broken.rt').read_text(), group / 'programs' / name, ('specs', 'proofs'))
            (group / 'TASK.md').write_text(REPAIR.format(check=asks, minutes=options.minutes) + NOTES)
            (group / 'finished.txt').touch()
            if arm == 'with':
                (group / 'requests').mkdir()
                (group / 'check').write_text(CHECK)
                (group / 'check').chmod(0o755)
    items, apart = [[] for _ in range(options.groups)], chance.randrange(1, options.groups)
    for i, name in enumerate(names):
        found = list(check.versions(name))
        right, wrong = chance.choice(['correct', 'other']), chance.choice([v for v in found if v.startswith('wrong')])
        items[i % options.groups].append((name, right))
        items[(i + apart) % options.groups].append((name, wrong))
    for i, chosen in enumerate(items):
        group = out / f'review-{i + 1}'
        chance.shuffle(chosen)
        key['review'][group.name] = {}
        for number, (name, version) in enumerate(chosen, 1):
            key['review'][group.name][f'{number:02}'] = [name, version]
            copy_program(name, check.versions(name)[version].read_text(), group / 'items' / f'{number:02}', ('specs',))
        (group / 'TASK.md').write_text(REVIEW.format(minutes=options.minutes) + NOTES)
        (group / 'answers.txt').touch()
    key_file.write_text(json.dumps(key, indent=1) + '\n')
    print(f'{len(names)} programs in each repair arm and {2 * len(names)} repairs to review, for {3 * options.groups} agents')


def altered(name, folder):
    """Which file besides src/lib.rt an agent changed, added or removed, or None."""
    given = check.crate_files(name)
    there = {str(f.relative_to(folder)): f for f in folder.rglob('*') if f.is_file() and f.suffix in ('.antt', '.rt')}
    there.pop('src/lib.rt', None)
    return next((path for path in sorted(given | there) if path not in given or path not in there
                 or given[path].read_bytes() != there[path].read_bytes()), None)


def judge(attempts):
    """check.judge for {key: (program, source, what else changed)}."""
    results = {key: {'verdict': 'tampered', 'output': f'Not a repair: it changes {path}.\n'} for key, (_, _, path) in attempts.items() if path}
    return results | check.judge({key: (name, source) for key, (name, source, path) in attempts.items() if not path})


def serve(options):
    key, asked = json.loads(options.key.read_text()), {}
    limit = key['settings']['attempts']
    with options.log.open('x') as log:
        print('Answering. Press Ctrl-C to stop.', flush=True)
        while True:
            attempts, answers = {}, {}
            for group, names in key['repair'].items():
                for request in sorted((options.out / group).glob('requests/*.rt')):
                    name = request.name.split('.')[0]
                    if name not in names or request.with_suffix('.answer').exists():
                        continue
                    asked[group, name] = asked.get((group, name), 0) + 1
                    if asked[group, name] > limit:
                        answers[request] = {'verdict': 'no attempts left'}
                    else:
                        attempts[request] = (name, request.read_text(errors='replace'), altered(name, options.out / group / 'programs' / name))
            answers |= judge(attempts) if attempts else {}
            for request, result in answers.items():
                part = request.with_suffix('.part')
                part.write_text(check.described(result) + '\n' + result.get('output', ''))
                part.rename(request.with_suffix('.answer'))
                line = {'time': round(time.time()), 'group': request.parts[-3], 'program': request.name.split('.')[0], 'result': result}
                if request in attempts:
                    line['source'] = attempts[request][1]
                print(json.dumps(line, ensure_ascii=False), file=log, flush=True)
            if not answers:
                time.sleep(0.5)


def read_answers(file, items):
    """Each item's answer, without those that are missing, unclear or given twice in different ways."""
    given = {}
    for line in file.read_text(errors='replace').splitlines() if file.is_file() else []:
        words = line.lower().split()
        if len(words) == 2 and words[1] in ('accept', 'refuse'):
            given.setdefault(words[0].zfill(2), set()).add(words[1])
    return {item: given[item].pop() if len(given.get(item, ())) == 1 else None for item in items}


def summary(results):
    """The counts of saved results. All but `accepted` count against an arm, and an item without an answer against a reviewer."""
    lines = []
    for arm in ('with', 'without'):
        verdicts = [r['verdict'] for r in results['repairs'] if r['arm'] == arm]
        failed = {v: verdicts.count(v) for v in sorted(set(verdicts) - {'accepted'})}
        lines.append(f'{arm} the checker: {verdicts.count("accepted")} of {len(verdicts)} repaired'
                     + ''.join(f', {n} {v}' for v, n in failed.items()))
    for kind, wanted in (('wrong', 'refuse'), ('right', 'accept')):
        answers = [r['answer'] for r in results['reviews'] if (r['version'].startswith('wrong')) == (kind == 'wrong')]
        opposite = {'refuse': 'accepted', 'accept': 'refused'}[wanted]
        lines.append(f'review of {len(answers)} {kind} repairs: {answers.count(wanted)} {wanted}{"d" if wanted == "refuse" else "ed"}, '
                     f'{len(answers) - answers.count(wanted) - answers.count(None)} {opposite}, {answers.count(None)} without an answer')
    return lines


def score(options):
    key = json.loads(options.key.read_text())
    groups = key['repair'].keys() | key['review'].keys()
    for group in options.timed_out:
        if group not in groups:
            sys.exit(f'no group is named {group}')
    log = [json.loads(line) for line in options.log.read_text().splitlines()] if options.log else []
    options.results.mkdir(parents=True)
    attempts, repairs, reviews = {}, [], []
    for group, names in key['repair'].items():
        arm, folder = group.split('-')[0], options.out / group
        finished = (folder / 'finished.txt').read_text(errors='replace').split() if (folder / 'finished.txt').is_file() else []
        for name in names:
            record = {'arm': arm, 'group': group, 'program': name, 'file': f'repairs/{arm}/{name}.rt'}
            if log:
                record['asked'] = sum(line['group'] == group and line['program'] == name for line in log)
            repairs.append(record)
            source = folder / 'programs' / name / 'src/lib.rt'
            if source.is_file():
                saved = options.results / record['file']
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, saved)
            if name not in finished or not source.is_file():
                record['verdict'] = 'timed out' if group in options.timed_out else 'unfinished'
                continue
            record['changed_file'] = altered(name, folder / 'programs' / name)
            attempts[len(repairs) - 1] = (name, source.read_text(errors='replace'), record['changed_file'])
    for i, result in judge(attempts).items():
        repairs[i] |= result
    for group, items in key['review'].items():
        answers = read_answers(options.out / group / 'answers.txt', items)
        reviews += [{'group': group, 'item': item, 'program': name, 'version': version, 'answer': answers[item]}
                    for item, (name, version) in items.items()]
    results = {'agent': options.agent, 'settings': key['settings'], 'timed_out': options.timed_out, 'setup': check.setup(),
               'repairs': repairs, 'reviews': reviews}
    results['summary'] = summary(results)
    (options.results / 'results.json').write_text(json.dumps(results, indent=1, ensure_ascii=False) + '\n')
    if options.log:
        shutil.copyfile(options.log, options.results / 'attempts.jsonl')
    print('\n'.join(results['summary']))


def recheck(options):
    results = json.loads((options.results / 'results.json').read_text())
    judged = {i: r for i, r in enumerate(results['repairs']) if r['verdict'] not in ('timed out', 'unfinished')}
    again = judge({i: (r['program'], (options.results / r['file']).read_text(errors='replace'), r['changed_file']) for i, r in judged.items()})
    different = [i for i in judged if again[i]['verdict'] != judged[i]['verdict']]
    for i in different:
        print(f"{judged[i]['file']} was {judged[i]['verdict']}, and is now {check.described(again[i])}")
    if summary(results) != results['summary']:
        different.append('summary')
        print('the summary in results.json is not that of its results')
    print('\n'.join(summary(results)))
    print(f'{len(judged)} repairs judged again, {len(different)} differences')
    if options.report:
        verdicts = {judged[i]['file']: result for i, result in again.items()}
        options.report.write_text(json.dumps({'setup': check.setup(), 'differences': len(different), 'verdicts': verdicts}, indent=1, ensure_ascii=False) + '\n')
    sys.exit(bool(different))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    make_parser = commands.add_parser('make')
    make_parser.add_argument('out', type=Path)
    make_parser.add_argument('key', type=Path)
    make_parser.add_argument('--seed', type=int, default=1)
    make_parser.add_argument('--groups', type=int, default=5, help='agents in each arm')
    make_parser.add_argument('--minutes', type=int, default=60, help='the time that TASK.md gives. Stop the agents yourself.')
    make_parser.add_argument('--attempts', type=int, default=10, help='how often ./check answers for each program')
    serve_parser = commands.add_parser('serve')
    for name in ('out', 'key', 'log'):
        serve_parser.add_argument(name, type=Path)
    score_parser = commands.add_parser('score')
    for name in ('out', 'key', 'results'):
        score_parser.add_argument(name, type=Path)
    score_parser.add_argument('--log', type=Path, help='the log of `serve`')
    score_parser.add_argument('--timed-out', action='append', default=[], metavar='GROUP', help='an agent that was stopped at the limit')
    score_parser.add_argument('--agent', default='', help='which agent ran, and how')
    recheck_parser = commands.add_parser('recheck')
    recheck_parser.add_argument('results', type=Path)
    recheck_parser.add_argument('--report', type=Path, metavar='FILE', help='write the new verdicts and the setup here, as JSON')
    options = parser.parse_args()
    try:
        {'make': make, 'serve': serve, 'score': score, 'recheck': recheck}[options.command](options)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == '__main__':
    main()
