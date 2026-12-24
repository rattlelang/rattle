#!/usr/bin/env python3
# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Lists what a change does that can make a proof or a test say less.

  weakened.py BASE HEAD     two commits of the repository in the current folder

It compares each changed file before and after, and lists contract clauses, marks, axioms, build
settings and tests that differ. It proves nothing and judges nothing: a reviewer does that. It exits
with 1 if it couldn't read something, since then the list may be short. docs/ci.md says what it misses.

The idea of reporting weakened contracts on a pull request comes from rattle-foundation.
"""
import collections, os, re, subprocess, sys

# Words that each widen what is assumed. They are counted in the whole text, comments too, so that no
# mistake about where a comment ends can hide one.
TRUSTED = ('axiom', 'axioms', 'symbol', 'trust_me', 'postulate', 'sorry', 'unsafe', 'extern', 'unproved')
CLAUSES = ('requires', 'ensures', 'total_if', 'panics_only_if', 'spec', 'canceled', 'always', 'ghost', 'for')
HARMLESS = ('inline', 'cold', 'doc', 'must_use', 'derive', 'rattlefmt', 'allow', 'warn', 'deny', 'clippy')
BUILD_SETTINGS = ('proved', 'unproved', 'unproved_tests', 'axioms', 'tags', 'target_compatible_with')

# Matched in order. `open` marks what has no end, and `other` takes any one character.
STRING = r'"(?:\\.|[^"\\])*"'
RUST = re.compile(r'''(?P<space>\s+) | (?P<comment>//[^\n]*) | (?P<block>/\*)
  | (?P<text> [bc]?r(?P<hashes>\#*)".*?"(?P=hashes) | [bc]?''' + STRING + r'''
      | b?'(?:\\x[0-9a-fA-F]{2}|\\u\{[0-9a-fA-F_]+\}|\\.|[^\\'\n])' )
  | (?P<word>\w[\w']*) | (?P<open>") | (?P<other>.)''', re.S | re.X)
# AnTT: a name runs until white space or one of these marks, so `a--b` is a name, but `a{-` opens a comment.
ANTT = re.compile(r'''(?P<space>\s+) | (?P<comment>--[^\n]*) | (?P<block>\{-)
  | (?P<text> "(?:\\.|[^"\\\n])*" | «[^»\n]*» | b'(?:\\x[0-9a-fA-F]{2}|\\.|[^'\\\n])' )
  | (?P<open>["«]) | (?P<word>[^\s(){}⦃⦄.;,@"«»]+) | (?P<other>.)''', re.S | re.X)
STARLARK = re.compile(r'''(?P<space>\s+|\\\n) | (?P<comment>\#[^\n]*)
  | (?P<text> [rb]{0,2}(?: """(?:\\.|[^\\])*?""" | \'\'\'(?:\\.|[^\\])*?\'\'\' | "(?:\\.|[^"\\\n])*" | '(?:\\.|[^'\\\n])*' ))
  | (?P<word>\w+) | (?P<open>["']) | (?P<other>==|!=|<=|>=|\+=|.)''', re.S | re.X)
BRACKETS = {')': '(', ']': '[', '}': '{'}


class Unread(Exception):
    pass


def line_of(source, at):
    return source.count('\n', 0, at) + 1


def scan(pattern, source, at=0):
    """Yields (text, offset) for each token from `at` on, without white space and comments."""
    while at < len(source):
        found = pattern.match(source, at)
        kind = found.lastgroup
        if kind == 'open':
            raise Unread(f'line {line_of(source, at)}: a quote that nothing closes')
        if kind == 'block':  # block comments nest, in Rust and in AnTT
            opener = found[0]
            closer = '*/' if opener == '/*' else '-}'
            depth, end = 1, found.end()
            while depth:
                step = re.compile(re.escape(opener) + '|' + re.escape(closer)).search(source, end)
                if not step:
                    raise Unread(f'line {line_of(source, at)}: a comment that nothing closes')
                depth += 1 if step[0] == opener else -1
                end = step.end()
            at = end
            continue
        at = found.end()
        if kind not in ('space', 'comment'):
            yield found[0], found.start()


def balanced(tokens, source, brackets=BRACKETS):
    """The same tokens, if their brackets match."""
    open_ones = []
    for text, at in tokens:
        if text in brackets.values():
            open_ones.append((text, at))
        elif text in brackets:
            if not open_ones or open_ones.pop()[0] != brackets[text]:
                raise Unread(f'line {line_of(source, at)}: a `{text}` that closes nothing')
    if open_ones:
        raise Unread(f'line {line_of(source, open_ones[-1][1])}: a `{open_ones[-1][0]}` that nothing closes')
    return tokens


def rust_tokens(source, with_clauses):
    """Tokens of a .rs or .rt file. In a .rt file, the braces of a clause or of ghost code hold AnTT, which has
    other comments and quotes. So their tokens are read as AnTT, and marked as inside."""
    tokens, at, inside = [], 0, set()
    stream = scan(RUST, source)
    waiting = None  # after a clause word: how many tokens may still come before its `{`
    while (next_one := next(stream, None)) is not None:
        text, at = next_one
        if with_clauses and waiting is not None and text == '{':
            depth = 0
            for inner, where in scan(ANTT, source, at):
                inside.add(len(tokens))
                tokens.append((inner, where))
                depth += {'{': 1, '}': -1}.get(inner, 0)
                if not depth:
                    stream = scan(RUST, source, where + 1)
                    break
            else:
                raise Unread(f'line {line_of(source, at)}: a `{{` that nothing closes')
            waiting = None
            continue
        law = text.startswith('"') and tokens and tokens[-1][0] == 'for'
        if law or (text in CLAUSES[:-1] or text == 'prove') and (not tokens or tokens[-1][0] != '.'):
            waiting = 4
        elif waiting is not None:
            waiting = waiting - 1 if waiting and re.fullmatch(r"\w[\w']*|[*!:=]", text) else None
        tokens.append((text, at))
    outer = [token for i, token in enumerate(tokens) if i not in inside]
    balanced(outer, source)
    return tokens


def joined(tokens, start, end):
    return ' '.join(text for text, _ in tokens[start:end])


def closing(tokens, start):
    """The index after the bracket that closes tokens[start]."""
    depth, opener = 0, tokens[start][0]
    closer = next(close for close, open_one in BRACKETS.items() if open_one == opener)
    for i in range(start, len(tokens)):
        depth += (tokens[i][0] == opener) - (tokens[i][0] == closer)
        if not depth:
            return i + 1
    return len(tokens)


def rust_items(source, with_clauses):
    """Yields (kind, owner, text, offset) for the clauses and marks of a .rt or .rs file."""
    tokens = rust_tokens(source, with_clauses)
    words = [text for text, _ in tokens]
    impl, item = '', ''
    depth, impl_depth = 0, 0  # braces around the current token, and around the last `impl`
    pending = []  # marks that wait for the name of what follows them
    i = 0
    while i < len(tokens):
        text, at = tokens[i]
        after = words[i + 1] if i + 1 < len(words) else ''
        depth += (text == '{') - (text == '}')
        if text == '}' and impl and depth <= impl_depth:  # the `impl` has ended
            impl, item = '', ''
        if text == '#' and (after == '[' or words[i + 1:i + 3] == ['!', '[']):
            start = i + 1 if after == '[' else i + 2
            end = closing(tokens, start)
            name = words[start + 1] if start + 1 < end else ''
            if name not in HARMLESS:
                if after == '[':
                    pending.append((joined(tokens, i, end), at))
                else:
                    yield 'mark', 'the whole file', joined(tokens, i, end), at
            i = end
            continue
        if text in ('fn', 'struct', 'enum', 'trait', 'mod', 'type', 'const', 'static') and re.match(r'\w', after):
            item = f'{text} {after}'
            for mark, where in pending:
                yield 'mark', f'{impl}{item}', mark, where
            pending = []
        elif text == 'impl' and (i == 0 or words[i - 1] in ('}', ';', ']', '{', 'unsafe')):
            end = next((j for j in range(i, min(i + 40, len(words))) if words[j] in ('{', 'where')), i + 1)
            impl, impl_depth = joined(tokens, i, end) + ': ', depth
            for mark, where in pending:
                yield 'mark', impl, mark, where
            pending = []
        elif with_clauses and text in CLAUSES and (i == 0 or words[i - 1] != '.'):
            j = i + 1
            if text == 'for':  # a clause only as `for "..." ..`
                is_clause = after.startswith('"')
            else:
                while j < min(i + 5, len(words)) and re.fullmatch(r"\w[\w']*|[*!:=]", words[j]):
                    j += 1
                # `requires`, `ensures` and `ghost` are keywords, so one in a form unknown here counts too.
                is_clause = text in ('requires', 'ensures', 'ghost') or (j < len(words) and words[j] == '{')
            if is_clause:
                while j < len(words) and words[j] not in ('{', ';', ',', '}'):
                    j = closing(tokens, j) if words[j] in ('(', '[') else j + 1
                end = closing(tokens, j) if j < len(words) and words[j] == '{' else j
                # `ghost { .. }` outside all braces belongs to the file, whatever stands above it.
                owner = '' if text == 'ghost' and after == '{' and not depth else f'{impl}{item}'
                yield 'clause', owner, joined(tokens, i, end), at
                i = max(end, i + 1)
                continue
        i += 1
    for mark, where in pending:
        yield 'mark', f'{impl}{item}', mark, where


def antt_items(source):
    """Yields each axiom with its whole statement, which ends where a line starts that is indented no further."""
    # `[` and `]` are characters of a name in AnTT, as in `[i = 0 ↦ a]`, so they needn't match.
    tokens = balanced(list(scan(ANTT, source)), source, {')': '(', '}': '{'})

    def column(at):
        return at - (source.rfind('\n', 0, at) + 1)

    for i, (text, at) in enumerate(tokens):
        if text in ('axiom', 'symbol'):
            line = source[at - column(at):at]
            indent = len(line) - len(line.lstrip())
            end = i + 1
            while end < len(tokens):
                where = tokens[end][1]
                if not source[where - column(where):where].strip() and column(where) <= indent:
                    break
                end += 1
            yield 'axiom', '', joined(tokens, i, end), at


def starlark_items(source):
    """Yields the settings that weaken a build, and each test rule by its name."""
    tokens = balanced(list(scan(STARLARK, source)), source)
    words = [text for text, _ in tokens]
    calls = []  # (end, its name) of each call around the current token

    def name_of(start, end):
        for i in range(start, end - 2):
            if words[i] == 'name' and words[i + 1] == '=':
                return words[i + 2]
        return ''

    for i, (text, at) in enumerate(tokens):
        while calls and i >= calls[-1][0]:
            calls.pop()
        if text == '(' and i and re.fullmatch(r'\w+', words[i - 1]):
            end = closing(tokens, i)
            name = name_of(i, end)
            calls.append((end, name))
            if words[i - 1].endswith('_test') or words[i - 1] == 'test_suite':
                yield 'test', words[i - 1], name or joined(tokens, i - 1, end), at
        key = text.strip('"\'')
        if key in BUILD_SETTINGS and i + 1 < len(words) and words[i + 1] in ('=', ':', '+='):
            end = i + 2
            while end < len(words) and words[end] not in (',', ')', ']', '}'):
                end = closing(tokens, end) if words[end] in BRACKETS.values() else end + 1
            yield 'setting', calls[-1][1] if calls else '', joined(tokens, i, end), at


def language(path):
    name = path.rsplit('/', 1)[-1]
    if name.endswith(('.rt', '.rs', '.antt')):
        return name.rsplit('.', 1)[-1]
    if name in ('BUILD', 'BUILD.bazel', 'MODULE.bazel', 'WORKSPACE', 'WORKSPACE.bazel') or name.endswith('.bzl'):
        return 'starlark'


def items(path, source):
    kind = language(path)
    if kind == 'antt':
        return list(antt_items(source))
    if kind == 'starlark':
        return list(starlark_items(source))
    return list(rust_items(source, kind == 'rt')) if kind else []


def is_test_file(path):
    return re.search(r'(^|/)(tests?|fixtures)/|(_test|_tests)\.\w+$|(^|/)test_[^/]*$', path) is not None


def about_the_file(status, path):
    """What a change to this path says by itself. `status` is git's A, D or M."""
    name = path.rsplit('/', 1)[-1]
    done = {'A': 'added', 'D': 'removed'}.get(status, 'changed')
    if status == 'D' and is_test_file(path):
        yield 'test file removed'
    if name in ('BUILD', 'BUILD.bazel') and status != 'M':
        yield f'build file {done} (a renamed one shows as removed and added)'
    if name.endswith('.bzl') or name in ('.bazelrc', 'antt-project.json', 'model.lock'):
        yield f'file that decides how things are checked, {done}'
    if status != 'A' and re.search(r'(^|/)specs/', path):
        yield f'spec file {done}: clauses that use it may now say less'
    if path.startswith('.github/'):
        yield f'the checks themselves, {done}'


def compare(path, before, after):
    """`before` and `after` are texts, or None where there is no file. Returns (what, line, text) triples."""
    found = []
    old = items(path, before) if before is not None else []
    new = items(path, after) if after is not None else []
    for verb, these, others, source in (('removed', old, new, before), ('added', new, old, after)):
        left = collections.Counter(item[:3] for item in others)
        for kind, owner, text, at in these:
            if left[kind, owner, text]:
                left[kind, owner, text] -= 1
            # A new test or axiom-free file weakens nothing: only their loss, or a new axiom, counts.
            elif not (kind == 'test' and verb == 'added' or kind == 'axiom' and verb == 'removed'
                      or verb == 'added' and re.fullmatch(r'#\ \[ (test )?\]|proved = True', text)):
                found.append((f'{verb} {kind}' + (f' of {owner.rstrip(": ")}' if owner else ''),
                              line_of(source, at), text))
    if language(path) and after is not None:
        words = TRUSTED + (('manual',) if language(path) == 'starlark' else ())
        if language(path) == 'rs':  # in Rust, `axiom` and the like are ordinary names
            words = ('unsafe', 'extern')
        for word in words:
            pattern = re.compile(rf'(?<![\w-]){word}(?![\w-])')
            more = len(pattern.findall(after)) - len(pattern.findall(before or ''))
            if more > 0:
                seen = collections.Counter((before or '').split('\n'))
                for number, line in enumerate(after.split('\n'), 1):
                    if pattern.search(line):
                        if seen[line]:
                            seen[line] -= 1
                        else:
                            found.append((f'more `{word}` ({more})', number, line.strip()))
    return found


def git(*words):
    return subprocess.run(['git', *words], check=True, stdout=subprocess.PIPE).stdout


def changes(base, head):
    fields = git('diff', '--raw', '-z', '--no-renames', '--no-abbrev', '--ignore-submodules=none',
                 base, head, '--').split(b'\0')
    for meta, path in zip(fields[0::2], fields[1::2]):
        old_mode, new_mode, old, new, status = meta.decode().lstrip(':').split()
        yield status[0], path.decode('utf-8', 'backslashreplace'), (old_mode, old), (new_mode, new)


def content(mode, sha):
    """The text of one side, or None if that side has no file."""
    if mode == '000000':
        return None
    raw = git('cat-file', 'blob', sha)
    if b'\0' in raw:
        raise Unread('it holds a zero byte')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        raise Unread('it is not UTF-8') from None


def examine(base, head):
    """Returns the findings (path, what, line, text), what couldn't be read (path, why) and the other paths."""
    findings, unread, others = [], [], []
    for status, path, old, new in changes(base, head):
        findings += [(path, what, 0, '') for what in about_the_file(status, path)]
        if '160000' in (old[0], new[0]):
            unread.append((path, 'a submodule, whose files are not here'))
            continue
        if '120000' in (old[0], new[0]):
            target = git('cat-file', 'blob', new[1] if new[0] != '000000' else old[1]).decode('utf-8', 'replace')
            findings.append((path, 'symbolic link added, changed or removed, which leads to', 0, target))
        if not language(path):
            others.append(path)
            continue
        sides = []
        for mode, sha in (old, new):
            try:
                sides.append(None if mode == '120000' else content(mode, sha))
                if sides[-1] is not None:
                    items(path, sides[-1])
            except (Unread, RecursionError) as error:
                unread.append((path, f'{"before" if not sides else "after"} the change, {error}'))
                sides = None
                break
        if sides:
            findings += [(path, *found) for found in compare(path, *sides)]
    return findings, unread, others


def clean(text, limit=200):
    """One line of printable text that GitHub reads as no command and no markup fence."""
    text = ''.join(c if c.isprintable() else ' ' for c in text)
    text = text.replace('##[', '##(').replace('~~~', '~ ~ ~')
    return text if len(text) <= limit else text[:limit] + ' ...'


def escaped(text):
    """For a property of a workflow command."""
    return clean(text).replace('%', '%25').replace(':', '%3A').replace(',', '%2C')


def report(findings, unread, others):
    lines = []
    if unread:
        lines += [f'COULD NOT READ {len(unread)} file(s). The list below may be short. Read these by hand.']
        lines += [f'- {clean(path)}: {clean(why)}' for path, why in unread]
    lines += [f'{len(findings)} change(s) that can weaken what is proved or tested. A reviewer decides.' if findings
              else 'Found no weakened contract in what this check reads. docs/ci.md says what it misses.']
    for path, what, line, text in findings:
        lines.append(f'- {clean(path)}{f":{line}" if line else ""}: {clean(what)}' + (f': {clean(text)}' if text else ''))
    if others:
        lines.append(f'{len(others)} changed file(s) of other kinds were not read.')
    return lines


def main():
    findings, unread, others = examine(*sys.argv[1:3])
    lines = report(findings, unread, others)
    print('\n'.join(lines))
    for path, why in unread:
        print(f'::error file={escaped(path)},title=Contracts not read::{clean(why).replace("%", "%25")}')
    if findings:
        print(f'::warning title=Weakened contracts::{len(findings)} change(s) to look at, listed in the summary')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        text = '\n'.join(lines)
        if len(text.encode()) > 900_000:  # GitHub takes 1 MiB
            text = 'CUT SHORT. The log of the step has the whole list.\n' + text.encode()[:900_000].decode('utf-8', 'ignore')
        with open(summary, 'a', encoding='utf-8') as out:
            out.write(f'## Weakened contracts\n\n~~~~text\n{text}\n~~~~\n')
    return 1 if unread else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(errors='replace')
    sys.exit(main())
