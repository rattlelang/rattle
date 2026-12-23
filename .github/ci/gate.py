#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""The last job of checks.yml, `required`. NEEDS holds GitHub's `needs` as JSON.

It fails unless each job passed, or was skipped with a reason that plan.py gave.
"""
import json, os, sys


def judge(needs):
    """Returns a row (job, result, reason) for each job, the plan's notes, and what is wrong."""
    result = needs.get('plan', {}).get('result', 'missing')
    if result != 'success':
        return [], [], [f'plan: {result}. Without a plan nothing else counts.']
    try:
        plan = json.loads(needs['plan']['outputs']['plan'])
        jobs, notes = plan['jobs'], plan['notes']
    except (KeyError, TypeError, ValueError):
        return [], [], ['plan: it passed but gave no plan']
    rows, wrong = [], [f'{job}: planned, but `required` does not wait for it' for job in jobs if job not in needs]
    for job, it in needs.items():
        if job == 'plan':
            continue
        result, entry = it.get('result'), jobs.get(job, {'run': True, 'why': 'not in the plan'})
        why = entry.get('why') or 'no reason given'
        rows.append((job, result, why))
        excused = result == 'skipped' and entry.get('run') is False and entry.get('why')
        if entry.get('blocks'):
            wrong.append(f'{job}: {why}')
        elif result != 'success' and not excused:
            wrong.append(f'{job}: {result} ({why})')
    return rows, notes, wrong or ([] if rows else ['no job ran'])


def main():
    rows, notes, wrong = judge(json.loads(os.environ['NEEDS']))
    text = ['| Job | Result | Why |', '|---|---|---|'] + [f'| {job} | {result} | {why} |' for job, result, why in rows]
    text += [''] + [f'- Note: {note}' for note in notes] + [f'- **Not ready: {it}**' for it in wrong]
    print('\n'.join(text))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
            out.write('\n'.join(text) + '\n')
    sys.exit(1 if wrong else 0)


if __name__ == '__main__':
    main()
