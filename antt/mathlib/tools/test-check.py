# SPDX-License-Identifier: Apache-2.0
"""Check how check.py counts processors when JOBS isn't set. No AnTT build is needed."""

import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

CHECK = Path(__file__).resolve().with_name("check.py")


def jobs(**replaced):
    """JOBS as check.py sets it, with these functions of os replaced, or removed if None."""
    with patch.dict(os.environ), patch.dict(vars(os), replaced):
        os.environ.pop("JOBS", None)
        for name in (name for name, there in replaced.items() if there is None):
            delattr(os, name)
        return runpy.run_path(str(CHECK))["JOBS"]


class Processors(unittest.TestCase):
    def test_only_those_allowed(self):
        self.assertEqual(
            jobs(sched_getaffinity=lambda _: {1, 4, 6}, cpu_count=lambda: 8), 3
        )

    def test_all_where_python_cannot_tell(self):
        self.assertEqual(jobs(sched_getaffinity=None, cpu_count=lambda: 8), 8)


if __name__ == "__main__":
    unittest.main()
