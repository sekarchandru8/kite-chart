"""The Kite Connect service: one KiteService (`service`) that the routes and
the live-tick hub share. Its methods are split by topic:

  kite_client.py   the app log (+ warn_throttled), errors, FastKiteConnect
  kite_auth.py     login (User ID + password + 2FA), the 8 h session
  kite_quotes.py   instruments, symbol search, quotes, circuits, MIS leverage
  kite_market.py   Kite's own market lists (top gainers / losers / most active)
  kite_candles.py  historical candles for the charts (paced, cached in Rust)

Everything else imports from here (`from .kite import service, KiteError, ...`)."""

from __future__ import annotations

import threading

from kiteconnect import KiteConnect

import kitecore  # Rust core (./kitecore): built and installed by KiteChart.sh
from .kite_auth import SESSION_VALID_SECONDS, AuthMixin
from .kite_candles import HIST_MIN_GAP, CandlesMixin, _HistPacer
from .kite_client import (FastKiteConnect, KiteError, SessionExpired, _warn_seen, log,
                          warn_throttled)
from .kite_market import UNIVERSES, MarketMixin
from .kite_quotes import QuotesMixin

__all__ = ["FastKiteConnect", "KiteError", "KiteService", "SESSION_VALID_SECONDS",
           "SessionExpired", "UNIVERSES", "_warn_seen", "log", "service", "warn_throttled"]


class KiteService(AuthMixin, QuotesMixin, MarketMixin, CandlesMixin):
    def __init__(self):
        self._kite: KiteConnect | None = None
        self._instruments: dict[str, int] = {}   # "NSE:SYMBOL" -> token
        self._instruments_loaded_at = 0.0
        self._search_index = kitecore.SymbolIndex()   # Rust: (tradingsymbol, company name)
        self._circuits: dict[str, tuple[float, dict]] = {}   # symbol -> (fetched_at, limits)
        self._leverage: dict[str, tuple[float, float]] = {}  # symbol -> (fetched_at, MIS leverage)
        self._pacer = _HistPacer(HIST_MIN_GAP)   # paces historical calls, visible page first
        self._candle_store = kitecore.CandleStore()   # Rust: fetched candles, shared by charts
        self._key_locks: dict[str, threading.Lock] = {}
        self._key_locks_lock = threading.Lock()
        # Quote/LTP calls share Kite's 1-per-second limit: one gate for all.
        self._quote_gate = threading.Lock()
        self._quote_last = 0.0
        # Market sweep behind pages 1/3/4/6 (see "Kite's own market lists").
        self._scan_lock = threading.Lock()
        self._scan: tuple[float, str, "kitecore.Market"] | None = None   # (at, universe, sweep)
        self._fno: set[str] = set()              # F&O stocks, from Kite's NFO dump
        self._fno_loaded_at = 0.0
        self._etfs: set[str] = set()             # ETF symbols, kept out of the lists
        # Login begun by the Login button: User ID + password already sent, so
        # Zerodha has pushed the app code to the phone. (at, session, user_id,
        # request_id, twofa_type) — the code typed next is checked against it.
        self._login_lock = threading.Lock()
        self._pending_login: tuple | None = None
        # Login through Zerodha's website: (at, one-time state) — see /callback.
        self._browser_login: tuple | None = None


service = KiteService()
