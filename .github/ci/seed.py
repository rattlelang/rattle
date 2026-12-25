#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Finds the compiler that builds a change: the newest one that bootstrap.yml built from nothing on main.

Anyone's pull request can upload an artifact with any name, and its branch can be called `main` too. So a
candidate counts only if its run is of that workflow, in this repository, on main, and started by the
schedule or by hand, which a pull request can't do. Needs GH_TOKEN with `actions: read`.
"""
import json, os, subprocess, sys

NAME = 'rattle-this'


def trusted(run, repository):
    return (run.get('path', '').split('@')[0] == '.github/workflows/bootstrap.yml' and run.get('head_branch') == 'main'
            and run.get('event') in ('schedule', 'workflow_dispatch')
            and (run.get('head_repository') or {}).get('full_name') == repository)


def pick(artifacts, run_of, repository):
    """The newest artifact that can be trusted, with its run, or None. `run_of` gives a run by its number."""
    for it in sorted(artifacts, key=lambda it: it['created_at'], reverse=True):
        if it['name'] == NAME and not it['expired']:
            run = run_of(it['workflow_run']['id'])
            if trusted(run, repository):
                return it, run
    return None


def api(path):
    return json.loads(subprocess.run(['gh', 'api', path], check=True, stdout=subprocess.PIPE).stdout)


def main():
    repository = os.environ['GITHUB_REPOSITORY']
    artifacts = []
    for page in range(1, 6):
        found = api(f'repos/{repository}/actions/artifacts?name={NAME}&per_page=100&page={page}')['artifacts']
        artifacts += found
        if len(found) < 100:
            break
    chosen = pick(artifacts, lambda number: api(f'repos/{repository}/actions/runs/{number}'), repository)
    if not chosen:
        sys.exit('::error::There is no compiler to start from. A maintainer has to run the workflow `bootstrap` on main (about 6 hours).')
    artifact, run = chosen
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        out.write(f'run={int(run["id"])}\ncommit={run["head_sha"]}\n')
    print(f'Building with the compiler of {run["html_url"]}, from {run["head_sha"]}')


if __name__ == '__main__':
    main()
