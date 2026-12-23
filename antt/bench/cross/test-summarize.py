# SPDX-License-Identifier: Apache-2.0
"""Check the tables summarize.py prints for test-summarize.tsv, a made-up run. Nothing is measured.

What that file's rows are there to show, by system:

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


class Summary(unittest.TestCase):
    maxDiff = None

    def test_no_difference_from_a_base_that_never_succeeded(self):
        # the tables hold characters outside ASCII, whatever this machine's locale is
        result = subprocess.run(
            [sys.executable, HERE / "summarize.py", HERE / "test-summarize.tsv"],
            capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, EXPECTED)


if __name__ == "__main__":
    unittest.main()
