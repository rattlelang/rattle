# SPDX-License-Identifier: Apache-2.0
"""Check how check.py counts processors, and what its workers know. No AnTT build is needed."""

import json
import os
import runpy
import unittest
from functools import partial
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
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


class Workers(unittest.TestCase):
    @patch.dict(os.environ, JOBS="1")
    def test_over_with_fresh_workers(self):
        import check

        # A fresh interpreter imports check without the parent's --over flag.
        pool = partial(check.ProcessPoolExecutor, mp_context=get_context("spawn"))
        with TemporaryDirectory() as folder:
            top = Path(folder)
            (top / "src/Base").mkdir(parents=True)
            (top / "coded/src").mkdir(parents=True)
            for name in ("Lib", "Base/Choice", "Support"):
                (top / f"src/{name}.antt").touch()
            work = top / "work"
            drafts = work / "out/draft"
            drafts.mkdir(parents=True)

            def draft(module, name, uses):
                item = dict(
                    kind="text", name=name, sig=name, lean=name, uses=uses, term_uses=[]
                )
                (drafts / f"{module}.jsonl").write_text(
                    json.dumps({"module": module}) + "\n" + json.dumps(item) + "\n",
                    encoding="utf-8",
                )

            draft("A", "x", [])
            draft("B", "y", [["y", "proof.B"], ["x", "proof.A"]])
            draft("C", "held-type-z", [["z", "mathlib.Support"]])

            class ReachedAntt(Exception):
                pass

            # Stop at the first call to antt and inspect its inputs.
            with (
                patch.multiple(
                    check,
                    TOP=top,
                    OVER=True,
                    LIB="proof",
                    BASE="mathlib",
                    ProcessPoolExecutor=pool,
                ),
                patch.object(check.Run, "antt", side_effect=ReachedAntt),
                self.assertRaises(ReachedAntt),
            ):
                check.main(["--over", str(work), str(top), "y", "held-type-z"])

            src = work / "tree/src"
            self.assertEqual((src / "A.antt").read_text("utf-8").strip(), "x")
            self.assertEqual(
                (src / "B.antt").read_text("utf-8").strip(), "from proof.A use x\n\ny"
            )
            self.assertIn("held-type-z", (src / "C.antt").read_text("utf-8"))
            imports = (work / "top/src/All.antt").read_text("utf-8")
            self.assertIn("from mathlib.Support use", imports)


if __name__ == "__main__":
    unittest.main()
