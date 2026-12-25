#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Lists every test and compiler proof of Rattle, cuts them into shards, and runs one shard.

  shards.py select FILE             writes the shards to FILE
  shards.py run FILE KIND NUMBER    runs shard NUMBER, from 1, of `tests` or `proofs`

A target counts only if Bazel reports a good result for it in this run. Asking Bazel for the targets and
cutting them into shards by measured time are ideas from rattle-foundation's CI.
"""
import json, math, os, subprocess, sys
from pathlib import Path

RATTLE = Path(__file__).resolve().parents[2] / 'rattle'
SHARD_MINUTES = 40  # besides the logic and core, which each shard checks again

# Minutes for one target on a free runner with 4 processors: the time of each part of cfigueiroa/guizo's run
# 51240575825, which had a machine to itself, over its number of targets. The longest prefix counts.
MINUTES = {
    '//': 28 / 67, '//compiler/': 18 / 133, '//compiler/backend/': 22 / 315, '//compiler/proving/': 46 / 86,
    '//examples/': 28 / 17, '//library/': 17 / 233, '//tests/': 144 / 1788, '//tests/dialect/': 30 / 500,
    '//tests/language/': 23 / 578, '//tests/programs/': 102 / 368,
}
# From rattle-foundation's run 51550354488: 51 proof targets in about 43 minutes, writing about 35 GB.
PROOF_MINUTES = 43 / 51
# The verdicts under these prefixes need the proofs of most of the compiler. Together they check those once. There,
# three of them and two smaller ones took 150 minutes and wrote 77 GB. The other verdicts have no published time.
LARGE = ('//compiler/cli/', '//compiler/proving/')
OTHER_VERDICTS = 6  # in one shard

TESTS = r'(tests(//...) except attr(tags, "\bmanual\b", //...))'
MANUAL = r'attr(tags, "\bmanual\b", kind(".*_test rule", //...))'
PROOFS = 'tests(//compiler:proved)'
VERDICTS = 'labels(srcs, //compiler:verdicts)'


def minutes(label):
    return MINUTES[max((prefix for prefix in MINUTES if label.startswith(prefix)), key=len)]


def cut(labels, cost, most=SHARD_MINUTES):
    """Shards of about equal time. Neighbours stay together, since they share what they depend on."""
    labels = sorted(set(labels))
    total = sum(map(cost, labels))
    count = max(1, min(math.ceil(total / most), len(labels)))
    shards, before = [[] for _ in range(count)], 0
    for label in labels:
        shards[min(int(before / total * count), count - 1)].append(label)
        before += cost(label)
    return [shard for shard in shards if shard]


def query(text):
    file = Path(os.environ.get('RUNNER_TEMP', '/tmp')) / 'query'
    file.write_text(text)
    done = subprocess.run(['bazel', 'query', '--noshow_progress', '--lockfile_mode=error', f'--query_file={file}'],
                          cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True)
    return [line.strip().lstrip('@') for line in done.stdout.splitlines() if line.strip()]


def select(ask=query):
    tests, proofs, verdicts = (set(ask(it)) for it in (TESTS, PROOFS, VERDICTS))
    if not (tests and proofs and verdicts):
        sys.exit('A query found nothing. The names in shards.py are out of date.')
    tests -= proofs  # counted once, as proofs
    large = sorted(it for it in verdicts if it.startswith(LARGE))
    others = sorted(verdicts - set(large))
    groups = [large] + [others[i:i + OTHER_VERDICTS] for i in range(0, len(others), OTHER_VERDICTS)]
    return {'tests': [{'verb': 'test', 'labels': it} for it in cut(tests, minutes)],
            'proofs': [{'verb': 'build', 'labels': it} for it in groups if it] +  # the longest first
                      [{'verb': 'test', 'labels': it} for it in cut(proofs, lambda _: PROOF_MINUTES)],
            'manual': sorted(set(ask(MANUAL)) - tests - proofs)}


def answered(events, verb):
    """The targets that Bazel's event file says passed, or were built.

    A build has one `completed` event for a target and one for each aspect on it, such as the one that runs the
    checks that a proved program asks for. All of them have to succeed.
    """
    good, bad = set(), set()
    for line in events.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        ident = event.get('id', {})
        if 'targetCompleted' in ident:
            label = ident['targetCompleted']['label'].lstrip('@')
            if not event.get('completed', {}).get('success'):
                bad.add(label)
            elif verb == 'build' and 'aspect' not in ident['targetCompleted']:
                good.add(label)
        elif verb == 'test' and 'testSummary' in ident:
            label = ident['testSummary']['label'].lstrip('@')
            (good if event.get('testSummary', {}).get('overallStatus') == 'PASSED' else bad).add(label)
    return good - bad


def run(shard, temp, bazel='bazel', cwd=RATTLE):
    """Returns the number of targets with a good result and a list of what is wrong."""
    targets, events = Path(temp, 'targets'), Path(temp, 'events.json')
    targets.write_text('\n'.join(shard['labels']) + '\n')
    events.unlink(missing_ok=True)
    # A runner that runs short of memory is lost with its log and results. MEMORY_MAX keeps the proof tests, and the
    # Bazel server that this starts, in a control group with that much; antt takes less when it stands in one.
    most = os.environ.get('MEMORY_MAX') if shard['verb'] == 'test' else None
    limit = ['sudo', '-E', 'systemd-run', '--scope', '--quiet', f'--uid={os.getuid()}', f'--gid={os.getgid()}',
             '-p', f'MemoryMax={most}', '-p', 'OOMPolicy=continue', 'env', f'PATH={os.environ["PATH"]}'] if most else []
    status = subprocess.call(limit + [bazel, shard['verb'], '--define', 'checked=off', '--jobs=4', '--local_resources=memory=13000',
                              '--noshow_progress', '--color=no', '--curses=no', '--lockfile_mode=error',
                              f'--build_event_json_file={events}', f'--target_pattern_file={targets}'], cwd=cwd)
    good = answered(events.read_text() if events.is_file() else '', shard['verb'])
    missing = [label for label in shard['labels'] if label not in good]
    wrong = ([f'Bazel ended with {status}'] if status else []) + [f'no good result: {label}' for label in missing]
    return len(shard['labels']) - len(missing), wrong


def report(lines):
    print('\n'.join(lines))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
            out.write('\n'.join(lines) + '\n')


def main(words):
    if words[:1] == ['select'] and len(words) == 2:
        chosen = select()
        Path(words[1]).write_text(json.dumps(chosen))
        count = {kind: sum(len(it['labels']) for it in chosen[kind]) for kind in ('tests', 'proofs')}
        report([f'{count["tests"]} tests in {len(chosen["tests"])} shards, {count["proofs"]} proof targets in '
                f'{len(chosen["proofs"])}. {len(chosen["manual"])} tests marked `manual` are left out.'])
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            for kind in count:
                out.write(f'{kind}={json.dumps(list(range(1, len(chosen[kind]) + 1)))}\n')
    elif words[:1] == ['run'] and len(words) == 4:
        shards, number = json.loads(Path(words[1]).read_text())[words[2]], int(words[3])
        if not 1 <= number <= len(shards):
            sys.exit(f'There is no shard {number} of {len(shards)}')
        shard = shards[number - 1]
        print(f'{shard["labels"][0]} to {shard["labels"][-1]}', flush=True)
        good, wrong = run(shard, os.environ['RUNNER_TEMP'])
        report([f'{good} of {len(shard["labels"])} passed, from `{shard["labels"][0]}` to `{shard["labels"][-1]}`.'] + [f'- {it}' for it in wrong[:50]])
        sys.exit(1 if wrong else 0)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
