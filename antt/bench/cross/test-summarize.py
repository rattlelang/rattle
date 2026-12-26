# SPDX-License-Identifier: Apache-2.0
"""Check summarize.py on made-up runs, including short rows and repeated headers.
Nothing is measured.

What test-summarize.tsv's rows are there to show, by system:

  antt       its bases succeed, so its costs are differences (antt_nf_1000's is from antt_base),
             and so is that of a real.sh row put under its label
  smalltt    its base fails in every repetition: "n/a", beside the case's own range and counts
  agda       its base times out once in three, and the median of the other two is subtracted;
             it has no agda_base, so agda_conv_1000 says "n/a" although its "base" succeeded
  lean       it has no base rows: "n/a"; a case that fails in every repetition still says why
  cctt       its cctt_base is killed in every repetition: "n/a"
  antt-real  real.sh's rows under a label of their own, which has no base: the whole wall time
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

EXPECTED = """\
### Wall time per test definition, seconds: median(case) − median(base); [min–max of case] over n runs

| case | antt | smalltt | agda | lean | cctt | antt-real |
|---|---|---|---|---|---|---|
| base | 0.100 [0.10–0.12] n=3 | failed (exit 1) | 0.320 [0.30–0.34] n=2 (1× timeout) | — | — | — |
| convn1M | 0.420 [0.50–0.58] n=3 | n/a [1.00–1.20] n=3 | 2.800 [3.00–3.20] n=3 | n/a [39.00–40.00] n=3 | — | — |
| convn10M | 0.520 [0.60–0.66] n=3 | n/a [2.00–2.40] n=2 (1× timeout) | 28.880 [29.00–29.40] n=2 (1× timeout) | stack overflow | — | — |
| antt_base | 0.210 [0.20–0.22] n=2 | — | — | — | — | — |
| cctt_base | — | — | — | — | out of memory | — |
| antt_nf_1000 | 1.020 [1.20–1.26] n=2 | — | — | — | — | — |
| cctt_nf_1000 | — | — | — | — | n/a [0.80–0.90] n=2 | — |
| agda_conv_1000 | — | — | n/a [10.00–10.40] n=2 | — | — | — |
| real-lib | 11.900 [12.00–12.00] n=1 | — | — | — | — | 12.300 [12.10–12.50] n=2 |

### Peak resident memory of the whole process, MB (median over successful runs)

| case | antt | smalltt | agda | lean | cctt | antt-real |
|---|---|---|---|---|---|---|
| base | 20 | — | 60 | — | — | — |
| convn1M | 22 | 100 | 200 | 300 | — | — |
| convn10M | 24 | 400 | 1000 | — | — | — |
| antt_base | 20 | — | — | — | — | — |
| cctt_base | — | — | — | — | — | — |
| antt_nf_1000 | 30 | — | — | — | — | — |
| cctt_nf_1000 | — | — | — | — | 50 | — |
| agda_conv_1000 | — | — | 700 | — | — | — |
| real-lib | 900 | — | — | — | — | 900 |
"""

HEADER = "system\tcase\trep\twall_s\tuser_s\tsys_s\tmaxrss_kb\texit\tload1\tdetail\n"

# Lines 5 and 6 have the seven fields a runner writes when /usr/bin/time left no figures.
# Lines 8 to 10 have incomplete names and line 11 has no exit status. Lines 12 to 15
# keep their status. The rest cover shifted fields, missing names and partial headers.
CUT_SHORT = HEADER + """\
antt\tbase\t1\t0.10\t0.08\t0.01\t20480\t0\t0.10\tok
antt\tconvn1M\t1\t0.50\t0.48\t0.01\t22528\t0\t0.10\tok

antt\tconvn1M\t2\t\t137\t0.10\tFAILED: Killed
lean\tconvn1M\t1\t\t137\t0.10\tFAILED: Killed
lean\tconvn1M\t2\t600.02\t600.00\t0.01\t307200\t124\t0.10\t
antt
antt\tconvn1M
antt\t\t1
antt\tconvn1M\t3\t0.58\t0.56\t0.01\t49152\t
antt\tconvn1M\t4\t0.54\t0.52\t0.01\t26624\t0
antt\tconvn1M\t5\t0.62\t0.60\t0.01\t28672\t0\t0.10
antt\tconvn1M\t6\t600.02\t600.00\t0.01\t307200\t124\t0.10
lean\tconvn1M\t3\t1.00\t0.98\t0.01\t307200\t137
antt\tconvn1M\t7\t0.50\t0.48\t0.01\t137\t0.10\tFAILED: Killed
antt\t\t1\t0.50\t0.48\t0.01\t22528\t0
\tbase\t1\t0.50\t0.48\t0.01\t22528\t0\t0.10
antt\tconvn1M\t8\t\t124\t0.10\t1 declaration(s) admitted\t0
antt\tconvn1M\t9\t0.5\t0.4\t0\t\t0
system\tcase\trep
antt\tconvn1M\t10\t\t124\t0.10\t1 declaration(s) admitted\t137\tmore\ttext
system\tcase\trep\twall_
system\tcase\trep\t
antt\tconvn1M\t11\t0.5\t0.4\t0\t1024\t256
""" + "antt\tconvn1M\t12\t0.5\t0.4\t0\t" + "9" * 400 + "\t0\n"

EXPECTED_CUT_SHORT = """\
### Wall time per test definition, seconds: median(case) − median(base); [min–max of case] over n runs

| case | antt | lean |
|---|---|---|
| base | 0.100 [0.10–0.10] n=1 | — |
| convn1M | 0.440 [0.50–0.62] n=3 (9× row cut short/timeout) | out of memory/row cut short/timeout |

### Peak resident memory of the whole process, MB (median over successful runs)

| case | antt | lean |
|---|---|---|
| base | 20 | — |
| convn1M | 26 | — |
"""

NOTES_CUT_SHORT = """\
{0}:5: row cut short (7 of 10 fields): counted as a failed run
{0}:6: row cut short (7 of 10 fields): counted as a failed run
{0}:8: row cut short (1 of 10 fields): left out, incomplete system or case
{0}:9: row cut short (2 of 10 fields): left out, incomplete system or case
{0}:10: row cut short (3 of 10 fields): left out, incomplete system or case
{0}:11: row cut short (8 of 10 fields): counted as a failed run
{0}:16: row cut short (9 of 10 fields): counted as a failed run
{0}:17: row cut short (8 of 10 fields): left out, incomplete system or case
{0}:18: row cut short (9 of 10 fields): left out, incomplete system or case
{0}:19: row cut short (8 of 10 fields): counted as a failed run
{0}:20: row cut short (8 of 10 fields): counted as a failed run
{0}:21: incomplete header, left out
{0}:22: incomplete benchmark row: counted as a failed run
{0}:23: incomplete header, left out
{0}:24: incomplete header, left out
{0}:25: row cut short (8 of 10 fields): counted as a failed run
{0}:26: row cut short (8 of 10 fields): counted as a failed run
"""

FIRST = HEADER + "antt\tbase\t1\t0.10\t0.08\t0.01\t20480\t0\t0.10\tok\n"
# real.sh can leave a tab in the detail.
SECOND = HEADER + "antt-real\treal-lib\t1\t12.10\t12.08\t0.01\t921600\t0\t0.10\tok\t1 admitted\n"
THIRD = HEADER + "system\treal-lib\t1\t11.00\t10.98\t0.01\t819200\t0\t0.10\tok\n"

EXPECTED_JOINED = """\
### Wall time per test definition, seconds: median(case) − median(base); [min–max of case] over n runs

| case | antt | antt-real | system |
|---|---|---|---|
| base | 0.100 [0.10–0.10] n=1 | — | — |
| real-lib | — | 12.100 [12.10–12.10] n=1 | 11.000 [11.00–11.00] n=1 |

### Peak resident memory of the whole process, MB (median over successful runs)

| case | antt | antt-real | system |
|---|---|---|---|
| base | 20 | — | — |
| real-lib | — | 900 | 800 |
"""


def summarize(*files):
    # the tables hold characters outside ASCII, whatever this machine's locale is
    return subprocess.run(
        [sys.executable, HERE / "summarize.py", *files],
        capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})


class Summary(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def written(self, name, text):
        path = self.folder / name
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def test_no_difference_from_a_base_that_never_succeeded(self):
        result = summarize(HERE / "test-summarize.tsv")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, EXPECTED)

    def test_a_row_cut_short_is_a_failed_run_and_is_named(self):
        path = self.written("cut-short.tsv", CUT_SHORT)
        result = summarize(path)
        self.assertEqual(result.stderr, NOTES_CUT_SHORT.format(path))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, EXPECTED_CUT_SHORT)

        # Missing newline after a failure with no timing output or a missing RSS.
        for tail in ("\t127\t0.1\tFAILED: x", "0.50\t0.48\t0.01\t137\t0.10\tFAILED: Killed",
                     "0.58\t0.56\t0.01\t49152\t"):
            short = FIRST + "antt\tconvn1M\t1\t" + tail
            joined = self.written("short.tsv", short + SECOND)
            result = summarize(joined)
            self.assertEqual(result.returncode, 0)
            self.assertIn("| convn1M | row cut short |", result.stdout)
            self.assertIn("| real-lib |", result.stdout)
            self.assertIn(f"{joined}:3: row cut short", result.stderr)
            separate = summarize(self.written("short.tsv", short), self.written("b.tsv", SECOND))
            self.assertEqual((result.stdout, result.stderr), (separate.stdout, separate.stderr))

    def test_a_header_that_comes_again_is_no_run(self):
        only_headers = summarize(self.written("headers.tsv", HEADER + HEADER))
        self.assertEqual(only_headers.returncode, 0)
        self.assertEqual(only_headers.stderr, "")
        self.assertEqual(only_headers.stdout.count("| case |\n|---|\n"), 2)
        # A real.sh run can have "system" as its label. Only skip the whole header.
        joined = summarize(self.written("joined.tsv", FIRST + SECOND + THIRD))
        self.assertEqual(joined.stderr, "")
        self.assertEqual(joined.returncode, 0)
        self.assertEqual(joined.stdout, EXPECTED_JOINED)
        apart = summarize(self.written("first.tsv", FIRST), self.written("second.tsv", SECOND),
                          self.written("third.tsv", THIRD))
        self.assertEqual((apart.stderr, apart.returncode, apart.stdout), ("", 0, EXPECTED_JOINED))

    def test_a_broken_first_header_stops_the_summary(self):
        for prefix in ("\n", "system", "system\tcase", "system\tcase\trep\twall_",
                       HEADER.split("\tload1")[0] + "\n", HEADER[:-4] + "\n"):
            with self.subTest(prefix=prefix):
                path = self.written("broken-header.tsv", prefix + SECOND)
                result = summarize(self.written("first.tsv", FIRST), path)
                self.assertEqual(result.stderr, f"{path}:1: expected the ten benchmark columns\n")
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")

    def test_a_header_attached_to_the_exit_status_stops_the_summary(self):
        first = HEADER + "antt\tbase\t1\t0.10\t0.08\t0.01\t20480\t0"
        path = self.written("fused.tsv", first + SECOND)
        result = summarize(path)
        self.assertEqual(result.stderr, f"{path}:2: missing newline before header\n")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        apart = summarize(self.written("first.tsv", first), self.written("second.tsv", SECOND))
        self.assertEqual(apart.stderr, "")
        self.assertEqual(apart.returncode, 0)
        self.assertIn("| base | 0.100 [0.10–0.10] n=1 | — |", apart.stdout)


if __name__ == "__main__":
    unittest.main()
