#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Runs the first or the second part of rattle/bootstrap.sh, with no compiler given.

  bootstrap_part.py first|second SOURCE     SOURCE is a checkout of Rattle

A job on a free runner may take 6 hours, and the whole script can take longer. So it is cut before stage 2,
and the second part starts from the build/ folder of the first. The commands are the script's own lines, so
this also runs the script of another checkout. It stops if it doesn't find the lines where it cuts.
Cutting the build there is the idea of openrattleorg/rattle's bootstrap.yml (Dr Alex Mitre).
"""
import os, re, subprocess, sys, time
from pathlib import Path

CLEAR, FIRST, SECOND = 'rm -rf build/stage{1..5}', 'echo "Stage 0"', 'echo "Stage 2"'


def parts(script):
    """The second part has the setup too, without the line that would delete the first part's result."""
    lines = script.splitlines(keepends=True)
    places = []
    for wanted in (CLEAR, FIRST, SECOND):
        found = [i for i, line in enumerate(lines) if line.rstrip('\n') == wanted]
        if len(found) != 1:
            raise ValueError(f'bootstrap.sh has {len(found)} lines that say: {wanted}')
        places += found
    clear, first, second = places
    if not clear < first < second:
        raise ValueError('the lines of bootstrap.sh are in another order')
    return ''.join(lines[:second]), ''.join(lines[:clear] + lines[clear + 1:first] + lines[second:])


def main(part, source):
    path = Path(source).resolve() / 'rattle/bootstrap.sh'
    text = parts(path.read_text())[('first', 'second').index(part)]
    summary = open(os.environ.get('GITHUB_STEP_SUMMARY', os.devnull), 'a', buffering=1)
    summary.write('| Stage | Minutes |\n|---|---|\n')
    # The script finds its folder from $0.
    process = subprocess.Popen(['bash', '-c', text, str(path)], stdout=subprocess.PIPE, text=True, errors='replace')
    stage, start = 'Setup', time.monotonic()

    def close(note=''):
        summary.write(f'| {stage} | {(time.monotonic() - start) / 60:.1f}{note} |\n')

    for line in process.stdout:
        print(line, end='', flush=True)
        if re.fullmatch(r'Stage \d', line.strip()):
            close()
            stage, start = line.strip(), time.monotonic()
    status = process.wait()
    close(f', **failed with {status}**' if status else '')
    return status if status >= 0 else 1


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in ('first', 'second'):
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
