"""Every code check that isn't a test, in one go.

    .venv/bin/python tools/lint.py          # (run ./tools/setup.sh once first)

  pyflakes   Python: unused imports and names, undefined names
  vulture    Python: functions, classes and variables nothing uses
  mypy       Python types: a wrong argument, a None not handled, a missing
             attribute... (reads the app's own libraries, and
             kitecore/kitecore.pyi for the Rust core)
  stubtest   kitecore.pyi still matches the compiled Rust module: every
             function and class, with the same arguments and defaults
  node       every page script parses
  ESLint     JavaScript: unused variables, empty catches, dead code...
  unused     names in the page's scripts, CSS rules, element IDs and saved
             settings that nothing uses

A line marked "# noqa" is left alone by pyflakes (e.g. an import made for
its side effect). Exit code 1 if anything is reported; a check whose tool
isn't installed is skipped (and says so)."""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
APP = os.path.join(ROOT, "app")
TOOL_PY = os.path.join(TOOLS, ".venv", "bin", "python")
APP_PY = os.path.join(ROOT, ".venv", "bin", "python")
KITECORE = os.path.join(ROOT, "kitecore")
ESLINT = os.path.join(TOOLS, "node_modules", ".bin", "eslint")
# Parameters kept only because kiteconnect calls the method with them.
VULTURE_KEEP = ["disable_ssl_verification"]

problems = 0


def report(name: str, findings: list[str], skipped: str = ""):
    global problems
    if skipped:
        print(f"SKIP  {name}: {skipped}")
        return
    problems += len(findings)
    print(f"{'OK  ' if not findings else 'FAIL'}  {name}: {len(findings) or 'nothing'} reported")
    for f in findings[:40]:
        print("        " + f)


def rel(path: str) -> str:
    return os.path.relpath(path, ROOT)


def python_files() -> list[str]:
    return sorted([os.path.join(APP, "kitedesktop.py"), *glob.glob(os.path.join(APP, "kitechart", "*.py")),
                   *glob.glob(os.path.join(APP, "tests", "*.py")), *glob.glob(os.path.join(TOOLS, "*.py"))])


def check_pyflakes():
    if not os.path.exists(TOOL_PY):
        return report("pyflakes", [], "run ./tools/setup.sh")
    r = subprocess.run([TOOL_PY, "-m", "pyflakes", *python_files()], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r"(.+?):(\d+):", line)
        if m:
            with open(m.group(1), encoding="utf-8") as f:
                src = f.read().splitlines()[int(m.group(2)) - 1]
            if "noqa" in src:
                continue
        out.append(line.replace(ROOT + os.sep, ""))
    report("pyflakes", out)


def check_vulture():
    if not os.path.exists(TOOL_PY):
        return report("vulture", [], "run ./tools/setup.sh")
    # Confidence 61+: leaves out Flask routes and callbacks (used by name at run time).
    r = subprocess.run([TOOL_PY, "-m", "vulture", os.path.join(APP, "kitedesktop.py"), os.path.join(APP, "kitechart"),
                        "--min-confidence", "61", "--ignore-names", ",".join(VULTURE_KEEP)],
                       capture_output=True, text=True)
    report("vulture", [x.replace(ROOT + os.sep, "") for x in r.stdout.splitlines()])


def check_mypy():
    if not os.path.exists(TOOL_PY):
        return report("mypy", [], "run ./tools/setup.sh")
    if not os.path.exists(APP_PY):
        return report("mypy", [], "the app's .venv is missing (start the app once)")
    with tempfile.TemporaryDirectory() as cache:
        # --check-untyped-defs: also check inside functions without type hints.
        r = subprocess.run([TOOL_PY, "-m", "mypy", "--python-executable", APP_PY, "--ignore-missing-imports",
                            "--check-untyped-defs", "--no-error-summary", "--cache-dir", cache,
                            os.path.join(APP, "kitechart"), os.path.join(APP, "kitedesktop.py")],
                           capture_output=True, text=True, cwd=ROOT, env={**os.environ, "MYPYPATH": KITECORE})
    lines = [x.replace(ROOT + os.sep, "") for x in r.stdout.splitlines() if ": error:" in x]
    if r.returncode not in (0, 1) or (r.returncode and not lines):   # mypy itself failed
        lines = [(r.stderr or r.stdout).strip().splitlines()[-1:] or ["mypy failed"]][0]
    report("mypy", lines)


def check_stubtest():
    if not os.path.exists(TOOL_PY):
        return report("stubtest", [], "run ./tools/setup.sh")
    site = glob.glob(os.path.join(ROOT, ".venv", "lib", "python3*", "site-packages"))
    if not site:
        return report("stubtest", [], "the app's .venv is missing (start the app once)")
    with tempfile.TemporaryDirectory() as tmp:
        allow = os.path.join(tmp, "allow.txt")
        with open(allow, "w") as f:
            f.write("kitecore.kitecore\n")          # the .so inside the package: kitecore.pyi covers it
        # Imports the real compiled module (from the app's .venv) and compares.
        r = subprocess.run([TOOL_PY, "-m", "mypy.stubtest", "kitecore", "--allowlist", allow],
                           capture_output=True, text=True, cwd=tmp,
                           env={**os.environ, "MYPYPATH": KITECORE, "PYTHONPATH": site[0]})
    lines = [x for x in r.stdout.splitlines() if x.startswith("error:")]
    if r.returncode and not lines:
        lines = [(r.stderr or r.stdout).strip().splitlines()[-1:] or ["stubtest failed"]][0]
    report("stubtest", lines)


def page_scripts() -> list[str]:
    return sorted(glob.glob(os.path.join(APP, "static", "js", "*.js")))


def extension_scripts() -> list[str]:
    return sorted(glob.glob(os.path.join(ROOT, "browser-extension", "*.js")))


def check_node():
    if not shutil.which("node"):
        return report("node --check", [], "node not installed")
    out = []
    for f in page_scripts() + extension_scripts() + sorted(glob.glob(os.path.join(APP, "tests", "js", "*.js"))):
        r = subprocess.run(["node", "--check", f], capture_output=True, text=True)
        if r.returncode:
            out.append(f"{rel(f)}: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'error'}")
    report("node --check", out)


def check_eslint():
    if not os.path.exists(ESLINT):
        return report("ESLint", [], "run ./tools/setup.sh (needs npm)")
    r = subprocess.run([ESLINT, "-c", os.path.join(TOOLS, "eslint.config.mjs"), "--no-config-lookup",
                        "-f", "json", "app/static/js", "app/tests/js"], cwd=ROOT, capture_output=True, text=True)
    try:
        files = json.loads(r.stdout)
    except ValueError:
        return report("ESLint", [f"ESLint didn't run: {(r.stderr or r.stdout).strip()[:300]}"])
    report("ESLint", [f"{rel(f['filePath'])}:{m.get('line')}: {m['message']} ({m.get('ruleId')})"
                      for f in files for m in f["messages"]])


def _strip_js(s: str) -> str:
    return re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", "", s)            # comments don't count as use


def check_unused():
    js = {f: _strip_js(open(f, encoding="utf-8").read()) for f in page_scripts()}
    html = "".join(open(f, encoding="utf-8").read() for f in glob.glob(os.path.join(APP, "templates", "*.html")))
    inline = "\n".join(_strip_js(s) for s in re.findall(r"<script>([\s\S]*?)</script>", html))   # brokerage.html etc.
    css_path = os.path.join(APP, "static", "style.css")
    css = re.sub(r"/\*[\s\S]*?\*/", "", open(css_path, encoding="utf-8").read())
    code = "\n".join(js.values()) + "\n" + html
    word = lambda n, text: len(re.findall(r"(?<![\w$-])" + re.escape(n) + r"(?![\w$-])", text))
    out = []

    # 1. top-level functions / variables / classes and ChartPanel methods
    decl = []
    for f, s in js.items():
        for m in re.finditer(r"^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|^(?:const|let|var)\s+([A-Za-z_$][\w$]*)"
                             r"|^class\s+([A-Za-z_$][\w$]*)", s, re.M):
            decl.append((f, m.group(1) or m.group(2) or m.group(3), "name"))
        for m in re.finditer(r"^  (?:static\s+|async\s+)?([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{", s, re.M):
            if m.group(1) not in ("constructor", "if", "for", "while", "switch", "catch"):
                decl.append((f, m.group(1), "method"))
    for f, n, kind in decl:
        if word(n, code) <= 1:
            out.append(f"script {kind} {n} ({rel(f)}): never used")

    # 2. CSS classes and IDs (a class built in code, like "lev-" + x, counts if its prefix is there)
    sels = set(re.findall(r"[.#](-?[A-Za-z_][\w-]*)(?![^{]*})", css))
    for n in sorted(sels):
        if re.fullmatch(r"[0-9a-fA-F]{3,8}", n) and f"#{n}" in css and not word(n, code):
            continue                                          # a colour like #fff, not an ID
        prefix = re.match(r"([A-Za-z_][\w]*-)", n)
        if not word(n, code) and not (prefix and re.search(r"[\"'`]" + re.escape(prefix.group(1)) + r"[\"'`$]", code)):
            out.append(f"CSS .{n} / #{n}: no element uses it")

    # 3. element IDs in the HTML that no script or rule mentions (tab${n}-style IDs count)
    scripts = "\n".join([*js.values(), inline, *(open(f, encoding="utf-8").read() for f in extension_scripts())])
    for i in re.findall(r'id="([^"]+)"', html):
        stem = re.sub(r"\d+$", "", i)                       # "grid" + n, `tab${n}`
        built = stem != i and re.search(r"[\"'`]" + re.escape(stem) + r"(?:[\"']\s*\+|\$\{)", scripts)
        if not word(i, scripts + css) and not built:
            out.append(f'HTML id="{i}": nothing refers to it')

    # 4. saved settings (store.DEFAULTS) that no code reads
    sys.modules.setdefault("keyring", None)
    sys.path.insert(0, APP)
    from kitechart import store
    readers = "\n".join(js.values()) + "".join(
        open(f, encoding="utf-8").read() for f in glob.glob(os.path.join(APP, "kitechart", "*.py"))
        if not f.endswith("store.py")) + "".join(
        open(f, encoding="utf-8").read() for f in glob.glob(os.path.join(ROOT, "kitecore", "src", "*.rs")))
    seen = 0

    def walk(d, path=""):
        nonlocal seen
        for k, v in d.items():
            seen += 1
            if not re.search(r"(?<![\w])" + re.escape(k) + r"(?![\w])", readers):
                out.append(f"setting {path}{k}: saved but never read")
            if isinstance(v, dict):
                walk(v, f"{path}{k}.")
            elif isinstance(v, list) and v and isinstance(v[0], dict):
                walk(v[0], f"{path}{k}[].")
    walk(store.DEFAULTS)
    report(f"unused ({len(decl)} script names, {len(sels)} CSS selectors, {seen} settings)", out)


if __name__ == "__main__":
    for check in (check_pyflakes, check_vulture, check_mypy, check_stubtest, check_node, check_eslint, check_unused):
        check()
    sys.exit(1 if problems else 0)
