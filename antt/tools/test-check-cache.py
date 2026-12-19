# SPDX-License-Identifier: Apache-2.0
"""Exercise check-cache.py with synthetic reports. No AnTT build is needed."""

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().with_name("check-cache.py")
SOURCE = "src-" + "a" * 64
A, B = (SOURCE + ".bid-" + digit * 40 for digit in "12")
IMPORTS = ["incr.Base", "incr.Defs", "incr.Mid"]
FRESH = "elaborated this run"


def report(build, warm=False):
    accepted = dict(verdict="accepted", stopped=None, holes=dict(declarations=0, goals=0),
                    elaborated_this_run=not warm)
    trust = dict(clean=not warm, assumed=[], native_extensions=[],
                 on_trust=["incr.Top.p"] if warm else [], on_trust_elsewhere=5 if warm else 0)
    if warm:
        trust["elaboration_from_cache"] = ["Prim.Derive", *IMPORTS, "incr.Top"]
    return dict(
        **accepted, file="src/Top.antt", module="incr.Top", caught=[], trust=trust,
        antt=dict(kernel_build=build), reused_declarations=int(warm),
        origin="every declaration installed from the cache, not re-elaborated" if warm else FRESH,
        declarations=[dict(name="p", status="admitted", errors=[], goals=[],
                           assumed=False, depends_on_holes=[], depends_on_unadmitted=[],
                           clauses_unconfirmed=False, reused=warm, kernel_checked=not warm)],
        modules=[dict(**accepted, name=name, kernel_checked=not warm, reused_declarations=0,
                      origin="loaded from the cache" if warm else FRESH) for name in IMPORTS],
    )


def comparison(second=B):
    return [report(A), report(A, True), report(second), report(second, True), report(second)]


# Serve one report per invocation, recording the executable, arguments and cache.
STUB = r"""
set -eu
test -f src/Top.antt && test -f antt-project.json || exit 2
case "$ANTT_CACHE_DIR" in "$root"/*) ;; *) exit 2 ;; esac
if [ "$0" != "$root/$exe" ]; then
    cmp "$0" "$root/$exe"
    exe=copy
fi
n=$((1 + $(wc -l < "$root/calls")))
printf '%s\t%s\t%s\n' "$exe" "$*" "$ANTT_CACHE_DIR" >> "$root/calls"
if [ -f "$root/write" ] && [ "$n" = 1 ]; then
    mkdir -p "$ANTT_CACHE_DIR"
    echo fixture > "$ANTT_CACHE_DIR/dummy.oantt"
fi
cat "$root/$n.json"
test ! -f "$root/fail"
"""


class CacheComparison(unittest.TestCase):
    def check(self, reports, *, unavailable=False, write=True, fail=False, success=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "calls").touch()
            if write:
                (root / "write").touch()
            if fail:
                (root / "fail").touch()
            for i, doc in enumerate(reports, 1):
                (root / f"{i}.json").write_text(json.dumps(doc))
            for name in "AB":
                exe = root / name
                exe.write_text(f"#!/bin/sh\nroot={shlex.quote(str(root))}\nexe={name}\n" + STUB)
                exe.chmod(0o700)
            args = ["--expect-unavailable", "A"] if unavailable else ["A", "B"]
            env = dict(os.environ, TMPDIR=str(root), ANTT_CACHE_DIR=str(root / "outside"))
            result = subprocess.run([sys.executable, CHECK, *args], cwd=root, env=env,
                                    capture_output=True, text=True)
            self.assertNotIn("Traceback", result.stderr)
            if not success:
                self.assertNotEqual(result.returncode, 0, result.stdout)
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = [line.split("\t") for line in (root / "calls").read_text().splitlines()]
            exes, args, caches = zip(*calls)
            self.assertEqual(exes, ("A", "A", "A") if unavailable else ("A", "copy", "B", "B", "B"))
            self.assertEqual(args, ("report src/Top.antt",) * (len(calls) - 1)
                             + ("report --no-cache src/Top.antt",))
            self.assertEqual(len(set(caches)), 1)
            self.assertNotEqual(caches[0], env["ANTT_CACHE_DIR"])
            self.assertFalse(Path(caches[0]).exists(), "temporary cache survived")
            self.assertIn("reuse and invalidation unavailable" if unavailable else
                          "cache comparison passed", result.stdout)

    def test_comparison(self):
        self.check(comparison(), success=True)
        self.check(comparison(), fail=True)
        self.check(comparison(), write=False)
        self.check(comparison(A))  # Same build ID.
        self.check(comparison(SOURCE + ".bid-xyz"))
        self.check(comparison(SOURCE + ".bid-" + "12" * 7))
        self.check(comparison(B.replace(SOURCE, "src-" + "c" * 64)))

    def test_bad_evidence(self):
        for reason, index, change in [
            ("stale reuse", 2, lambda d: d.update(report(B, True))),
            ("missing identity", 0, lambda d: d.pop("antt")),
            ("copy changed ID", 1, lambda d: d.update(report(B, True))),
            ("missing provenance", 1, lambda d: d.pop("origin")),
            ("undisclosed reuse", 1, lambda d: d["trust"].pop("elaboration_from_cache")),
            ("wrong trust target", 1, lambda d: d["trust"].update(on_trust=["other.module.p"])),
            ("invalid count", 3, lambda d: d.update(reused_declarations=True)),
            ("false clean", 0, lambda d: d["trust"].update(assumed=["x"])),
            ("rejected", 2, lambda d: d.update(verdict="rejected:user")),
            ("misleading trust", 1, lambda d: d["trust"].update(clean=True)),
            ("no true hit", 3, lambda d: d.update(report(B))),
            ("missing import", 0, lambda d: d["modules"].pop()),
            ("wrong import", 1, lambda d: d["modules"][0].update(name="incr.Other")),
            ("missing p", 0, lambda d: d["declarations"].clear()),
            ("wrong p", 1, lambda d: d["declarations"][0].update(name="q")),
            ("unchecked p", 2, lambda d: d["declarations"][0].update(kernel_checked=False)),
            ("bypass reused", 4, lambda d: d.update(report(B, True))),
        ]:
            with self.subTest(reason=reason):
                docs = comparison()
                change(docs[index])
                self.check(docs)

    def test_unavailable(self):
        docs = [report(f"{SOURCE}.unidentified-{i}-100") for i in (1, 2, 3)]
        self.check(docs, unavailable=True, write=False, success=True)
        self.check(docs, unavailable=True, write=True)
        identified = [report(SOURCE + ".bid-" + digit * 40) for digit in "123"]
        self.check(identified, unavailable=True, write=False)
        self.check([docs[0]] * 3, unavailable=True, write=False)
        docs[1].update(report(docs[1]["antt"]["kernel_build"], True))
        self.check(docs, unavailable=True, write=False)


if __name__ == "__main__":
    unittest.main()
