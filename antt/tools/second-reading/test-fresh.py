# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0

"""Runs fresh.sh with a stand-in for antt. Run with python3 -B antt/tools/second-reading/test-fresh.py"""

import subprocess
import tempfile
import unittest
from pathlib import Path

FRESH = Path(__file__).resolve().with_name("fresh.sh")
# It knows flips, leaves two files in the cache, and ends with the status in the file `status` of the folder it checks.
# Under the flip `fresh` it takes the status, and the text of its files, from `fresh-status` and `fresh-text` if they are there.
STAND_IN = """#!/bin/bash
if [ "$ANTT_FLIP" = none-such ]; then echo "no flip is called none-such"; exit 2; fi
status=$(cat status) text=same
if [ "$ANTT_FLIP" = fresh ]; then
  if [ -f fresh-status ]; then status=$(cat fresh-status); fi
  if [ -f fresh-text ]; then text=$(cat fresh-text); fi
fi
mkdir -p "$ANTT_CACHE_DIR"
echo "$text" > "$ANTT_CACHE_DIR/a.oantt"
echo "$text" > "$ANTT_CACHE_DIR/b.oantt"
echo "the stand-in ends with $status"
exit "$status"
"""


class FreshTests(unittest.TestCase):
    def run_it(self, **files):
        with tempfile.TemporaryDirectory() as folder:
            top = Path(folder)
            (top / "antt").write_text(STAND_IN)
            (top / "antt").chmod(0o755)
            (top / "lib").mkdir()
            for name, text in files.items():
                (top / "lib" / name.replace("_", "-")).write_text(text)
            done = subprocess.run(
                ["bash", FRESH, top / "antt", top / "work", top / "lib"],
                capture_output=True,
                text=True,
            )
            return done.returncode, done.stdout + done.stderr

    def test_two_checks_that_pass_and_agree(self):
        status, said = self.run_it(status="0")
        self.assertEqual(status, 0, said)
        self.assertIn("2 files, 0 differ", said)

    def test_two_checks_that_fail_alike_are_no_pass(self):
        status, said = self.run_it(status="1")
        self.assertEqual(status, 1, said)
        self.assertIn("the stand-in ends with 1", said)

    def test_one_check_that_fails_is_no_pass(self):
        status, said = self.run_it(status="0", fresh_status="3")
        self.assertEqual(status, 1, said)

    def test_files_that_differ_are_no_pass(self):
        status, said = self.run_it(status="0", fresh_text="other")
        self.assertEqual(status, 1, said)


if __name__ == "__main__":
    unittest.main()
