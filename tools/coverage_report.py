"""Which lines of the Python side the tests never run.

    .venv/bin/python tools/coverage_report.py            # per-file summary
    .venv/bin/python tools/coverage_report.py --lines    # + the missed line numbers
    .venv/bin/python tools/coverage_report.py --html     # + data/tools/coverage/index.html

Runs the Python tests (app/tests) under coverage.py, with the app's own
Python, borrowing coverage from tools/.venv (./tools/setup.sh) so the
app's .venv stays as it is. Counts app/kitechart/.
Code run only in a separate process (the TLS and server probes) or by the
JavaScript tests isn't counted. A missed line isn't necessarily a gap: it
can be a fallback for a failure that's hard to stage. Read the list."""

from __future__ import annotations

import argparse
import glob
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
site = glob.glob(os.path.join(ROOT, "tools", ".venv", "lib", "python3*", "site-packages"))
if not site:
    raise SystemExit("coverage isn't installed: run ./tools/setup.sh")
sys.path.append(site[0])                     # after the app's own libraries
import coverage  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lines", action="store_true", help="list the missed line numbers")
    ap.add_argument("--html", action="store_true", help="also write data/tools/coverage/index.html")
    args = ap.parse_args()

    cov = coverage.Coverage(source=[os.path.join(APP, "kitechart")], branch=True, data_file=None)
    cov.start()
    sys.path.insert(0, os.path.join(APP, "tests"))
    suite = unittest.defaultTestLoader.discover(os.path.join(APP, "tests"), top_level_dir=os.path.join(APP, "tests"))
    result = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, "w")).run(suite)
    cov.stop()
    print(f"tests: {result.testsRun} run, {len(result.failures) + len(result.errors)} failed\n")
    total = cov.report(show_missing=args.lines, skip_empty=True, sort="cover",
                       omit=[os.path.join(APP, "tests", "*")])
    if args.html:
        out = os.path.join(ROOT, "data", "tools", "coverage")
        cov.html_report(directory=out)
        print(f"\nhtml: {out}/index.html")
    print(f"\ntotal: {total:.0f}% of lines and branches run by the tests")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
