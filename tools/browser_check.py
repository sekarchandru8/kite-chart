"""Open the app's pages in a real browser and report what broke.

    .venv/bin/python tools/browser_check.py            # main window + popout of tab 2
    .venv/bin/python tools/browser_check.py --webkit   # in WebKitGTK, like the app window

Logged out, on a throw-away config (see _sandbox.py). For each page: the
JavaScript errors, the number of charts drawn (canvases), and whether the
page's main functions exist. The result is compared with the previous run
(kept in data/tools/), so a change that quietly drops a chart shows up.
Exit code 1 if anything failed."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading

import _sandbox as sb
from flask import jsonify, request

GLOBALS = ["boot", "ChartPanel", "persist", "api", "postJson", "debounce", "CONFIG"]
REPORT = ("""<script>
setTimeout(() => {
  const s = {
    errs: __errs, title: document.title,
    canvases: document.querySelectorAll('canvas').length,
    dom_elements: document.querySelectorAll('*').length,
    globals: %s.map(n => n + ':' + (() => { try { return typeof eval(n); } catch (e) { return 'MISSING'; } })()),
  };
  fetch('/__report' + location.search, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(s)});
}, 7000);
</script>""" % json.dumps(GLOBALS)).encode()

LAST = os.path.join(sb.ROOT, "data", "tools", "browser_last.json")


def _key(page: str) -> str:
    """A page's query string ("popout=2"), which is how its report comes back."""
    return page.split("?", 1)[1] if "?" in page else ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--webkit", action="store_true", help="use WebKitGTK instead of headless Firefox")
    ap.add_argument("--pages", nargs="*", default=["/", "/?popout=2"], help="paths to open (default: / and /?popout=2)")
    args = ap.parse_args()

    sb.inject(head=sb.ERROR_CATCHER + REPORT)
    results: dict[str, dict] = {}
    arrived = threading.Event()

    @sb.web.app.post("/__report")
    def _report():
        results[request.query_string.decode()] = request.get_json()
        arrived.set()
        return jsonify(ok=True)

    port = sb.serve()
    failed = False
    try:
        for page in args.pages:
            arrived.clear()
            br = sb.Browser(f"http://127.0.0.1:{port}{page}", webkit=args.webkit)
            ok = arrived.wait(60)
            br.close()
            if not ok:
                results[_key(page)] = {"errs": ["no report from the page within 60 s"], "canvases": 0, "globals": []}
    finally:
        sb.cleanup()

    prev = {}
    if os.path.exists(LAST):
        with open(LAST) as f:
            prev = json.load(f)
    for page in args.pages:
        key = _key(page)
        r = results[key]
        missing = [g for g in r["globals"] if g.endswith(":undefined") or g.endswith(":MISSING")]
        p = prev.get(key)
        change = ""
        if p:
            if p["canvases"] != r["canvases"]:
                change = f"  (was {p['canvases']} canvases last run)"
            if p["globals"] != r["globals"]:
                change += f"  (globals changed: was {p['globals']})"
        bad = bool(r["errs"] or missing or not r["canvases"])
        failed |= bad
        print(f"{'FAIL' if bad else 'OK  '}  {page:14s} {r['canvases']:4d} canvases, {r.get('dom_elements', 0)} elements, "
              f"{len(r['errs'])} JS errors{change}")
        for e in r["errs"][:10]:
            print("        ", e)
        if missing:
            print("         missing:", missing)
    os.makedirs(os.path.dirname(LAST), exist_ok=True)
    with open(LAST, "w") as f:
        json.dump({**prev, **results}, f, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
