"""Desktop window: starts the Flask backend and opens the pywebview window."""

from __future__ import annotations

import os
import socket
import threading
import time

from .store import _port
from .web import app


# =============================================================================
# Desktop launcher
# =============================================================================
def _wait_for_port(port: int, host: str = "127.0.0.1", timeout: float = 20) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex((host, port)) == 0:
                return True
        time.sleep(0.2)
    return False


def _run_server(port: int) -> None:
    # threaded=True so the OAuth /callback and API calls are served concurrently;
    # use_reloader=False because we're inside a thread.
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True, use_reloader=False)


def main() -> None:
    import webview
    port = _port()
    threading.Thread(target=_run_server, args=(port,), daemon=True).start()
    if not _wait_for_port(port):
        raise RuntimeError(f"Backend did not start on port {port}")

    main_win = webview.create_window(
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

