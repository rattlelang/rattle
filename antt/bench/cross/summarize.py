#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Summarize run.sh's TSV into the tables the note quotes (bench/cross/README.md).

Usage: summarize.py OUT.tsv [OUT2.tsv …]   (several files are concatenated; same columns)

Per (system, case): the median, min and max of wall time over the repetitions that succeeded,
the median peak RSS, and how many runs failed or timed out. The per-definition cost is reported
as median(case) − median(base) for the same system — base is the prelude alone, so process
start-up, library loading and prelude checking cancel. run.sh names that case "base";
run_negpath.sh names it "<system>_base" and its cases "<system>_<form>_<n>", and each case is
matched to the base of its own kind, so the two runners' files may be summarized together. A row
where every repetition failed says why instead of giving a number; a row where some failed gives
the median of the rest and counts the failures. A case whose base never succeeded (it failed in
every repetition, or has no rows) says "n/a" in place of the difference and keeps its own range
and counts; real.sh's cases ("real-…") are run without a base, and under a label that has no
base rows (real.sh's default) they give their whole wall time.
Missing exit status or unusable time or RSS figures count as a failed run ("row cut short").
The script names the file and line on stderr. It leaves out a short row that lacks either
name or the tab after the case. Missing load or detail is fine. Repeated headers are skipped.
Output: a markdown table per quantity on stdout.
"""

import csv
import math
import re
import statistics
import sys
from collections import defaultdict

ORDER = ["antt", "smalltt", "agda", "lean", "cctt"]
COLUMNS = "system case rep wall_s user_s sys_s maxrss_kb exit load1 detail".split()
EXIT_CODES = {str(i) for i in range(256)}


def has_figures(r):
    # Missing output from /usr/bin/time shifts the remaining fields to the left.
    # Tabs in real.sh's detail can even put a zero in the exit column.
    try:
        return 0 <= float(r["wall_s"]) < math.inf and 0 <= int(r["maxrss_kb"]) <= sys.maxsize
    except (KeyError, ValueError):
        return False


def load(paths):
    rows = []
    for p in paths:
        # detail fields are free text cut at a byte count: tolerate a split multibyte character,
        # and never let a quote character in them start a quoted field
        with open(p, encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            names = next(reader, None)
            if names is None:
                continue
            if names != COLUMNS:
                raise SystemExit(f"{p}:1: expected the ten benchmark columns")
            header = "\t".join(names)
            for fields in reader:
                if not fields or fields == names:
                    continue
                where = f"{p}:{reader.line_num}"
                line = "\t".join(fields)
                r = dict(zip(names, fields))
                has_exit = r.get("exit") in EXIT_CODES
                if not has_exit and line.endswith(header):
                    # cat after a partial write. A row cut before the exit
                    # column is already a failure. Never guess a partial status.
                    fields = line[:-len(header)].split("\t")
                    if (len(fields) == names.index("exit") + 1
                            and fields[-1] in EXIT_CODES and has_figures(r)):
                        raise SystemExit(f"{where}: missing newline before header")
                    r = dict(zip(names, fields))
                if len(fields) >= 3 and header.startswith("\t".join(fields)):
                    print(f"{where}: incomplete header, left out", file=sys.stderr)
                    continue
                if len(fields) < len(names):
                    where += f": row cut short ({len(fields)} of {len(names)} fields)"
                else:
                    where += ": incomplete benchmark row"
                # Until the tab before rep, antt_nf_1000 could still be antt_nf_100000.
                if not r.get("system") or not r.get("case") or "rep" not in r:
                    print(f"{where}: left out, incomplete system or case", file=sys.stderr)
                    continue
                if not has_exit or not has_figures(r):
                    print(f"{where}: counted as a failed run", file=sys.stderr)
                    r["exit"] = None
                rows.append(r)
    return rows


def main():
    rows = load(sys.argv[1:])
    by = defaultdict(list)
    for r in rows:
        by[(r["system"], r["case"])].append(r)
    systems = [s for s in ORDER if any(k[0] == s for k in by)] + sorted(
        {k[0] for k in by} - set(ORDER)
    )
    cases = []
    for r in rows:
        if r["case"] not in cases:
            cases.append(r["case"])

    def stats(sysname, case):
        rs = by.get((sysname, case), [])
        ok = [r for r in rs if r["exit"] == "0"]
        bad = [r for r in rs if r["exit"] != "0"]
        if not rs:
            return None
        walls = [float(r["wall_s"]) for r in ok]
        rss = [int(r["maxrss_kb"]) for r in ok]
        return {
            "n": len(ok),
            "bad": bad,
            "med": statistics.median(walls) if walls else None,
            "lo": min(walls) if walls else None,
            "hi": max(walls) if walls else None,
            "rss": statistics.median(rss) if rss else None,
        }

    def fail_text(st):
        kinds = set()
        for r in st["bad"]:
            if r["exit"] is None:
                kinds.add("row cut short")
                continue
            d = r.get("detail", "")
            if r["exit"] == "124":
                kinds.add("timeout")
            elif re.search(
                r"overflowed its stack|[Ss]tack overflow|Stack space overflow", d
            ):
                kinds.add("stack overflow")  # Rust's, Lean's and GHC's spellings
            elif "ResourceLimit" in d:
                kinds.add(
                    "refused (ResourceLimit)"
                )  # antt's per-definition value budget
            elif "rsscap: killed" in d or r["exit"] == "137":
                kinds.add(
                    "out of memory"
                )  # the memory cap, or the machine's OOM killer (SIGKILL)
            else:
                kinds.add("failed (exit %s)" % r["exit"])
        return "/".join(sorted(kinds))

    print(
        "### Wall time per test definition, seconds: median(case) − median(base); [min–max of case] over n runs\n"
    )
    print("| " + " | ".join(["case", *systems]) + " |")
    print("|---|" + "---|" * len(systems))

    # run.sh's cases subtract the case "base"; run_negpath.sh's ("<family>_<form>_<n>") subtract
    # "<family>_base", family being the case's own prefix (antt_nf_1000 → antt_base); real.sh's
    # ("real-…") are run without a base, under a label that normally has no base rows
    negpath_case = re.compile(r"^([a-z]+)_(base|nf|conv|elab)(_|$)")

    def base_of(s, c):
        m = negpath_case.match(c)
        return stats(s, m.group(1) + "_base") if m else stats(s, "base")

    for c in cases:
        cells = []
        for s in systems:
            st = stats(s, c)
            if st is None:
                cells.append("—")
            elif st["bad"] and not st["n"]:
                cells.append(fail_text(st))
            else:
                bs = base_of(s, c)
                is_base = c == "base" or c.endswith("_base")
                if is_base or (bs is None and c.startswith("real-")):
                    cost = f"{st['med']:.3f}"  # its own wall time: nothing to subtract
                elif bs and bs["med"] is not None:
                    cost = f"{st['med'] - bs['med']:.3f}"
                else:
                    cost = "n/a"  # no run of its base succeeded
                cell = f"{cost} [{st['lo']:.2f}–{st['hi']:.2f}] n={st['n']}"
                if st["bad"]:
                    cell += f" ({len(st['bad'])}× {fail_text(st)})"
                cells.append(cell)
        print(f"| {c} | " + " | ".join(cells) + " |")
    print(
        "\n### Peak resident memory of the whole process, MB (median over successful runs)\n"
    )
    print("| " + " | ".join(["case", *systems]) + " |")
    print("|---|" + "---|" * len(systems))
    for c in cases:
        cells = []
        for s in systems:
            st = stats(s, c)
            cells.append(
                "—" if st is None or st["rss"] is None else f"{st['rss'] / 1024:.0f}"
            )
        print(f"| {c} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
