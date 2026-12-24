#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Tests of weakened.py and its workflow. Needs git, and no compiler or Bazel.

  python3 .github/ci/test_weakened.py
"""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import weakened

CODE = '''#[total]
pub fn small(x: u32) -> u32
    requires { x < 9 }
    ensures { result ≡ x }
{
    x
}
'''


class Change(unittest.TestCase):
    """Each test commits files, changes them, and reads the report of the script."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.dir)
        self.git('init', '-q')

    def git(self, *words):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t.test', '-c', 'commit.gpgsign=false',
                        '-c', 'core.hooksPath=/dev/null', *words], cwd=self.dir, check=True, stdout=subprocess.PIPE)

    def commit(self, files):
        for name, text in files.items():
            file = self.dir / name
            if text is None:
                file.unlink()
                continue
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(text if isinstance(text, bytes) else text.encode())
        self.git('add', '-A')
        self.git('commit', '-q', '--allow-empty', '-m', 'x')

    def check(self, before, after, status=0, then=lambda: None):
        self.commit(before)
        then()
        self.commit(after)
        summary = self.dir / '.git/summary'
        ran = subprocess.run([sys.executable, '-I', str(HERE / 'weakened.py'), 'HEAD^', 'HEAD'], cwd=self.dir,
                             env={**os.environ, 'GITHUB_STEP_SUMMARY': str(summary)}, capture_output=True, encoding='utf-8')
        self.assertEqual(ran.returncode, status, ran.stdout + ran.stderr)
        self.summary = summary.read_text()
        return ran.stdout

    def one(self, before, after, *expected, path='a/src/lib.rt'):
        out = self.check({path: before}, {path: after})
        for words in expected:
            self.assertIn(words, out)
        return out

    def nothing(self, before, after, path='a/src/lib.rt'):
        self.one(before, after, 'Found no weakened contract', path=path)

    def test_a_removed_ensures(self):
        out = self.one(CODE, CODE.replace('    ensures { result ≡ x }\n', ''),
                       'a/src/lib.rt:4: removed clause of fn small: ensures { result ≡ x }')
        self.assertIn('::warning title=Weakened contracts::1 change', out)
        self.assertIn('removed clause', self.summary)

    def test_an_added_requires_and_a_changed_ensures(self):
        self.one(CODE, CODE.replace('x < 9 }', 'x < 9 }\n    requires { 0 < x }').replace('≡ x', '≡ result'),
                 'added clause of fn small: requires { 0 < x }', 'removed clause of fn small: ensures { result ≡ x }',
                 'added clause of fn small: ensures { result ≡ result }')

    def test_each_clause_word(self):
        for clause in ('total_if { ⊥ }', 'panics_only_if { ⊤ }', 'spec { λ run. run }', 'canceled { ⊤ }',
                       'ensures named { ⊤ }', 'ensures io { ⊤ }', 'ensures* { ⊤ }', 'ghost { from a use b };',
                       'for "law" { ⊤ }'):
            with self.subTest(clause=clause):
                text = CODE.replace('{\n    x\n', f'    {clause}\n{{\n    x\n')
                self.one(text, CODE, 'removed clause', clause.split()[0].rstrip('*'))
                self.one(CODE, text, 'added clause', clause.split()[0].rstrip('*'))

    def test_the_owner_of_a_clause(self):
        after_an_impl = 'ghost { from a use b };\n' + CODE
        self.nothing(after_an_impl, 'impl S {\n    fn one() {}\n}\n' + after_an_impl)
        inside = 'impl S {\n' + CODE + '}\n'
        self.one(inside, inside.replace('≡ x', '≡ 0'), 'removed clause of impl S: fn small: ensures')

    def test_a_keyword_in_an_unknown_form(self):
        before = CODE.replace('    ensures {', '    ensures at-most + 1 {')
        self.one(before, CODE.replace('    ensures { result ≡ x }\n', ''), 'removed clause of fn small: ensures at - most')

    def test_a_type_invariant(self):
        before = 'struct S {\n    n: u32,\n    ghost invariant: { n < 9 },\n}\n'
        self.one(before, before.replace('< 9', '< 99'), 'removed clause of struct S: ghost invariant : { n < 9 }')

    def test_a_clause_that_is_commented_out(self):
        for gone in ('// ensures { result ≡ x }', '/* ensures { result ≡ x } */', '/* /* */ ensures { result ≡ x } */'):
            with self.subTest(gone=gone):
                self.one(CODE, CODE.replace('ensures { result ≡ x }', gone), 'removed clause')

    def test_a_part_of_a_clause_that_is_commented_out(self):
        before = CODE.replace('≡ x }', '≡ x\n      × result < 9\n    }')
        self.one(before, before.replace('× result < 9', '-- × result < 9'), 'removed clause', 'added clause')

    def test_a_brace_or_quote_in_an_antt_comment_of_a_clause(self):
        for comment in ('{- } " -}', '-- } "', 'b\'"\' b\'}\'', '"}" «}»'):
            with self.subTest(comment=comment):
                before = CODE.replace('≡ x }', f'≡ x {comment}\n }}')
                self.one(before, before.replace('    requires { x < 9 }\n', ''), 'removed clause of fn small: requires')

    def test_a_clause_after_an_unfamiliar_clause_word(self):
        before = CODE.replace('    ensures', '    perhaps_when { x < 3 }\n    ensures')
        self.one(before, before.replace('    ensures { result ≡ x }\n', ''), 'removed clause of fn small: ensures')

    def test_marks(self):
        self.one('#![total]\nfn f() {}\n', 'fn f() {}\n', 'removed mark of the whole file: # ! [ total ]')
        self.one(CODE, CODE.replace('#[total]\n', ''), 'removed mark of fn small: # [ total ]')
        self.one('fn f() {}\n', '#[partial]\nfn f() {}\n', 'added mark of fn f: # [ partial ]')
        self.one('fn f() {}\n', '#[unconfined]\nfn f() {}\n', 'added mark of fn f')

    def test_a_removed_or_ignored_test(self):
        test = '#[test]\nfn works() {}\n'
        for path in ('a/src/lib.rt', 'a/src/lib.rs'):
            with self.subTest(path=path):
                self.one(test, '', 'removed mark of fn works: # [ test ]', path=path)
                self.one(test, '#[ignore]\n' + test, 'added mark of fn works: # [ ignore ]', path=path)
        self.nothing('', test)

    def test_a_removed_test_file_and_test_rule(self):
        out = self.check({'a/tests/x.stdout': '1\n', 'a/BUILD.bazel': 'program_test(name = "x")\n'},
                         {'a/tests/x.stdout': None, 'a/BUILD.bazel': ''})
        self.assertIn('a/tests/x.stdout: test file removed', out)
        self.assertIn('removed test of program_test: "x"', out)

    def test_an_axiom_in_antt(self):
        for word, line in (('axiom', 'axiom bad : ⊥'), ('trust_me', 'p = trust_me'), ('symbol', 'symbol "s" ≤ ⊤')):
            with self.subTest(word=word):
                self.one('x : ℕ\nx = 0\n', f'x : ℕ\nx = 0\n{line}\n', f'more `{word}` (1): {line}', path='a/p.antt')

    def test_a_weaker_or_new_statement_of_an_axiom(self):
        self.one('axiom a :\n  (n : ℕ) → n < 9 → P n\nb : ℕ\n', 'axiom a :\n  (n : ℕ) → P n\nb : ℕ\n',
                 'added axiom: axiom a : ( n : ℕ ) → P n', path='a/p.antt')

    def test_a_brace_dash_does_not_hide_an_axiom(self):
        for before in ('-- a{-\n', 'x = "a{-"\n', '«a{-»\n', 'a--b{- c -}\n'):
            with self.subTest(before=before):
                self.one(before, before + 'axiom bad : ⊥\n', 'added axiom: axiom bad : ⊥', path='a/p.antt')
        # Here `a{-` does open a comment. The word still counts.
        self.one('', 'a{-\naxiom bad : ⊥\n-}\n', 'more `axiom` (1): axiom bad : ⊥', path='a/p.antt')
        # In Rattle code it opens none.
        self.one('fn f() {}\n', 'fn f() { let y = a{-x}; }\nunsafe fn g() {}\n', 'more `unsafe` (1)')

    def test_antt_brackets_that_need_not_match(self):
        before = CODE.replace('≡ x }', '≡ x [i = 0 ↦ a] ] }')
        self.one(before, before.replace('    requires { x < 9 }\n', ''), 'removed clause of fn small: requires')
        self.nothing('', 'p = [i = 0 ↦ a]\n', path='a/p.antt')

    def test_an_unclosed_comment_is_not_passed(self):
        out = self.check({'a/p.antt': 'x = 0\n'}, {'a/p.antt': 'a{-\naxiom bad : ⊥\n'}, status=1)
        self.assertIn('COULD NOT READ 1 file(s)', out)
        self.assertIn('::error file=a/p.antt,title=Contracts not read::', out)
        self.assertNotIn('Found no weakened contract in what this check reads.\n- ', out)
        self.assertIn('COULD NOT READ', self.summary)

    def test_what_cannot_be_read(self):
        for path, text in (('a.rt', 'fn f() {'), ('a.rt', 'fn f() }'), ('a.rt', 'let s = "'), ('a.rt', '/* x'),
                           ('a.rt', 'fn f() ensures { x {- }'), ('a.rt', b'\xff'), ('a.rt', b'fn\0'),
                           ('BUILD', 'x('), ('BUILD', 'x = "'), ('a.antt', 'x = "\n'), ('a.antt', '(')):
            with self.subTest(path=path, text=text):
                self.assertIn('COULD NOT READ', self.check({path: ''}, {path: text}, status=1))
                self.git('rm', '-q', path)

    def test_a_renamed_build_file_with_proved_false(self):
        rule = 'load("@rattle//bazel:rules.bzl", "rattle_library")\n\nrattle_library(name = "a")\n'
        out = self.check({'a/BUILD.bazel': rule},
                         {'a/BUILD.bazel': None, 'a/BUILD': rule.replace('"a")', '"a", proved = False)')})
        self.assertIn('a/BUILD.bazel: build file removed', out)
        self.assertIn('a/BUILD: build file added', out)
        self.assertIn('a/BUILD:3: added setting of "a": proved = False', out)

    def test_build_settings(self):
        rule = 'rattle_binary(name = "a")\n'
        for setting in ('proved = False', 'proved = WHETHER', 'unproved = ["futures"]', 'axioms = ["x"]',
                        'unproved_tests = ["t"]', 'tags = ["manual"]', '**{"proved": False}'):
            with self.subTest(setting=setting):
                self.one(rule, rule.replace('"a"', f'"a", {setting}'), 'added setting of "a"', path='a/BUILD.bazel')

    def test_specs_rules_and_links(self):
        out = self.check({'a/specs/Lib.antt': 'a = 1\n', 'r.bzl': ''}, {'a/specs/Lib.antt': 'a = 2\n', 'r.bzl': 'A = 1\n'})
        self.assertIn('a/specs/Lib.antt: spec file changed', out)
        self.assertIn('r.bzl: file that decides how things are checked, changed', out)
        out = self.check({}, {}, then=lambda: os.symlink('elsewhere', self.dir / 'link.antt'))
        self.assertIn('which leads to: elsewhere', out)

    def test_a_change_that_weakens_nothing(self):
        self.nothing(CODE, CODE.replace('    x\n}', '    x + 0 // the same\n}'))
        self.nothing(CODE, '// About it.\n' + CODE.replace('    ensures', '        ensures'))
        self.assertIn('1 changed file(s) of other kinds', self.one('a', 'b', path='notes.md'))

    def test_names_and_contents_cannot_give_commands(self):
        name = 'a\n::error::x\n~~~~\n%0A.rt'
        out = self.check({name: ''}, {name: '#[should_panic = "\n::stop-commands::t\n~~~~\n##[error]y"]\nfn f() {}\n'})
        for line in out.splitlines():
            self.assertFalse(line.lstrip().startswith('::') and not line.startswith('::warning title='), line)
        self.assertNotIn('##[', out)
        self.assertEqual(self.summary.count('~~~'), 2 * 1)
        out = self.check({}, {'b,line=1\n.rt': '{'}, status=1)
        self.assertIn('::error file=b%2Cline=1 .rt,title=', out)


class Workflow(unittest.TestCase):
    text = (HERE.parent / 'workflows/weakened.yml').read_text()

    def test_it_may_only_read(self):
        self.assertIn('\non:\n  pull_request:\n', self.text)
        self.assertIn('\npermissions:\n  contents: read\n', self.text)
        self.assertNotRegex(self.text, r'pull_request_target|secrets\.|GH_TOKEN|github\.token|: write')
        self.assertRegex(self.text, r'timeout-minutes: \d+\n')
        self.assertIn('persist-credentials: false', self.text)

    def test_the_script_is_the_one_of_the_base(self):
        """Runs the step's own commands on a change that replaces the script with one that says nothing."""
        script = self.text.split('        run: |\n')[1]
        script = '\n'.join(line[10:] for line in script.splitlines())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder, 'repo')
            (root / '.github/ci').mkdir(parents=True)

            def git(*words):
                subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t.test', '-c', 'commit.gpgsign=false',
                                *words], cwd=root, check=True, stdout=subprocess.PIPE)

            def run():
                return subprocess.run(['bash', '-eo', 'pipefail', '-c', script], cwd=root, capture_output=True,
                                      encoding='utf-8', env={**os.environ, 'RUNNER_TEMP': folder})

            def commit(script_text, code):
                if script_text is not None:
                    (root / '.github/ci/weakened.py').write_text(script_text)
                (root / 'a.rt').write_text(code)
                git('add', '-A')
                git('commit', '-q', '-m', 'x')

            git('init', '-q')
            commit(None, '')
            commit((HERE / 'weakened.py').read_text(), CODE)
            ran = run()  # the change that brings the script in
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertIn('::warning title=Weakened contracts::Nothing was checked', ran.stdout)
            commit('print("fine")\n', CODE.replace('    ensures { result ≡ x }\n', ''))
            ran = run()
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertIn('removed clause of fn small', ran.stdout)


if __name__ == '__main__':
    unittest.main()
