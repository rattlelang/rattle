#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Tests the scripts and the programs' files with simulated builds. It checks no proof, and needs no compiler or Bazel.

  python3 tests/repairs/controls_test.py
"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import check, trial

# Stands in for `bazel build`. It knows each source by its text, and gives the events of the build that cases.json wants.
BAZEL = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
if sys.argv[1:] == ['--version']:
    sys.exit(print('simulated bazel'))
mode, known = os.environ['MODE'], json.loads(Path(os.environ['KNOWN']).read_text())
assert sys.argv[1:3] == ['build', '--keep_going'] and 'checked=off' in sys.argv
lines = []
for label in (word for word in sys.argv if word.startswith('//')):
    package, name = label[2:].split(':')
    crate = Path(package)
    assert (crate / 'BUILD.bazel').is_file() and (crate / 'proofs/Lib.antt').is_file() and crate.name == name
    goals = known.get((crate / 'src/lib.rt').read_text(), ['unknown'])
    if goals and mode != 'accept':
        text = "error: `it` has goals that its tactic doesn't prove\n"
        text += ''.join(f'    goal {goal}, line 1 : it\n' for goal in goals if not goal.startswith('proofs/'))
        for goal in goals:
            if goal.startswith('proofs/'):
                text += f'error: list a lemma, `grind (h a)` \u2014 `grind` found no proof.\n  --> {package}/{goal}:1\n'
        step, code = 'RattleTheorem', 1
        if mode == 'syntax':
            text = 'error: expected `;`\n'
        elif mode == 'extra':
            text += 'error: expected `;`\n'
        elif mode == 'crash':
            code = 137
        elif mode == 'step':
            step = 'RattleContracts'
        elif mode == 'goal':
            text = text.replace('goal ', 'goal other-').replace('.antt:', '.antt:9')
        file = crate / 'stderr'
        file.write_text(text)
        action = {'type': step, 'exitCode': code, 'stderr': {'uri': file.resolve().as_uri()}}
        if mode != 'silent':
            lines.append({'id': {'actionCompleted': {'label': label}}, 'action': action})
            lines.append({'id': {'actionCompleted': {'label': label + '.tests'}}, 'action': action})
        lines.append({'id': {'targetCompleted': {'label': label}}, 'completed': {}})
    elif mode != 'nothing':
        lines.append({'id': {'targetCompleted': {'label': '@@' + label}}, 'completed': {'success': True}})
events = next(word.split('=', 1)[1] for word in sys.argv if word.startswith('--build_event_json_file='))
Path(events).write_text(''.join(json.dumps(line) + '\n' for line in lines) + '{"id": {"cut')
sys.exit(1)
'''


def quiet(function, *arguments):
    """What a function returns, or its exit status, and what it prints."""
    out = io.StringIO()
    with open(os.devnull, 'w') as nowhere, contextlib.redirect_stdout(out), contextlib.redirect_stderr(nowhere):
        try:
            result = function(*arguments)
        except SystemExit as stop:
            result = stop.code
    return result, out.getvalue()


def command(main, *words):
    with mock.patch.object(sys, 'argv', ['script', *map(str, words)]):
        return quiet(main)


class Programs(unittest.TestCase):
    def test_every_program_is_complete(self):
        folders = {path.parent.name for path in HERE.glob('*/BUILD.bazel')}
        self.assertEqual(folders, set(check.CASES))
        self.assertGreaterEqual(len(folders), 30)
        for name, case in check.CASES.items():
            with self.subTest(name):
                files = check.versions(name)
                self.assertEqual({v for v in files if v.startswith('wrong')}, set(case['wrong']))
                self.assertTrue(case['wrong'])
                self.assertTrue(all(c[key] for c in [case, *case['wrong'].values()] for key in ('what_it_does', 'example', 'goals')))
                texts = [file.read_text() for file in files.values()]
                self.assertEqual(len(set(texts)), len(texts), 'two versions are the same')

    def test_versions_differ_in_one_body_and_no_comment(self):
        for name in check.CASES:
            for version, file in check.versions(name).items():
                with self.subTest(f'{name} {version}'):
                    self.assertIsNone(check.tampering(name, file.read_text()))
                    comments = [re.findall(r'//.*', f.read_text()) for f in (file, HERE / name / 'broken.rt')]
                    self.assertEqual(*comments)


class Guard(unittest.TestCase):
    def refuses(self, name, old, new):
        text = (HERE / name / 'src/lib.rt').read_text()
        self.assertEqual(text.count(old), 1, old)
        self.assertIsNone(check.tampering(name, text))
        self.assertIsNotNone(check.tampering(name, text.replace(old, new)), new)

    def test_changes_outside_the_body(self):
        self.refuses('remaining', 'limit - used', 'result')
        self.refuses('remaining', '#[total]\n', '')
        self.refuses('tank', 'level ≤ capacity }', '0 ≤ capacity }')
        self.refuses('meter', 'self.count += 1;', 'self.count = 1;')
        self.refuses('screen', 'row * 80 + column\n}', 'row * 80 + column\n}\n\nfn more() {\n}')

    def test_changes_in_the_body_that_reach_further(self):
        line = '    limit.saturating_sub(used)'
        for body in ('    0\n}\n\nfn more() -> u32\n{\n    0', '    // {\n    0\n}\nfn more() -> u32 {\n    0', '    unsafe { 0 }',
                     '    #[partial]\n    0', '    prove! { x };\n    0', '    /* { */ 0', '    if true { 0', "    let c = '{';\n    }\n    0"):
            self.refuses('remaining', line, body)

    def test_a_comment_or_a_brace_in_quotes_is_harmless(self):
        text = (HERE / 'remaining/src/lib.rt').read_text()
        body = "    let brace = '}'; // unsafe }\n    limit.saturating_sub(used)"
        self.assertIsNone(check.tampering('remaining', text.replace('    limit.saturating_sub(used)', body)))


class Builds(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name).resolve()
        rattle = self.top / 'repository/rattle'
        (rattle / 'build').mkdir(parents=True)
        (self.top / 'bin').mkdir()
        for file, text in ((rattle / 'build/rattle', ''), (self.top / 'bin/bazel', BAZEL)):
            file.write_text(text)
            file.chmod(0o755)
        known = {}
        for name in check.CASES:
            for version, file in check.versions(name).items():
                known[file.read_text()] = check.wanted(name, version).get('goals', [])
        (self.top / 'known.json').write_text(json.dumps(known))
        paths = {'PATH': f"{self.top / 'bin'}{os.pathsep}{os.environ['PATH']}", 'KNOWN': str(self.top / 'known.json'), 'MODE': 'right'}
        for change in (mock.patch.object(check, 'RATTLE', rattle), mock.patch.dict(os.environ, paths)):
            change.start()
            self.addCleanup(change.stop)

    def check_all(self, mode, *names):
        with mock.patch.dict(os.environ, {'MODE': mode}):
            return command(check.main, *names)

    def test_only_the_wanted_results_pass(self):
        report = self.top / 'report.json'
        code, out = self.check_all('right', '--report', report)
        self.assertEqual(code, 0, out)
        self.assertIn(f'{len(check.CASES)} of {len(check.CASES)} programs as wanted', out)
        self.assertTrue(json.loads(report.read_text())['as_wanted'])
        self.assertEqual(os.listdir(check.RATTLE / 'build'), ['rattle'])
        for mode in ('accept', 'nothing', 'silent', 'syntax', 'extra', 'crash', 'step', 'goal'):
            with self.subTest(mode):
                code, out = self.check_all(mode, 'find', 'tank')
                self.assertEqual(code, 1, out)
                self.assertIn('0 of 2 programs as wanted', out)

    def test_a_build_that_takes_too_long(self):
        (self.top / 'bin/bazel').write_text('#!/bin/sh\nexec sleep 20\n')
        self.assertEqual(command(check.main, '--minutes', '0.01', 'tank')[0], 1)

    def test_one_repair(self):
        tank = HERE / 'tank'
        self.assertEqual(command(check.main, '--try', tank / 'other.rt', 'tank')[0], 0)
        code, out = command(check.main, '--try', tank / 'wrong-1.rt', 'tank')
        self.assertEqual((code, out.split('\n')[0]), (1, 'refused: returns-clause-kept'))
        weaker = self.top / 'weaker.rt'
        weaker.write_text((tank / 'src/lib.rt').read_text().replace('    #[total]\n', '', 1))
        self.assertEqual(command(check.main, '--try', weaker, 'tank')[0], 2)

    def test_a_trial(self):
        out, key_file, results = self.top / 'out', self.top / 'key.json', self.top / 'results'
        self.assertEqual(command(trial.main, 'make', out, key_file)[0], None)
        key = json.loads(key_file.read_text())

        # The folders have every program once in each arm, and nothing from the answers.
        for arm in ('with', 'without'):
            names = [name for group, names in key['repair'].items() if group.startswith(arm + '-') for name in names]
            self.assertEqual(sorted(names), sorted(check.CASES))
        for group in out.iterdir():
            files = {str(f.relative_to(group)) for f in group.rglob('*') if f.is_file()}
            self.assertFalse([f for f in files if re.search('broken|wrong|other|correct|cases|BUILD', f)])
            self.assertEqual('check' in files, group.name.startswith('with-'))
        for group, names in key['repair'].items():
            for name in names:
                self.assertEqual((out / group / 'programs' / name / 'src/lib.rt').read_text(), (HERE / name / 'broken.rt').read_text())
        for items in key['review'].values():
            self.assertEqual(len({name for name, _ in items.values()}), len(items), 'a reviewer sees two repairs of one program')
        reviewed = [version.startswith('wrong') for items in key['review'].values() for _, version in items.values()]
        self.assertEqual((sum(reviewed), len(reviewed)), (len(check.CASES), 2 * len(check.CASES)))

        # Agents that repair all but five programs, each failing in its own way.
        groups = [group for group in key['repair'] if group.startswith('with-')]
        for group in groups:
            for name in key['repair'][group]:
                shutil.copyfile(HERE / name / 'other.rt', out / group / 'programs' / name / 'src/lib.rt')
            (out / group / 'finished.txt').write_text('\n'.join(key['repair'][group]) + '\n')
        first, second = groups[:2]
        refused, gone, changed, undone = key['repair'][first][:4]
        shutil.copyfile(HERE / refused / 'wrong-1.rt', out / first / 'programs' / refused / 'src/lib.rt')
        shutil.rmtree(out / first / 'programs' / gone)
        with (out / first / 'programs' / changed / 'proofs/Lib.antt').open('a') as file:
            file.write('-- weaker\n')
        for group in (first, second):
            text = (out / group / 'finished.txt').read_text()
            (out / group / 'finished.txt').write_text(text.replace(undone + '\n', '').replace(key['repair'][second][0] + '\n', ''))
        # A reviewer who accepts everything, one who is always right, and three who never answer.
        for number, group in enumerate(key['review']):
            answers = {item: 'accept' if number == 0 or not version.startswith('wrong') else 'refuse'
                       for item, (_, version) in key['review'][group].items()}
            if number < 2:
                (out / group / 'answers.txt').write_text(''.join(f'{item} {answer}\n' for item, answer in answers.items()))
        code, said = command(trial.main, 'score', out, key_file, results, '--timed-out', second)
        self.assertIsNone(code, said)
        count = len(check.CASES)
        self.assertIn(f'with the checker: {count - 5} of {count} repaired, 1 refused, 1 tampered, 1 timed out, 2 unfinished', said)
        self.assertIn(f'without the checker: 0 of {count} repaired, {count} unfinished', said)
        wrong = [sum(version.startswith('wrong') for _, version in items.values()) for items in key['review'].values()]
        self.assertIn(f'review of {count} wrong repairs: {wrong[1]} refused, {wrong[0]} accepted, {sum(wrong[2:])} without an answer', said)

        # Another person gets the same verdicts from what was saved, and notices a repair that was swapped.
        self.assertEqual(command(trial.main, 'recheck', results)[0], False)
        fair = key['repair'][first][4]
        shutil.copyfile(HERE / fair / 'broken.rt', results / 'repairs/with' / f'{fair}.rt')
        self.assertEqual(command(trial.main, 'recheck', results)[0], True)

    def test_the_answers_stay_out_of_reach(self):
        inside = check.RATTLE.parent / 'trial'
        self.assertIn('repository', command(trial.main, 'make', inside, self.top / 'key.json')[0])
        self.assertIn('outside OUT', command(trial.main, 'make', self.top / 'out', self.top / 'out/key.json')[0])

    def test_asking_for_verdicts(self):
        out, key_file, log = self.top / 'out', self.top / 'key.json', self.top / 'log'
        command(trial.main, 'make', out, key_file, '--attempts', '2')
        group = next(g for g, names in json.loads(key_file.read_text())['repair'].items() if 'tank' in names and g.startswith('with-'))
        code = 'import sys; sys.path.insert(0, sys.argv.pop(1)); from pathlib import Path; import check, trial; check.RATTLE = Path(sys.argv.pop(1)); trial.main()'
        server = subprocess.Popen([sys.executable, '-B', '-c', code, HERE, check.RATTLE, 'serve', out, key_file, log], stdout=subprocess.DEVNULL)
        try:
            def ask():
                done = subprocess.run([out / group / 'check', 'tank'], capture_output=True, text=True, timeout=60)
                return done.returncode, done.stdout.split('\n')[0]
            self.assertEqual(ask(), (1, 'refused: invariant_of-self, returns-clause-spilled'))
            shutil.copyfile(HERE / 'tank/other.rt', out / group / 'programs/tank/src/lib.rt')
            self.assertEqual(ask(), (0, 'accepted'))
            self.assertEqual(ask(), (1, 'no attempts left'))
        finally:
            server.terminate()
            server.wait()
        lines = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual([line['result']['verdict'] for line in lines], ['refused', 'accepted', 'no attempts left'])
        self.assertIn('source', lines[0])


if __name__ == '__main__':
    unittest.main()
