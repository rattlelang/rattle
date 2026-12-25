#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Tests of the scripts and workflow files here. Needs git and Bash 4 or later, and no compiler or Bazel.

  python3 .github/ci/test_ci.py
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import bootstrap_part, gate, plan, record, seed, shards

JOBS = ['quick', 'antt', 'mac', 'tests']


def needs(planned, **results):
    """GitHub's `needs` for this plan, where each job did what the plan says unless `results` differs."""
    found = {'plan': {'result': 'success', 'outputs': {'plan': json.dumps(planned)}}}
    for job, it in planned['jobs'].items():
        found[job] = {'result': results.get(job, 'success' if it['run'] else 'skipped'), 'outputs': {}}
    return found


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.dir)

    def write(self, name, text, mode=0o644):
        file = self.dir / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        file.chmod(mode)
        return file


class Gate(unittest.TestCase):
    everything = plan.plan(None)
    small = plan.plan(['README.md'])

    def wrong(self, found):
        return gate.judge(found)[2]

    def test_all_passed(self):
        self.assertEqual(self.wrong(needs(self.everything)), [])

    def test_skipped_for_a_reason(self):
        found = needs(self.small)
        self.assertEqual([found[job]['result'] for job in JOBS], ['success'] * 2 + ['skipped'] * (len(JOBS) - 2))
        self.assertEqual(self.wrong(found), [])

    def test_each_job_with_each_bad_result(self):
        for job in JOBS:
            for result in ('failure', 'cancelled', 'skipped', 'timed_out', '', None):
                with self.subTest(job=job, result=result):
                    wrong = self.wrong(needs(self.everything, **{job: result}))
                    self.assertEqual(len(wrong), 1)
                    self.assertTrue(wrong[0].startswith(f'{job}: '))

    def test_a_skip_needs_its_reason(self):
        for change in ({'why': ''}, {'why': None}, {'run': True}, {'run': None}):
            planned = json.loads(json.dumps(self.small))
            planned['jobs']['mac'].update(change)
            with self.subTest(change=change):
                self.assertEqual(len(self.wrong(needs(planned, mac='skipped'))), 1)

    def test_a_job_that_need_not_run_may_not_fail_either(self):
        for result in ('failure', 'cancelled'):
            self.assertEqual(len(self.wrong(needs(self.small, mac=result))), 1)

    def test_without_a_plan(self):
        for result in ('failure', 'cancelled', 'skipped'):
            found = needs(self.small)
            found['plan']['result'] = result
            self.assertEqual(len(self.wrong(found)), 1)
        for outputs in ({}, {'plan': ''}, {'plan': '{}'}, {'plan': 'null'}):
            found = needs(self.small)
            found['plan']['outputs'] = outputs
            self.assertEqual(len(self.wrong(found)), 1)
        self.assertEqual(len(self.wrong({})), 1)

    def test_a_job_that_the_plan_or_the_gate_forgot(self):
        found = needs(self.everything)
        found['new'] = {'result': 'skipped'}
        self.assertEqual(len(self.wrong(found)), 1)
        found = needs(self.everything)
        del found['mac']
        self.assertEqual(len(self.wrong(found)), 1)

    def test_the_exit_status(self):
        for result, status in (('success', 0), ('failure', 1), ('skipped', 1)):
            env = {**os.environ, 'NEEDS': json.dumps(needs(self.everything, mac=result))}
            env.pop('GITHUB_STEP_SUMMARY', None)
            done = subprocess.run([sys.executable, str(HERE / 'gate.py')], env=env, stdout=subprocess.PIPE)
            self.assertEqual(done.returncode, status)


class Plan(Folder):
    def test_paths(self):
        used = 'x86-model/' + (ROOT / plan.LOCKS[0]).read_text().split()[1]
        for path, expected in {
            'README.md': '', 'rattle/docs/GUIDE.md': '', '.github/ci/plan.py': '', 'skills/antt/SKILL.md': '',
            'docs/learn/01.md': 'mac', 'antt/docs/x.txt': 'mac', 'antt/crates/antt/tests/cli_flags.rs': 'mac',
            'antt/crates/antt-elab/src/lib.rs': 'mac compiler all', 'antt/lib/src/Path.antt': 'mac compiler all',
            'antt/Cargo.lock': 'mac compiler all', 'x86-model/x86-run/host.c': '', used: 'compiler all',
            'rattle/library/core/src/lib.rt': 'compiler all', 'rattle/logic/sep/src/Lib.antt': 'compiler all',
            'rattle/bazel/proofs.bzl': 'compiler all', 'rattle/bootstrap.sh': 'compiler all', 'rattle/MODULE.bazel': 'compiler all',
            'rattle/compiler/lower/src/lib.rt': 'compiler', 'rattle/tests/deep/src/main.rt': 'compiler',
            'rattle/bootstrap/check-cpu.awk': '', 'rattle/compiler/proving/proof-terms/README.md': 'compiler',
            'something/new': 'mac compiler all', 'Makefile': 'mac compiler all',
        }.items():
            with self.subTest(path=path):
                result = plan.plan([path])
                self.assertEqual(result['needs'], sorted(expected.split()))
                self.assertEqual(result['jobs']['mac']['run'], 'mac' in expected)
                self.assertEqual(result['jobs']['tests']['run'], 'mac' in expected or path.startswith(('.github/ci/', '.github/workflows/')))
                self.assertTrue(all(it['why'] for it in result['jobs'].values()))

    def test_one_file_among_many_counts(self):
        self.assertIn('all', plan.plan(['README.md'] * 50 + ['rattle/library/core/src/lib.rt'])['needs'])

    def test_a_path_cannot_write_in_the_summary(self):
        why = plan.plan(['antt/x |\n# All **passed** <b>`'])['jobs']['mac']['why']
        self.assertNotRegex(why, r'[|\n#*<>`]')

    def test_everything(self):
        self.assertEqual(plan.plan(None)['needs'], ['all', 'compiler', 'mac'])
        self.assertTrue(all(it['run'] for it in plan.plan(None)['jobs'].values()))

    def test_notes(self):
        for path in ('x86-model/x86-run/host.c', 'rattle/reference/x.antt', '.github/ci/gate.py', 'rattle/tests/outside/a'):
            self.assertTrue(plan.plan([path])['notes'], path)

    def git(self, *words):
        done = subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', *words],
                              cwd=self.dir / 'repo', check=True, stdout=subprocess.PIPE)
        return done.stdout.decode().strip()

    def run_script(self, *words):
        out = self.write('out', '')
        subprocess.run([sys.executable, str(self.dir / 'repo/.github/ci/plan.py'), *words], check=True, stdout=subprocess.PIPE,
                       env={**os.environ, 'GITHUB_OUTPUT': str(out)})
        return dict(line.split('=', 1) for line in out.read_text().splitlines())

    def test_a_merged_pull_request_and_a_push(self):
        for lock in plan.LOCKS:
            self.write('repo/' + lock, '0 x86/a\n')
        self.write('repo/.github/ci/plan.py', (HERE / 'plan.py').read_text())
        self.git('init', '-q', '-b', 'main')
        self.git('add', '.')
        self.git('commit', '-qm', 'Base')
        self.git('checkout', '-qb', 'change')
        self.write('repo/rattle/tests/evil\nall=false/x', '')  # a name that would forge a line of the output
        self.git('add', '.')
        self.git('commit', '-qm', 'Change')
        self.git('checkout', '-q', 'main')
        self.write('repo/rattle/library/x', '')  # on main since: not part of the change
        self.git('add', '.')
        self.git('commit', '-qm', 'Meanwhile')
        before = self.git('rev-parse', 'HEAD')
        self.git('merge', '-q', '--no-edit', 'change')
        self.git('remote', 'add', 'origin', '.')
        for words in (['pull_request', ''], ['push', before]):
            found = self.run_script(*words)
            self.assertEqual((found['mac'], json.loads(found['plan'])['needs']), ('false', ['compiler']))
        for words in (['push', '0' * 40], ['push', 'f' * 40], ['workflow_dispatch', '']):
            self.assertIn('all', json.loads(self.run_script(*words)['plan'])['needs'], words)


FAKE_BAZEL = r'''#!/usr/bin/env python3
import json, os, sys
word = {it.split('=')[0]: it.split('=', 1)[1] for it in sys.argv if it.startswith('--') and '=' in it}
labels, mode = open(word['--target_pattern_file']).read().split(), os.environ['MODE']
with open(word['--build_event_json_file'], 'w') as out:
    for label in labels[:-1] if mode == 'silent' else [] if mode == 'nothing' else labels:
        good = not (mode == 'fails' and label == labels[0])
        if sys.argv[1] == 'test':
            event = {'id': {'testSummary': {'label': label}}, 'testSummary': {'overallStatus': 'PASSED' if good else 'FLAKY'}}
        else:
            event = {'id': {'targetCompleted': {'label': '@@' + label}}, 'completed': {'success': True} if good else {}}
        out.write(json.dumps(event) + '\n')
    out.write('{"cut')
sys.exit(37 if mode == 'crash' else 0)
'''


class Shards(Folder):
    labels = [f'//tests/language/a{i:03}:a_test' for i in range(578)] + [f'//tests/programs/b{i:03}:b_test' for i in range(368)]

    def test_each_target_is_in_one_shard(self):
        for most in (1, 7, 40, 1000):
            cut = shards.cut(self.labels[::-1], shards.minutes, most)
            self.assertEqual(sum(cut, []), sorted(self.labels))
            self.assertLessEqual(max(sum(map(shards.minutes, it)) for it in cut), most + 1)
        self.assertEqual(shards.cut([], shards.minutes), [])
        self.assertEqual(shards.cut(['//a:b'], lambda _: 500), [['//a:b']])

    def test_the_longest_prefix_counts(self):
        self.assertEqual(shards.minutes('//tests/programs/cat:cat_test'), 102 / 368)
        self.assertEqual(shards.minutes('//logic/sep:sep_test'), 28 / 67)

    def ask(self, text):
        """Stands for `bazel query`. One proof is in `//...` too."""
        return {shards.TESTS: ['//tests/a:a', '//tests/b:b', '//compiler/x:p'], shards.PROOFS: ['//compiler/x:p', '//compiler/y:q'],
                shards.VERDICTS: ['//compiler/cli/c:c', '//compiler/proving/d:d'] + [f'//tests/v{i}:v' for i in range(13)],
                shards.MANUAL: ['//tests/a:a', '//tests/m:m']}[text]

    def test_select(self):
        chosen = shards.select(self.ask)
        self.assertEqual(sum((it['labels'] for it in chosen['tests']), []), ['//tests/a:a', '//tests/b:b'])
        proofs = [(it['verb'], label) for it in chosen['proofs'] for label in it['labels']]
        self.assertEqual(len(proofs), len(set(proofs)))
        self.assertEqual(len(proofs), 17)
        self.assertEqual(chosen['proofs'][0], {'verb': 'build', 'labels': ['//compiler/cli/c:c', '//compiler/proving/d:d']})
        self.assertEqual([len(it['labels']) for it in chosen['proofs'][1:]], [6, 6, 1, 2])
        self.assertEqual(chosen['manual'], ['//tests/m:m'])

    def test_an_empty_answer_is_an_error(self):
        for empty in (shards.TESTS, shards.PROOFS, shards.VERDICTS):
            with self.assertRaises(SystemExit):
                shards.select(lambda text: [] if text == empty else self.ask(text))

    def test_a_check_beside_a_target_that_failed(self):
        def completed(success, **more):
            return json.dumps({'id': {'targetCompleted': {'label': '//v:v', **more}}, 'completed': {'success': success} if success else {}}) + '\n'
        self.assertEqual(shards.answered(completed(True) + completed(True, aspect='Check'), 'build'), {'//v:v'})
        for events in (completed(True) + completed(False, aspect='Check'), completed(False, aspect='Check') + completed(True),
                       completed(True, aspect='Check'), completed(False)):
            self.assertEqual(shards.answered(events, 'build'), set())
        passed = json.dumps({'id': {'testSummary': {'label': '//v:v'}}, 'testSummary': {'overallStatus': 'PASSED'}}) + '\n'
        self.assertEqual(shards.answered(passed + completed(False, aspect='Check'), 'test'), set())

    def test_run(self):
        bazel = self.write('bazel', FAKE_BAZEL, 0o755)
        self.addCleanup(os.environ.pop, 'MODE', None)
        for verb in ('test', 'build'):
            for mode, good, wrong in (('good', 3, 0), ('fails', 2, 1), ('silent', 2, 1), ('nothing', 0, 3), ('crash', 3, 1)):
                os.environ['MODE'] = mode
                with self.subTest(verb=verb, mode=mode):
                    got = shards.run({'verb': verb, 'labels': ['//a:a', '//b:b', '//c:c']}, self.dir, str(bazel), self.dir)
                    self.assertEqual((got[0], len(got[1])), (good, wrong))

    def test_memory_limit_is_for_proof_tests_only(self):
        bazel = self.write('bazel', FAKE_BAZEL, 0o755)
        self.write('sudo', '#!/bin/sh\necho "$@" >> "$(dirname "$0")/asked"\nwhile [ "$1" != env ]; do shift; done\nexec "$@"\n', 0o755)
        path = os.environ['PATH']
        self.addCleanup(os.environ.__setitem__, 'PATH', path)
        os.environ['PATH'] = f'{self.dir}{os.pathsep}{path}'
        self.addCleanup(os.environ.pop, 'MEMORY_MAX', None)
        self.addCleanup(os.environ.pop, 'MODE', None)
        os.environ['MEMORY_MAX'] = '12G'
        for verb, limited in (('build', False), ('test', True)):
            for mode, good in (('good', 3), ('silent', 2)):
                os.environ['MODE'] = mode
                (self.dir / 'asked').unlink(missing_ok=True)
                got = shards.run({'verb': verb, 'labels': ['//a:a', '//b:b', '//c:c']}, self.dir, str(bazel), self.dir)
                self.assertEqual(got[0], good)
                self.assertEqual((self.dir / 'asked').is_file(), limited)
        self.assertIn('-p MemoryMax=12G -p OOMPolicy=continue env PATH=', (self.dir / 'asked').read_text())

    def test_results_of_an_earlier_run_do_not_count(self):
        self.write('events.json', '{"id": {"testSummary": {"label": "//a:a"}}, "testSummary": {"overallStatus": "PASSED"}}\n')
        self.assertEqual(shards.run({'verb': 'test', 'labels': ['//a:a']}, self.dir, 'true', self.dir), (0, ['no good result: //a:a']))

    def test_the_command_line(self):
        file = self.write('shards.json', json.dumps({'tests': [], 'proofs': [{'verb': 'test', 'labels': ['//a:a']}]}))
        for words in (['tests', '1'], ['proofs', '2'], ['proofs', '0']):
            done = subprocess.run([sys.executable, str(HERE / 'shards.py'), 'run', str(file), *words], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(done.returncode, 1, words)

    def test_the_names_exist(self):
        text = (ROOT / 'rattle/compiler/BUILD.bazel').read_text()
        self.assertIn('name = "proved"', text)
        self.assertIn('name = "verdicts"', text)
        self.assertGreater(len(re.findall(r'^        "//', text.split('name = "verdicts"')[1].split(']')[0], re.M)), 10)


class Seed(unittest.TestCase):
    good = {'path': '.github/workflows/bootstrap.yml', 'head_branch': 'main', 'event': 'schedule', 'head_repository': {'full_name': 'a/b'}}

    def pick(self, *runs):
        made = [{'name': 'rattle-this', 'expired': run.get('expired', False), 'created_at': f'2026-01-0{i + 1}', 'workflow_run': {'id': i}} for i, run in enumerate(runs)]
        found = seed.pick(made, lambda number: runs[number], 'a/b')
        return found and found[0]['workflow_run']['id']

    def test_the_newest_that_counts(self):
        self.assertEqual(self.pick(self.good, {**self.good, 'event': 'workflow_dispatch'}), 1)
        self.assertEqual(self.pick(self.good, {**self.good, 'expired': True}), 0)
        self.assertIsNone(self.pick())

    def test_what_a_pull_request_could_upload(self):
        for change in ({'event': 'pull_request'}, {'event': 'push'}, {'head_branch': 'other'}, {'path': '.github/workflows/checks.yml'},
                       {'head_repository': {'full_name': 'evil/b'}}, {'head_repository': None}):
            with self.subTest(change=change):
                self.assertIsNone(self.pick({**self.good, **change}))
                self.assertEqual(self.pick(self.good, {**self.good, **change}), 0)


class SeedRun(Folder):
    """The script as the workflow runs it, with a `gh` that answers from a file."""
    def run_seed(self, event):
        artifact = {'name': 'rattle-this', 'expired': False, 'created_at': '2026-01-01', 'workflow_run': {'id': 7}}
        run = {**Seed.good, 'event': event, 'id': 7, 'head_sha': 'c' * 40, 'html_url': 'https://x'}
        self.write('gh', f'#!{sys.executable}\nimport sys\nprint({json.dumps({"artifacts": [artifact]})!r} if "artifacts" in sys.argv[2] else {json.dumps(run)!r})\n', 0o755)
        env = {**os.environ, 'PATH': f'{self.dir}:{os.environ["PATH"]}', 'GITHUB_REPOSITORY': 'a/b', 'GITHUB_OUTPUT': str(self.dir / 'out')}
        return subprocess.run([sys.executable, str(HERE / 'seed.py')], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env).returncode

    def test_it_names_the_run_and_its_commit(self):
        self.assertEqual(self.run_seed('schedule'), 0)
        self.assertEqual((self.dir / 'out').read_text(), f'run=7\ncommit={"c" * 40}\n')

    def test_without_a_compiler_it_fails(self):
        self.assertEqual(self.run_seed('pull_request'), 1)
        self.assertFalse((self.dir / 'out').exists())


class Record(Folder):
    """What the nightly run writes down."""
    chosen = {'tests': [{'verb': 'test', 'labels': ['//a:a', '//b:b']}],
              'proofs': [{'verb': 'test', 'labels': ['//p:p']}, {'verb': 'build', 'labels': ['//v:v']}]}
    ran = {job: {'result': 'success'} for job in ('compiler', 'tests', 'proofs')}

    def reports(self, status='PASSED'):
        def test(label, status):
            return json.dumps({'id': {'testSummary': {'label': label}}, 'testSummary': {'overallStatus': status}}) + '\n'
        self.write('tests-1.json', test('//a:a', 'PASSED') + test('//b:b', status))
        self.write('proofs-1.json', test('//p:p', 'PASSED'))
        self.write('proofs-2.json', json.dumps({'id': {'targetCompleted': {'label': '//v:v'}}, 'completed': {'success': True}}) + '\n')

    def test_all_passed(self):
        self.reports()
        totals, missing, wrong = record.judge(self.chosen, self.dir, self.ran)
        self.assertEqual([(it['passed'], it['selected']) for it in totals.values()], [(2, 2), (1, 1), (1, 1)])
        self.assertEqual((missing, wrong), ([], []))

    def test_what_does_not_count(self):
        for status in ('FLAKY', 'FAILED', 'TIMEOUT'):
            self.reports(status)
            totals, missing, _ = record.judge(self.chosen, self.dir, self.ran)
            self.assertEqual((totals['tests']['passed'], missing), (1, ['//b:b']), status)
        self.reports()
        (self.dir / 'proofs-2.json').unlink()
        self.assertEqual(record.judge(self.chosen, self.dir, self.ran)[1], ['//v:v'])
        self.reports()
        for result in ('failure', 'cancelled', 'skipped'):
            self.assertTrue(record.judge(self.chosen, self.dir, {**self.ran, 'tests': {'result': result}})[2], result)
        self.assertTrue(record.judge(self.chosen, self.dir, {})[2])
        self.assertTrue(record.judge({}, self.dir, self.ran)[2], 'nothing selected is not a pass')

    def test_the_command_line(self):
        env = {**os.environ, 'NEEDS': json.dumps(self.ran), 'GITHUB_SERVER_URL': 'https://x', 'GITHUB_REPOSITORY': 'a/b',
               'GITHUB_RUN_ID': '1', 'GITHUB_SHA': 'f' * 40, 'GITHUB_REF': 'refs/heads/main', 'GITHUB_STEP_SUMMARY': str(self.dir / 'summary')}
        for status, listed in ((0, True), (1, False)):
            self.reports()
            if listed:
                self.write('shards.json', json.dumps({**self.chosen, 'manual': ['//m:m']}))
            else:
                (self.dir / 'shards.json').unlink()
            done = subprocess.run([sys.executable, str(HERE / 'record.py'), str(self.dir), str(self.dir / 'out')], stdout=subprocess.PIPE, env=env)
            self.assertEqual(done.returncode, status, done.stdout)
            written = json.loads((self.dir / 'out').read_text())
            self.assertEqual((written['commit'], written['complete']), ('f' * 40, listed))
            self.assertEqual(written['not_run_since_marked_manual'], ['//m:m'] if listed else [])


STEPS = '''image=dummy
build_antt() { mkdir -p build/cargo; echo antt > build/cargo/antt; }
generate_sources() { :; }
compile_with_antt() { echo one > "$1"; }
compile_with_prover() { cat "$1" build/cargo/antt > "$2/objects"; }
build_image() { :; }
link() { cat build/stage1/bootstrap > "$2/$3"; }
optimize() { cat "$1" > "$2/object"; [ "$2" != "build/${FAIL:-}" ] || return 17; }
'''


class Bootstrap(Folder):
    script = (ROOT / 'rattle/bootstrap.sh').read_text()

    def test_both_parts_hold_the_whole_script(self):
        first, second = bootstrap_part.parts(self.script)
        self.assertTrue(self.script.startswith(first))
        self.assertTrue(self.script.endswith(second[second.index('echo "Stage 2"'):]))
        self.assertEqual(first + second[second.index('echo "Stage 2"'):], self.script)
        self.assertNotIn('rm -rf', second)
        self.assertIn('set -euo pipefail', second)
        self.assertIn('diff --recursive --brief build/stage4 build/stage5', second)

    def test_a_script_that_changed(self):
        for text in (self.script.replace('echo "Stage 2"', 'echo "Stage two"'), self.script + 'echo "Stage 2"\n',
                     self.script.replace(bootstrap_part.CLEAR, ':'), 'echo "Stage 2"\necho "Stage 0"\n' + bootstrap_part.CLEAR):
            with self.assertRaises(ValueError):
                bootstrap_part.parts(text)

    def part(self, name, **env):
        return subprocess.run([sys.executable, str(HERE / 'bootstrap_part.py'), name, str(self.dir)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, env={**os.environ, 'GITHUB_STEP_SUMMARY': str(self.dir / 'summary'), **env})

    def test_with_simulated_stages(self):
        self.write('rattle/bootstrap.sh', self.script)
        self.write('rattle/bootstrap/steps.sh', STEPS)
        self.write('rattle/bootstrap/mounts/generate.sh', '#!/bin/bash\n', 0o755)
        if not shutil.which('sha256sum'):
            self.write('bin/sha256sum', '#!/bin/bash\nexec shasum -a 256 "$@"\n', 0o755)
        path = f'{self.dir}/bin:{os.environ["PATH"]}'
        self.assertNotEqual(self.part('second', PATH=path).returncode, 0, 'it needs the first part')
        shutil.rmtree(self.dir / 'rattle/build')
        first = self.part('first', PATH=path)
        self.assertEqual(first.returncode, 0, first.stdout)
        self.assertFalse((self.dir / 'rattle/build/rattle').exists())
        broken = self.part('second', PATH=path, FAIL='stage5')
        self.assertEqual(broken.returncode, 17, broken.stdout)
        self.assertFalse((self.dir / 'rattle/build/rattle').exists())
        second = self.part('second', PATH=path)
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertIn('Stages 4 and 5 are equal', second.stdout)
        self.assertEqual((self.dir / 'rattle/build/rattle').read_text(), 'one\n')
        summary = (self.dir / 'summary').read_text()
        self.assertIn('**failed with 17**', summary)
        self.assertEqual(re.findall(r'\| (Stage \d) ', summary[summary.rindex('| Stage | Minutes |') + 1:]), ['Stage 2', 'Stage 3', 'Stage 4', 'Stage 5'])


class Scripts(Folder):
    def test_the_course(self):
        self.write('.github/ci/course.sh', (HERE / 'course.sh').read_text())
        self.write('antt/target/debug/antt', '#!/bin/bash\n', 0o755)

        def status():
            env = {key: value for key, value in os.environ.items() if key not in ('ANTT', 'GITHUB_STEP_SUMMARY')}
            return subprocess.run(['bash', str(self.dir / '.github/ci/course.sh')], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env).returncode

        self.assertEqual(status(), 0)
        self.write('docs/learn/01.md', '')
        self.assertEqual(status(), 1, 'a course that nobody checks')
        good, bad = ('import os, sys\nsys.exit(0 if os.access(sys.argv[sys.argv.index("--antt") + 1], os.X_OK) else 9)\n', 'import sys\nsys.exit(3)\n')
        for check, test, wanted in ((bad, good, 3), (good, bad, 3), (good, good, 0)):
            self.write('docs/learn/check.py', check)
            self.write('docs/learn/check_test.py', test)
            self.assertEqual(status(), wanted)

    def test_runner_changes_no_other_machine(self):
        env = {key: value for key, value in os.environ.items() if key != 'GITHUB_ACTIONS'}
        done = subprocess.run(['bash', str(HERE / 'runner.sh'), 'nothing'], stderr=subprocess.PIPE, env=env)
        self.assertEqual(done.returncode, 2)
        self.assertIn(b'only on a GitHub runner', done.stderr)


class Workflows(unittest.TestCase):
    """Reads the files as lines, since Python has no YAML of its own. The quick job runs actionlint as well."""
    files = {file.name: file.read_text() for file in (ROOT / '.github/workflows').glob('*.yml')}

    def jobs(self, name):
        text = self.files[name].split('\njobs:\n')[1]
        return dict(re.findall(r'^  (\w+):\n((?:(?:    .*|)\n)+)', text + '\n', re.M))

    def test_every_job_is_planned_and_required(self):
        jobs = self.jobs('checks.yml')
        self.assertEqual(sorted(jobs), sorted(['plan', 'required', *JOBS]))
        self.assertEqual(sorted(plan.plan(None)['jobs']), sorted(JOBS))
        self.assertIn(f'needs: [{", ".join(["plan", *JOBS])}]\n', jobs['required'])
        self.assertIn("if: github.repository == 'rattlelang/rattle' && always()\n", jobs['required'])

    def test_a_job_is_left_out_only_by_the_plan(self):
        for name, text in self.jobs('checks.yml').items():
            found = re.findall(r'^    if: (.*)$', text, re.M)
            planned = {'mac': 'mac', 'tests': 'tests'}
            if name in planned:
                self.assertEqual(found, [f"needs.plan.outputs.{planned[name]} == 'true'"])
            elif name in ('quick', 'antt'):
                self.assertEqual(found, [])

    def test_no_path_filter(self):
        self.assertNotIn('paths', self.files['checks.yml'].split('\njobs:\n')[0].replace('`paths`', ''))

    def test_pins_permissions_and_limits(self):
        for name, text in self.files.items():
            with self.subTest(name=name):
                for used in re.findall(r'uses: *(.*)', text):
                    self.assertRegex(used, r'^[\w-]+/[\w-]+@[0-9a-f]{40} # v[\d.]+$')
                self.assertEqual(text.count('uses: actions/checkout@'), text.count('persist-credentials: false'))
                self.assertNotRegex(text, r'pull_request_target|workflow_run:|secrets\.|: write|self-hosted|continue-on-error')
                self.assertRegex(text, r'(?m)^permissions:( \{\}|\n  contents: read)$')
                for job in self.jobs(name).values():
                    self.assertRegex(job, r'(?m)^    timeout-minutes: \d+$')

    def test_a_failure_inside_a_pipe_counts(self):
        """GitHub gives Bash `-o pipefail` only where a workflow names the shell."""
        for name in ('checks.yml', 'bootstrap.yml', 'nightly.yml'):
            self.assertRegex(self.files[name], r'\ndefaults:\n  run:\n    shell: bash\b')
            self.assertNotRegex(self.files[name].split('\njobs:\n')[1], r' shell:')

    def test_the_record_waits_for_every_job(self):
        jobs = self.jobs('nightly.yml')
        self.assertEqual(sorted(jobs), ['compiler', 'proofs', 'record', 'tests'])
        self.assertIn('needs: [compiler, tests, proofs]\n', jobs['record'])
        self.assertIn("if: github.repository == 'rattlelang/rattle' && always()\n", jobs['record'])
        for name in ('tests', 'proofs'):
            self.assertNotRegex(jobs[name], r'(?m)^    if:')
            self.assertIn('fail-fast: false\n', jobs[name])

    def test_no_expression_inside_a_script(self):
        """A title or a branch name could be a command there. They go through `env`."""
        for name, text in self.files.items():
            lines = text.splitlines()
            for i, line in enumerate(lines):
                begin = re.match(r'( *)(- )?run: *(.*)', line)
                if begin:
                    script, depth = [begin[3]], len(begin[1]) + len(begin[2] or '')
                    for after in lines[i + 1:]:
                        if after.strip() and len(after) - len(after.lstrip()) <= depth:
                            break
                        script.append(after)
                    self.assertNotIn('${{', '\n'.join(script), f'{name}:{i + 1}')


if __name__ == '__main__':
    unittest.main()
