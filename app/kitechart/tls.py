"""HTTPS / WSS certificate checks for every connection to Zerodha.

* REST + login (requests): the system's certificate store
  (/etc/ssl/certs, kept current by Debian's ca-certificates package through
  apt) instead of the certifi copy pinned in requirements.txt, so new or
  revoked root certificates arrive with normal system updates.
* Live ticks (KiteTicker, Twisted): kiteconnect's own connect() uses Twisted's
  ClientContextFactory, which checks NO certificate: anyone able to intercept
  the connection (public Wi-Fi, a hostile router) could pose as ws.kite.trade
  and receive the access token in the websocket URL. tick_tls() checks the
  certificate chain against the system store and that it names the host.
"""

from __future__ import annotations

import os

SYSTEM_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"


def use_system_certificates() -> None:
    """Point requests at the system's certificates (unless the user already
    chose a bundle with REQUESTS_CA_BUNDLE). Read on every request, so this
    only has to run before the first one."""
    if os.path.isfile(SYSTEM_CA_BUNDLE):
        os.environ.setdefault("REQUESTS_CA_BUNDLE", SYSTEM_CA_BUNDLE)


def tick_tls(host: str, trust_root=None):
    """TLS options for the tick websocket: the server must present a valid
    certificate for `host`, signed by a root in the system store (or by
    `trust_root`, which the tests use for their own local server)."""
    from twisted.internet import ssl
    return ssl.optionsForClientTLS(host, trustRoot=trust_root or ssl.platformTrust())
