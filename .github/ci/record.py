#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""The last job of nightly.yml. Writes down which commit was checked and how many of its targets passed.

  record.py FOLDER FILE    FOLDER holds shards.json and what Bazel reported, as KIND-NUMBER.json. FILE gets the record.

A target counts as passed only if a report of its own shard says so: a missing report, a flaky test and a
target that nobody reported count against it. It fails unless all passed and every job did. A job that
checks that nothing was left out is an idea from punnerud/rattle-mpe's CI.
"""
import json, os, sys
from pathlib import Path

import shards

# What the record counts: (name, the kind of shard, Bazel's verb)
COUNTS = [('tests', 'tests', 'test'), ('compiler proofs', 'proofs', 'test'), ('programs built with a proof', 'proofs', 'build')]


def count(chosen, folder):
    """Returns {name: {selected, passed}} and the labels without a good result."""
    totals, missing = {name: {'selected': 0, 'passed': 0} for name, _, _ in COUNTS}, []
    for name, kind, verb in COUNTS:
        for number, shard in enumerate(chosen.get(kind, []), 1):
            if shard['verb'] != verb:
                continue
            events = Path(folder, f'{kind}-{number}.json')
            good = shards.answered(events.read_text() if events.is_file() else '', verb)
            totals[name]['selected'] += len(shard['labels'])
            totals[name]['passed'] += sum(label in good for label in shard['labels'])
            missing += [label for label in shard['labels'] if label not in good]
    return totals, missing


def judge(chosen, folder, needs):
    """Returns the totals, the labels without a good result and a list of what is wrong."""
    totals, missing = count(chosen, folder)
    wrong = [f'job {job}: {it.get("result")}' for job, it in needs.items() if it.get('result') != 'success']
    wrong += [] if {'compiler', 'tests', 'proofs'} <= set(needs) else ['a job is missing from `needs`']
    wrong += [f'no {name} were selected' for name, it in totals.items() if not it['selected']]
    wrong += [f'{len(missing)} targets without a good result'] if missing else []
    return totals, missing, wrong


def main(folder, file):
    listed = Path(folder, 'shards.json')
    chosen = json.loads(listed.read_text()) if listed.is_file() else {}
    totals, missing, wrong = judge(chosen, folder, json.loads(os.environ['NEEDS']))
    run = f'{os.environ["GITHUB_SERVER_URL"]}/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/{os.environ["GITHUB_RUN_ID"]}'
    record = {'commit': os.environ['GITHUB_SHA'], 'ref': os.environ['GITHUB_REF'], 'complete': not wrong, 'run': run,
              'attempt': os.environ.get('GITHUB_RUN_ATTEMPT'), 'compiler_sha256': os.environ.get('SHA256') or None,
              'built_with_the_compiler_of_run': os.environ.get('SEED') or None,
              'which_was_built_from': os.environ.get('SEED_COMMIT') or None, 'totals': totals,
              'not_run_since_marked_manual': chosen.get('manual', []),
              'wrong': wrong, 'without_a_good_result': missing}
    Path(file).write_text(json.dumps(record, indent=1) + '\n')
    text = [f'## {"All passed" if not wrong else "**Not all passed**"}', '', f'Commit `{record["commit"]}`', '',
            '| | Passed | Selected |', '|---|---|---|']
    text += [f'| {name} | {it["passed"]} | {it["selected"]} |' for name, it in totals.items()]
    text += ['', f'Not run: {len(chosen.get("manual", []))} tests marked `manual`.'] if 'manual' in chosen else []
    text += [''] + [f'- **{it}**' for it in wrong] + [f'  - `{label}`' for label in missing[:50]]
    print('\n'.join(text))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
            out.write('\n'.join(text) + '\n')
    sys.exit(1 if wrong else 0)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
