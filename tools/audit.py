"""Known security problems in everything the app is built from.

    .venv/bin/python tools/audit.py         # (run ./tools/setup.sh once first)

  Python libraries   app/requirements.txt, with pip-audit
  Rust crates        kitecore/Cargo.lock, on osv.dev
  chart library      app/static/vendor/lightweight-charts-*.js, on osv.dev

Exit codes: 0 nothing new, 1 something new, 2 the check couldn't run (no
internet, a database down): tools/audit_reminder.sh relies on these.

Only package names and versions are sent (to PyPI's / osv.dev's public
vulnerability databases); nothing about you or the app. Advisories already
looked at and judged harmless for this app are listed in ACCEPTED below,
each with its reason; they're shown but don't fail the run. Anything else
does (exit code 1): read it, then fix it or add it to ACCEPTED with a reason.
Run every month or two: new advisories appear all the time."""

from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL_PY = os.path.join(ROOT, "tools", ".venv", "bin", "python")
OSV = "https://api.osv.dev/v1"

ACCEPTED = {
    # autobahn 19.11.2: kiteconnect requires exactly this version. Both are in
    # autobahn's websocket *server*; the app only uses its client, to Zerodha.
    "PYSEC-2020-25": "autobahn: open redirect in its server (app is a client); pinned by kiteconnect",
    "PYSEC-2026-4027": "autobahn: compressed-message size limit in its server (app is a client); pinned by kiteconnect",
    # chrono: one function (reading Zerodha's candle timestamps). No vulnerability.
    "RUSTSEC-2026-0543": "chrono is unmaintained (a notice, not a vulnerability)",
}


class CheckFailed(Exception):
    """The audit couldn't be done (as opposed to: it found something)."""


def accepted(v: dict) -> str:
    for i in [v["id"], *v.get("aliases", [])]:
        if i in ACCEPTED:
            return ACCEPTED[i]
    return ""


def osv_post(path: str, body: dict) -> dict:
    req = urllib.request.Request(f"{OSV}/{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "dependency-audit"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def osv_get(vid: str) -> dict:
    req = urllib.request.Request(f"{OSV}/vulns/{vid}", headers={"User-Agent": "dependency-audit"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def python_libraries() -> list[tuple[str, str, dict]]:
    if not os.path.exists(TOOL_PY):
        raise CheckFailed("pip-audit isn't installed: run ./tools/setup.sh")
    r = subprocess.run([TOOL_PY, "-m", "pip_audit", "-r", os.path.join(ROOT, "app", "requirements.txt"),
                        "--no-deps", "--disable-pip", "--progress-spinner", "off", "-s", "osv", "--desc",
                        "-f", "json"], capture_output=True, text=True, timeout=600)
    try:
        deps = json.loads(r.stdout)["dependencies"]
    except (ValueError, KeyError):
        raise CheckFailed(f"pip-audit failed: {(r.stderr or r.stdout).strip()[-500:]}")
    print(f"      Python libraries: {len(deps)} checked")
    found, seen = [], set()
    for d in deps:
        for v in d.get("vulns", []):
            if (d["name"], v["id"]) in seen:
                continue
            seen.add((d["name"], v["id"]))
            fix = ", ".join(v.get("fix_versions") or []) or "none yet"
            found.append((f"{d['name']} {d['version']}", (v.get("description") or "").strip().split("\n")[0][:110],
                          {**v, "fixed": fix}))
    return found


def osv_packages(label: str, packages: list[tuple[str, str, str]]) -> list[tuple[str, str, dict]]:
    if not packages:
        return []
    res = osv_post("querybatch", {"queries": [{"package": {"name": n, "ecosystem": eco}, "version": ver}
                                              for eco, n, ver in packages]})["results"]
    print(f"      {label}: {len(packages)} checked")
    found = []
    for (eco, n, ver), r in zip(packages, res):
        for v in r.get("vulns", []):
            full = osv_get(v["id"])
            fixed = sorted({e["fixed"] for a in full.get("affected", []) for rg in a.get("ranges", [])
                            for e in rg.get("events", []) if "fixed" in e})
            found.append((f"{n} {ver}", full.get("summary") or (full.get("details") or "")[:110],
                          {"id": full["id"], "aliases": full.get("aliases", []), "fixed": ", ".join(fixed) or "none yet"}))
    return found


def rust_crates() -> list[tuple[str, str, str]]:
    with open(os.path.join(ROOT, "kitecore", "Cargo.lock"), encoding="utf-8") as f:
        lock = f.read()
    return [("crates.io", n, v) for n, v in
            re.findall(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"\nsource = "registry', lock)]


def chart_library() -> list[tuple[str, str, str]]:
    out = []
    for f in glob.glob(os.path.join(ROOT, "app", "static", "vendor", "lightweight-charts-*.js")):
        m = re.search(r"lightweight-charts-(\d+\.\d+\.\d+)", os.path.basename(f))
        if m:
            out.append(("npm", "lightweight-charts", m.group(1)))
    return out


def main() -> int:
    print("Checking (only package names + versions are sent)...")
    found = python_libraries()
    found += osv_packages("Rust crates", rust_crates())
    found += osv_packages("chart library", chart_library())
    new = [(p, s, v) for p, s, v in found if not accepted(v)]
    known = [(p, s, v) for p, s, v in found if accepted(v)]
    print()
    for p, s, v in new:
        ids = ", ".join([v["id"], *[a for a in v.get("aliases", []) if a.startswith(("CVE", "GHSA"))][:2]])
        print(f"NEW   {p}: {ids}\n        {s}\n        fixed in: {v['fixed']}")
    for p, _s, v in known:
        print(f"known {p}: {v['id']} ({accepted(v)})")
    print(f"\n{len(new)} new, {len(known)} already looked at and accepted.")
    if new:
        print("Read each new one: does the app use the affected part? Fix it (upgrade), "
              "or add it to ACCEPTED in tools/audit.py with the reason.")
    return 1 if new else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CheckFailed, OSError, ValueError, subprocess.TimeoutExpired) as e:   # OSError: network
        print(f"\nCOULDN'T CHECK: {e}")
        sys.exit(2)
