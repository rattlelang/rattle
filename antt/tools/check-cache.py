# SPDX-License-Identifier: Apache-2.0

"""Compare cache behavior for trusted AnTT binaries built from the same sources."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/surface/libraries/incr"
IMPORTS = ["incr.Base", "incr.Defs", "incr.Mid"]
FRESH = "elaborated this run"
INSTALLED = "every declaration installed from the cache, not re-elaborated"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fields(record, **expected):
    # JSON booleans and integers compare equal in Python. Require the right types too.
    for key, want in expected.items():
        value = record[key]
        require(type(value) is type(want) and value == want, f"expected {key}={want!r}, got {value!r}")


def provenance(report, warm):
    fields(report, file="src/Top.antt", module="incr.Top", caught=[],
           origin=INSTALLED if warm else FRESH, reused_declarations=int(warm))
    imports = report["modules"]
    require([m["name"] for m in imports] == IMPORTS, "unexpected import list")
    for item in [report, *imports]:
        fields(item, verdict="accepted", stopped=None, elaborated_this_run=not warm)
        fields(item["holes"], declarations=0, goals=0)
    for module in imports:
        # A whole imported artifact does not count as individual reused declarations.
        fields(module, origin="loaded from the cache" if warm else FRESH,
               kernel_checked=not warm, reused_declarations=0)
    p, = report["declarations"]
    fields(p, name="p", status="admitted", errors=[], goals=[], assumed=False,
           depends_on_holes=[], depends_on_unadmitted=[], clauses_unconfirmed=False,
           reused=warm, kernel_checked=not warm)

    trust = report["trust"]
    fields(trust, clean=not warm, assumed=[], native_extensions=[])
    if warm:
        fields(trust, elaboration_from_cache=["Prim.Derive", *IMPORTS, "incr.Top"])
        names = trust["on_trust"]
        require(isinstance(names, list) and all(isinstance(n, str) for n in names)
                and "incr.Top.p" in names, "missing trust disclosure for incr.Top.p")
        count = trust["on_trust_elsewhere"]
        require(type(count) is int and count > 0, "missing trust disclosure for imports")
    else:
        fields(trust, on_trust=[], on_trust_elsewhere=0)
        require("elaboration_from_cache" not in trust, "unexpected cached elaboration")


def compare(root, a, b):
    project = shutil.copytree(FIXTURE, root / "incr")
    cache = root / "cache"
    cache.mkdir()
    env = {"HOME": str(root), "TMPDIR": str(root), "ANTT_CACHE_DIR": str(cache),
           "PATH": os.environ.get("PATH", os.defpath)}
    if b is None:
        runs = [("A", a, "first"), ("A", a, "repeat"), ("A", a, "--no-cache")]
    else:
        copy = shutil.copy2(a, root / "copy-of-A")
        runs = [("A", a, "cold"), ("A", copy, "warm"), ("B", b, "cold"),
                ("B", b, "warm"), ("B", b, "--no-cache")]

    source = None
    builds = {}
    unidentified = set()
    for slot, binary, mode in runs:
        print(f"{slot} {mode}", flush=True)
        flags = ["--no-cache"] if mode == "--no-cache" else []
        result = subprocess.run([binary, "report", *flags, "src/Top.antt"],
                                cwd=project, env=env, capture_output=True, text=True)
        require(result.returncode == 0, f"report exited {result.returncode}: {result.stderr.strip()}")
        report = json.loads(result.stdout)
        stamp = report["antt"]["kernel_build"]
        match = re.fullmatch(r"src-([0-9a-f]{64})\.(.+)", stamp)
        require(match, "malformed kernel_build")
        src, build = match.groups()
        source = source or src
        require(src == source, "source stamp changed")
        if b is None:
            require(re.fullmatch(r"unidentified-[0-9]+-[0-9]+", build), "expected an unidentified build")
            require(build not in unidentified, "repeated process stamp")
            unidentified.add(build)
            require(not any(p.is_file() for p in cache.rglob("*")), "unexpected cache files")
        else:
            require(re.fullmatch(r"bid-(?:[0-9a-f]{2}){8,}", build), "expected a linker build ID")
            require(builds.setdefault(slot, build) == build, f"unstable build ID for {slot}")
            require(slot == "A" or build != builds["A"], "A and B have the same build ID")
            require(any(p.is_file() and p.stat().st_size for p in cache.rglob("*.oantt")),
                    "no cache artifacts")
        provenance(report, mode == "warm")
        print(f"  {stamp}  {report['origin']}")
    if b is None:
        print("Fresh checks passed. Cache reuse and invalidation unavailable and untested.")
    else:
        print("AnTT cache comparison passed for incr.Top.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-unavailable", action="store_true")
    parser.add_argument("A", type=Path)
    parser.add_argument("B", type=Path, nargs="?")
    args = parser.parse_args()
    if args.expect_unavailable != (args.B is None):
        parser.error("provide A B or --expect-unavailable A")
    with tempfile.TemporaryDirectory(prefix="antt-cache-") as directory:
        compare(Path(directory).resolve(), args.A.resolve(), args.B.resolve() if args.B else None)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit(f"cache comparison failed: {error}") from None
