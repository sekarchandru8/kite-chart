"""Desktop window: starts the Flask backend and opens the pywebview window."""

from __future__ import annotations

import os
import threading

from werkzeug.serving import make_server

from .kite import log
from .store import _port
from .web import app


# =============================================================================
# Desktop launcher
# =============================================================================
def start_server(port: int):
    """The Flask backend on 127.0.0.1:port, serving in a background thread.
    make_server opens the port before returning, so the window can load at
    once (and a port already in use fails here, with a clear error). It's
    what app.run() uses underneath, without its startup banner and
    "development server" warning in the log. threaded: the OAuth /callback
    and API calls are served concurrently."""
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, name="kite-http", daemon=True).start()
    log.info("Kite Chart started: http://127.0.0.1:%d", port)
    return server


def main() -> None:
    import webview
    port = _port()
    start_server(port)

    webview.create_window(
        "Kite 2×2 Charts — Kite own lists",
        f"http://127.0.0.1:{port}",
        width=1600,
        height=950,
        min_size=(1000, 680),
    )
    # gui='gtk' uses WebKit2GTK on Debian (system python3-gi + gir1.2-webkit2-4.1).
    # KITE_DEBUG=1 enables right-click -> Inspect (DevTools) for frontend debugging.
    # private_mode keeps the WebView's cookies/cache/history in memory only, so the
    # brokerage window (or any other) leaves nothing on disk once closed.
    webview.start(gui="gtk", debug=os.environ.get("KITE_DEBUG") == "1", private_mode=True)

