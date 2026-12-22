"""Shared by browser_check.py and profile.py: the app's own Flask server,
started inside this process on a spare port, with a throw-away config in a
temp folder, an in-memory keyring and the network blocked, so a run never
touches data/config.json, the real keyring or Zerodha. Also opens the page
in a headless browser (Firefox, or WebKitGTK like the real app window)."""

from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
HERE = os.path.dirname(os.path.abspath(__file__))

sys.modules["keyring"] = None                     # never the real keyring
sys.path.insert(0, APP)


def _blocked(*_a, **_k):
    raise OSError("network blocked in the tools sandbox")


socket.create_connection = _blocked               # no Zerodha, no Floorplan probes

TMP = tempfile.mkdtemp(prefix="kc-tools-")

from kitechart import store                       # noqa: E402

store.CONFIG_PATH = os.path.join(TMP, "config.json")
store.DATA_DIR = TMP


class MemVault:
    """Stand-in keyring: secrets live in this dict for the run only."""

    def __init__(self):
        self.d = {}

    def get(self, field):
        return self.d.get(field, "")

    def set(self, field, value):
        self.d[field] = value


VAULT = MemVault()
store._VAULT_FACTORY = lambda: VAULT

import kitedesktop  # noqa: E402,F401  (registers every route, as the real app does)
from kitechart import web  # noqa: E402

logging.getLogger("werkzeug").setLevel(logging.ERROR)
import flask.cli  # noqa: E402

flask.cli.show_server_banner = lambda *a, **k: None   # no "Serving Flask app" lines


def inject(head: bytes = b"", before_boot: bytes = b"", body_end: bytes = b""):
    """Add test scripts to the page the server sends."""
    orig = web._frontend

    def patched():
        f = dict(orig())
        page = f["page"]
        if before_boot:
            i = page.index(b'<script src="/static/js/boot.js')
            page = page[:i] + before_boot + page[i:]
        page = page.replace(b"<head>", b"<head>" + head, 1)
        page = page.replace(b"</body>", body_end + b"</body>", 1)
        f["page"] = page
        return f

    web._frontend = patched


# Collects JavaScript errors from the moment the page starts.
ERROR_CATCHER = b"""<script>
window.__errs = [];
addEventListener('error', e => __errs.push('error: ' + e.message + ' @' + (e.filename || '').split('/').pop() + ':' + e.lineno));
addEventListener('unhandledrejection', e => __errs.push('rejection: ' + ((e.reason && e.reason.message) || e.reason)));
const __ce = console.error; console.error = (...a) => { __errs.push('console.error: ' + a.join(' ')); __ce(...a); };
</script>"""


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def serve() -> int:
    port = free_port()
    threading.Thread(target=lambda: web.app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False),
                     daemon=True).start()
    for _ in range(50):                            # wait until it answers
        try:
            s = socket.socket()
            s.settimeout(0.2)
            s.connect(("127.0.0.1", port))
            s.close()
            return port
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("the app server didn't start")


class Browser:
    """Headless Firefox (default) or an invisible WebKitGTK view (webkit=True,
    the engine the real app window uses)."""

    def __init__(self, url: str, webkit: bool = False):
        self.profile = tempfile.mkdtemp(prefix="kc-ff-")
        with open(os.path.join(self.profile, "user.js"), "w") as f:   # exact timers for the profiler
            f.write('user_pref("privacy.reduceTimerPrecision", false);\n'
                    'user_pref("dom.min_background_timeout_value", 4);\n')
        if webkit:
            env = {**os.environ, "GDK_BACKEND": "x11", "WEBKIT_DISABLE_COMPOSITING_MODE": "1",
                   "WEBKIT_DISABLE_DMABUF_RENDERER": "1"}
            cmd = [sys.executable, os.path.join(HERE, "webkit_view.py"), url]
        else:
            if not shutil.which("firefox"):
                raise SystemExit("firefox not found (sudo apt install firefox-esr), or use --webkit")
            env = None
            cmd = ["firefox", "--headless", "--no-remote", "--profile", self.profile, url]
        self.proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)


def cleanup():
    shutil.rmtree(TMP, ignore_errors=True)
