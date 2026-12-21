"""Kite Connect: login, quotes, historical candles and Kite's own market lists
(top gainers / losers / most active, ranked in Rust)."""

from __future__ import annotations

import heapq
import logging
import sys
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urljoin, urlparse

import requests

from kiteconnect import KiteConnect
from kiteconnect.exceptions import TokenException

import kitecore  # Rust core (./kitecore): built and installed by KiteChart.sh
import orjson    # Rust JSON library: every JSON encode/decode in the app
from kiteconnect import exceptions as kite_ex
from .store import INTERVAL_PLAN, IST, load, update


# =============================================================================
# Kite's own market lists: Top Gainers / Top Losers / Most Active
# =============================================================================
# Every stock list in this version comes from Zerodha Kite Connect only — no
# nseindia.com, no hidden browser window. KiteService.market() sweeps the chosen
# universe with Kite's /quote API (500 instruments per call, Kite's 1 quote call
# per second) and hands the raw replies to Rust (kitecore.Market), which ranks:
#   * Top Gainers  (page 1): biggest % rise vs the previous close
#   * Top Losers   (page 6): biggest % fall vs the previous close
#     (both: LTP range + minimum day volume from the toolbar)
#   * Active Stock Gainers / Losers (pages 3/4): the MOST_ACTIVE_TOP highest-
#     volume and MOST_ACTIVE_TOP highest-traded-value stocks of the universe,
#     then the LTP range, then their biggest % gainers / losers
# Universe (toolbar "Universe"): every NSE equity listed in Kite's instrument
# dump (~2,900 after dropping BE/SM/GB… series and ETFs, ~6 quote calls), or
# only F&O stocks (from Kite's NFO instrument dump, 1 quote call).
MARKET_SCAN_TTL = 20.0     # seconds a sweep counts as fresh while the market is open
MARKET_SCAN_STALE = 120.0  # older than TTL but younger than this: served while re-sweeping
MARKET_CLOSED_TTL = 300.0  # outside market hours prices don't move: sweep every 5 min
QUOTE_CHUNK = 500          # Kite's max instruments per quote call
QUOTE_MIN_GAP = 1.05       # seconds between quote/LTP calls (Kite: 1 per second)
MOST_ACTIVE_TOP = 20       # like an exchange's 20-row most-active lists
UNIVERSES = ("all", "fno")
# Exchange-traded funds aren't stocks: kept out of the lists (Kite's own
# instrument names / symbols mark them).
ETF_NAME_WORDS = (" ETF", "ETF ", "BEES")
ETF_SYMBOL_ENDS = ("BEES", "ETF", "IETF", "-ETF")


def _market_live(now: datetime | None = None) -> bool:
    """True from the 09:00 pre-open to just after the 15:30 close, Mon-Fri (IST)."""
    now = now or datetime.now(IST)
    if now.weekday() >= 5:
        return False
    mins = now.hour * 60 + now.minute
    return 9 * 60 <= mins <= 15 * 60 + 35



# =============================================================================
# Kite Connect: auth + historical candles
# =============================================================================

# App-level session length: a login is good for exactly this long, then the app
# logs itself off (a live countdown drives the auto-logoff in the browser).
# Zerodha's own token may expire earlier (~6am next day); if it dies first we
# detect the TokenException and re-prompt.
SESSION_VALID_SECONDS = 8 * 3600

# Minimum spacing between Kite historical-data calls (limit is 3 req/sec).
HIST_MIN_GAP = 0.35

# Charts showing the same stock share one download for this long (page 1 and
# page 3 often hold the same stock; popouts and stock tabs repeat them too).
# Kept under the 30 s refresh so every refresh still gets new bars; the live
# websocket keeps the forming candle current in between.
CANDLE_CACHE_SECS = 12

# Bar length of each native Kite interval (for "bars since" refreshes).
NATIVE_SECS = {"minute": 60, "3minute": 180, "5minute": 300, "10minute": 600,
               "15minute": 900, "30minute": 1800, "60minute": 3600, "day": 86400}


class _HistPacer:
    """Spaces Kite historical calls HIST_MIN_GAP apart, serving urgent calls
    (charts on the page you are looking at) before background ones; FIFO
    within each class."""

    def __init__(self, gap: float):
        self._gap = gap
        self._cv = threading.Condition()
        self._queue: list[tuple[int, int]] = []
        self._seq = 0
        self._last = 0.0

    def wait(self, urgent: bool) -> None:
        with self._cv:
            me = (0 if urgent else 1, self._seq)
            self._seq += 1
            heapq.heappush(self._queue, me)
            self._cv.notify_all()            # a new urgent head must re-time
            while True:
                if self._queue[0] == me:
                    wait = self._last + self._gap - time.monotonic()
                    if wait <= 0:
                        heapq.heappop(self._queue)
                        self._last = time.monotonic()
                        self._cv.notify_all()
                        return
                    self._cv.wait(wait)
                else:
                    self._cv.wait()

# Zerodha's own (undocumented) web-login endpoints. We POST the remembered
# User ID + password, then the 2FA/TOTP code the user types, to obtain the
# session cookie, then walk the Kite Connect redirect to grab a request_token.
KITE_LOGIN_URL = "https://kite.zerodha.com/api/login"
KITE_TWOFA_URL = "https://kite.zerodha.com/api/twofa"
KITE_CONNECT_URL = "https://kite.zerodha.com/connect/login"

# How long a login started by the Login button stays usable for the code.
LOGIN_PENDING_SECONDS = 240

_LOGIN_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "X-Kite-Version": "3",
    "Referer": "https://kite.zerodha.com/",
}


class KiteError(Exception):
    pass


def _nse_key(symbol: str) -> str:
    """Kite's instrument key for an NSE ticker: "SBIN" -> "NSE:SBIN"."""
    return symbol if symbol.startswith("NSE:") else f"NSE:{symbol}"


def _split_fresh(cache: dict, symbols: list[str], max_age: float, now: float) -> tuple[dict, list]:
    """From a {symbol: (fetched_at, value)} cache: the values still younger than
    `max_age`, and the symbols that need fetching again."""
    out, stale = {}, []
    for s in symbols:
        hit = cache.get(s)
        if hit and now - hit[0] < max_age:
            out[s] = hit[1]
        else:
            stale.append(s)
    return out, stale


class SessionExpired(KiteError):
    """Kite rejected (or we already dropped) the access token: the browser
    must stop refreshing and ask for a fresh login."""


# App log (stderr -> data/kitechart.log via launcher/KiteChart.sh). werkzeug's request log
# only shows "400"; the reason Kite gave goes here.
log = logging.getLogger("kitechart")
if not log.handlers:
    _h = logging.StreamHandler(sys.stderr)
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False

_warn_seen: dict[str, float] = {}
_warn_lock = threading.Lock()


def warn_throttled(key: str, msg: str, every: float = 60.0) -> None:
    """Log a warning, but the same `key` at most once per `every` seconds —
    a failing refresh loop would otherwise write thousands of identical lines."""
    now = time.monotonic()
    with _warn_lock:
        if now - _warn_seen.get(key, -every) < every:
            return
        _warn_seen[key] = now
    log.warning(msg)


def _looks_like_bad_token(e: Exception) -> bool:
    """A 403 that is really a dead session but didn't arrive as TokenException."""
    if getattr(e, "code", None) != 403:
        return False
    m = str(e).lower()
    return "access_token" in m or "api_key" in m or "session" in m or "token" in m


class FastKiteConnect(KiteConnect):
    """KiteConnect whose two bulky downloads skip kiteconnect's Python parsing:
    the raw HTTP body goes straight to Rust. Same URL, headers and error
    handling (kiteconnect exceptions) as KiteConnect._request; any reply Rust
    doesn't recognise is handed back to kiteconnect's own parser."""

    def _get_raw(self, route: str, url_args: dict, params: dict | None = None):
        url = urljoin(self.root, self._routes[route].format(**url_args))
        headers = {"X-Kite-Version": self.kite_header_version, "User-Agent": self._user_agent()}
        if self.api_key and self.access_token:
            headers["Authorization"] = f"token {self.api_key}:{self.access_token}"
        r = self.reqsession.request("GET", url, params=params, headers=headers,
                                    verify=not self.disable_ssl, allow_redirects=True,
                                    timeout=self.timeout, proxies=self.proxies)
        if r.status_code != 200:
            self._raise_for(r)
        return r

    def _raise_for(self, r):
        """kiteconnect's error handling for a reply Rust couldn't use."""
        if "json" not in r.headers.get("content-type", ""):
            raise kite_ex.DataException(f"Unexpected reply ({r.status_code}): {r.content[:200]!r}")
        try:
            data = orjson.loads(r.content)
        except orjson.JSONDecodeError:
            raise kite_ex.DataException(f"Couldn't parse the JSON response received from the server: {r.content[:200]!r}")
        if data.get("status") == "error" or data.get("error_type"):
            if self.session_expiry_hook and r.status_code == 403 and data.get("error_type") == "TokenException":
                self.session_expiry_hook()
            exp = getattr(kite_ex, data.get("error_type") or "", kite_ex.GeneralException)
            raise exp(data.get("message", "Kite error"), code=r.status_code)
        raise kite_ex.DataException(f"Unexpected reply ({r.status_code})")

    def historical_series(self, token: int, from_dt: datetime, to_dt: datetime,
                          interval: str, rule: str | None) -> "kitecore.CandleSeries":
        """historical_data() + candle conversion (+ week/month resample) in Rust."""
        fmt = "%Y-%m-%d %H:%M:%S"
        r = self._get_raw("market.historical", {"instrument_token": token, "interval": interval},
                          {"from": from_dt.strftime(fmt), "to": to_dt.strftime(fmt),
                           "interval": interval, "continuous": 0, "oi": 0})
        try:
            return kitecore.kite_candles(r.content, rule)
        except ValueError:
            pass
        data = orjson.loads(r.content)   # odd payload: kiteconnect's parser decides
        if data.get("status") == "error" or data.get("error_type"):
            self._raise_for(r)
        return kitecore.candles_series_obj(self._format_historical(data["data"]), rule)

    def instruments_index(self, exchange: str = "NSE"):
        """instruments(exchange) -> ({"NSE:SYM": token}, SymbolIndex), CSV parsed in Rust."""
        r = self._get_raw("market.instruments", {"exchange": exchange})
        if "csv" not in r.headers.get("content-type", ""):
            self._raise_for(r)
        try:
            return kitecore.instruments_from_csv(r.content)
        except ValueError:
            return kitecore.build_instruments(self._parse_instruments(r.content))


class KiteService:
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

    # ---- auth -----------------------------------------------------------
    @staticmethod
    def _session_expiry(cfg: dict) -> float:
        """Epoch second at which the current login lapses (0 if not logged in)."""
        k = cfg["kite"]
        if not k["access_token"]:
            return 0.0
        return float(k.get("access_token_time") or 0) + SESSION_VALID_SECONDS

    @classmethod
    def _token_valid(cls, cfg: dict) -> bool:
        # Strictly valid for SESSION_VALID_SECONDS (8h) from login — the session
        # is meant to auto-expire on the dot, not linger for the calendar day.
        exp = cls._session_expiry(cfg)
        return exp > time.time()

    def _invalidate(self) -> None:
        def _mut(c):
            c["kite"]["access_token"] = ""
            c["kite"]["access_token_time"] = 0
        update(_mut)

    def _expired(self, why: str = "") -> SessionExpired:
        """Kite rejected the token: drop the saved session, return the error to raise."""
        self._invalidate()
        return SessionExpired(f"Session expired{why}. Please log in again.")

    def _kite_for(self, api_key: str) -> KiteConnect:
        if self._kite is None or self._kite.api_key != api_key:
            self._kite = FastKiteConnect(api_key=api_key)
        return self._kite

    def _client(self) -> KiteConnect:
        cfg = load()
        api_key = cfg["kite"]["api_key"]
        if not api_key:
            raise KiteError("API key not set. Save your API key/secret first.")
        kite = self._kite_for(api_key)
        if not self._token_valid(cfg):
            raise SessionExpired("Session expired. Please log in again.")
        kite.set_access_token(cfg["kite"]["access_token"])
        return kite

    def _call(self, what: str, fn, *args):
        """Run a Kite API call; an expired token drops the saved session."""
        try:
            return fn(*args)
        except TokenException:
            raise self._expired()
        except Exception as e:
            if _looks_like_bad_token(e):
                raise self._expired(f" ({e})")
            raise KiteError(f"{what} error: {e}")

    def complete_login(self, request_token: str) -> None:
        k = load()["kite"]
        if not k["api_key"] or not k["api_secret"]:
            raise KiteError("Save your API key/secret first.")
        self._finish_login(k["api_key"], k["api_secret"], request_token)

    def _finish_login(self, api_key: str, api_secret: str, request_token: str) -> None:
        """Exchange a request_token for an access token and save it."""
        kite = self._kite_for(api_key)
        try:
            data = kite.generate_session(request_token, api_secret=api_secret)
        except Exception as e:  # kiteconnect raises its own exception types
            raise KiteError(f"Login failed: {e}")
        access_token = data["access_token"]

        def _mut(c):
            c["kite"]["access_token"] = access_token
            c["kite"]["access_token_time"] = time.time()
        update(_mut)
        kite.set_access_token(access_token)

    def _login_creds(self) -> tuple[str, str, str, str]:
        k = load()["kite"]
        if not k["api_key"] or not k["api_secret"]:
            raise KiteError("Save your API key/secret first.")
        if not k.get("user_id") or not k.get("password"):
            raise KiteError("Save your Zerodha User ID and password first (API keys).")
        return k["api_key"], k["api_secret"], k["user_id"], k["password"]

    @staticmethod
    def _login_step1(user_id: str, password: str) -> tuple:
        """User ID + password -> (session, request_id, twofa_type). This is the
        step that makes Zerodha send the app code to the Kite mobile app."""
        sess = requests.Session()
        sess.headers.update(_LOGIN_HEADERS)
        try:
            r = sess.post(KITE_LOGIN_URL,
                          data={"user_id": user_id, "password": password}, timeout=10)
            j = r.json()
        except Exception as e:
            raise KiteError(f"Could not reach Zerodha login: {e}")
        if j.get("status") != "success":
            raise KiteError(j.get("message") or "Wrong User ID or password.")
        return sess, j["data"]["request_id"], j["data"].get("twofa_type", "totp")

    def start_login(self) -> str:
        """Run step 1 as soon as Login is clicked, so the app code is already on
        the phone when the code box opens. Returns Zerodha's 2FA type."""
        _, _, user_id, password = self._login_creds()
        with self._login_lock:
            sess, request_id, twofa_type = self._login_step1(user_id, password)
            self._pending_login = (time.time(), sess, user_id, request_id, twofa_type)
        return twofa_type

    def auto_login(self, twofa: str) -> None:
        """Finish the login with the 2FA / app code the user typed. Uses the
        login Login already started; if there is none (or it is stale), sends
        the User ID + password first, as before."""
        api_key, api_secret, user_id, password = self._login_creds()
        twofa = (twofa or "").strip()
        if not twofa:
            raise KiteError("Enter your 2FA / app code.")

        with self._login_lock:
            p = self._pending_login
            if p and p[2] == user_id and time.time() - p[0] < LOGIN_PENDING_SECONDS:
                _, sess, _, request_id, twofa_type = p
            else:
                sess, request_id, twofa_type = self._login_step1(user_id, password)
                self._pending_login = (time.time(), sess, user_id, request_id, twofa_type)

            # Step 2 — the code -> a valid session cookie. On a wrong code the
            # started login is kept, so the user can simply retype it.
            try:
                r = sess.post(KITE_TWOFA_URL, data={
                    "user_id": user_id, "request_id": request_id,
                    "twofa_value": twofa, "twofa_type": twofa_type, "skip_session": "",
                }, timeout=10)
                j2 = r.json()
            except Exception as e:
                raise KiteError(f"2FA request failed: {e}")
            if j2.get("status") != "success":
                raise KiteError(j2.get("message") or "Invalid 2FA / app code.")
            self._pending_login = None

        # Walk the Connect redirect chain to pull out the request_token, then
        # exchange it for an access token exactly like the manual callback does.
        request_token = self._grab_request_token(sess, api_key)
        self._finish_login(api_key, api_secret, request_token)

    def _grab_request_token(self, sess: requests.Session, api_key: str) -> str:
        """Follow the Kite Connect login redirects (without hitting our own
        /callback) and return the request_token handed back in the URL."""
        url = f"{KITE_CONNECT_URL}?v=3&api_key={api_key}"
        for _ in range(10):
            try:
                resp = sess.get(url, allow_redirects=False, timeout=10)
            except Exception as e:
                raise KiteError(f"Could not obtain request token: {e}")
            loc = resp.headers.get("Location", "")
            if not loc:
                qs = parse_qs(urlparse(resp.url).query)
                if "request_token" in qs:
                    return qs["request_token"][0]
                raise KiteError(
                    "Zerodha did not return a request token. Check that your Kite "
                    "app's redirect URL is set to this app's /callback address.")
            if "request_token=" in loc:
                return parse_qs(urlparse(loc).query)["request_token"][0]
            url = urljoin(url, loc)
        raise KiteError("Too many redirects while logging in.")

    def logout(self) -> None:
        """Drop the saved session (used by the 8h auto-logoff and manual logout)."""
        self._invalidate()

    def status(self) -> dict:
        cfg = load()
        k = cfg["kite"]
        valid = self._token_valid(cfg)
        return {
            "has_keys": bool(k["api_key"] and k["api_secret"]),
            # Both credentials remembered => the Login button only needs the 2FA code.
            "has_credentials": bool(k.get("user_id") and k.get("password")),
            "logged_in": valid,
            # When the 8h session lapses (epoch seconds) — the UI counts down to
            # this and logs off automatically on reaching it. 0 when logged out.
            "session_expires_at": self._session_expiry(cfg) if valid else 0,
            "session_seconds": SESSION_VALID_SECONDS,
        }

    # ---- instruments ----------------------------------------------------
    def _ensure_instruments(self):
        # Refresh the instrument map at most once per hour.
        if self._instruments and (time.time() - self._instruments_loaded_at) < 3600:
            return
        kite = self._client()
        # Rust: NSE cash segment only, "EQ" wins ticker collisions; also builds
        # the sorted index behind the page-2 search box's autocomplete.
        self._instruments, self._search_index = self._call("Instruments", kite.instruments_index, "NSE")
        self._instruments_loaded_at = time.time()
        self._etfs = set(self._search_index.matching(list(ETF_NAME_WORDS), list(ETF_SYMBOL_ENDS)))

    def _ensure_fno(self) -> set[str]:
        """F&O stocks (NSE tickers with futures), from Kite's NFO instrument
        dump, refreshed at most once per hour."""
        if self._fno and (time.time() - self._fno_loaded_at) < 3600:
            return self._fno
        kite = self._client()
        r = self._call("Instruments (NFO)", kite._get_raw, "market.instruments", {"exchange": "NFO"})
        if "csv" not in r.headers.get("content-type", ""):
            kite._raise_for(r)
        self._fno = set(kitecore.fno_underlyings(r.content))   # Rust
        self._fno_loaded_at = time.time()
        return self._fno

    def token_for(self, symbol: str) -> int:
        self._ensure_instruments()
        token = self._instruments.get(_nse_key(symbol))
        if token is None:
            raise KiteError(f"Instrument not found for {symbol}")
        return token

    def search_symbols(self, query: str, limit: int = 12) -> list[dict]:
        """Autocomplete for the page-2 search box: match the typed text against
        the NSE ticker and company name. Ticker-prefix hits rank first."""
        self._ensure_instruments()
        return self._search_index.search(query or "", limit)   # Rust

    def ltp(self, symbols: list[str]) -> dict[str, float]:
        """Last traded price for several symbols in one call (for live ticks)."""
        keys = {s: _nse_key(s) for s in symbols}
        kite = self._client()
        self._quote_wait()
        raw = self._call("LTP", kite.ltp, list(keys.values()))
        return {s: raw[k].get("last_price") for s, k in keys.items() if k in raw}

    def trades_today(self) -> list[dict]:
        """Every trade executed today on this account (Kite clears the list daily)."""
        return self._call("Trades", self._client().trades)

    def circuits(self, symbol: str) -> dict:
        # Generous max_age: the frontend's batched 1-minute circuit tick keeps
        # these fresh, so candle loads rarely need a quote call of their own.
        return self.circuits_many([symbol], max_age=90)[symbol]

    def circuits_many(self, symbols: list[str], max_age: float = 50) -> dict[str, dict]:
        """Upper/lower circuit limits straight from Zerodha's quote API. Entries
        older than `max_age` seconds are re-fetched in ONE batched quote call
        (under 60 so the frontend's 1-minute tick always gets fresh values), so
        a 1-minute refresh of every charted stock stays far under Kite's 1 req/s
        limit. Failures aren't cached — the next refresh simply retries."""
        now = time.time()
        out, stale = _split_fresh(self._circuits, symbols, max_age, now)
        if stale:
            keys = {s: _nse_key(s) for s in stale}
            try:
                kite = self._client()
                self._quote_wait()
                raw = kite.quote(list(keys.values()))
            except TokenException:
                raise self._expired()
            except Exception as e:
                warn_throttled("quote:refresh", f"quote refresh failed, keeping last known prices: {e}")
                raw = {}                         # quote hiccup: keep last known
            today = datetime.now(IST).date()
            for s, key in keys.items():
                q = raw.get(key) or {}
                lim = {"upper": q.get("upper_circuit_limit") or None,
                       "lower": q.get("lower_circuit_limit") or None,
                       "open": self._today_open(q, today)}
                if lim["upper"] or lim["lower"]:
                    self._circuits[s] = (now, lim)
                elif s in self._circuits:
                    lim = self._circuits[s][1]   # fetch failed: keep last known
                out[s] = lim
        return out

    def quotes_many(self, symbols: list[str]) -> dict[str, dict]:
        """Last price, opening price and day volume per symbol, in one quote
        call (for the watchlist). The open is today's once the pre-open auction
        has set it; before that, the last session's, so it matches the last
        price and volume, which are also still the last session's."""
        keys = {s: _nse_key(s) for s in symbols}
        kite = self._client()
        self._quote_wait()
        raw = self._call("Quote", kite.quote, list(keys.values()))
        today = datetime.now(IST).date()
        out = {}
        for s, key in keys.items():
            q = raw.get(key)
            if not q:
                continue
            out[s] = {
                "ltp": q.get("last_price"),
                "open": self._today_open(q, today) or (q.get("ohlc") or {}).get("open") or None,
                "volume": q.get("volume"),
            }
        return out

    def leverage_many(self, symbols: list[str], max_age: float = 290) -> dict[str, float]:
        """Intraday (MIS) leverage per symbol, e.g. 5.0 for 5x, from Zerodha's
        margin calculator: a 1-share MIS buy, ignoring open positions so a
        position you already hold can't skew the number. Leverage = order value
        / margin blocked. Cached just under 5 minutes so the frontend's 5-minute
        tick always gets fresh values; one batched call for all stale symbols."""
        now = time.time()
        out, stale = _split_fresh(self._leverage, symbols, max_age, now)
        if not stale:
            return out
        kite = self._client()                    # not logged in -> KiteError to caller
        order = lambda s: {
            "exchange": "NSE", "tradingsymbol": s, "transaction_type": "BUY",
            "variety": "regular", "product": "MIS", "order_type": "MARKET",
            "quantity": 1, "price": 0, "trigger_price": 0,
        }
        rows, prices = {}, {}
        try:
            res = kite.basket_order_margins([order(s) for s in stale], consider_positions=False)
            rows = {r.get("tradingsymbol"): r for r in (res or {}).get("orders") or []}
        except TokenException:
            raise self._expired()
        except Exception:
            # One bad symbol (e.g. MIS not allowed) can fail the whole basket:
            # ask one at a time so the rest still get a number.
            for s in stale if len(stale) > 1 else []:
                try:
                    res = kite.basket_order_margins([order(s)], consider_positions=False)
                    rows.update({r.get("tradingsymbol"): r for r in (res or {}).get("orders") or []})
                except TokenException:
                    raise self._expired()
                except Exception as e:
                    # Normal for a stock that doesn't allow MIS: it just gets
                    # no leverage (and is skipped). Logged rarely, for clues.
                    warn_throttled("margins:one", f"MIS margin lookup failed for {s} (and maybe others): {e}", every=600)
        try:
            prices = self.ltp(stale)
        except KiteError:
            pass                                 # fall back to Kite's own leverage field
        for s in stale:
            r = rows.get(s) or {}
            # Work it out from price / margin so the decimals are exact (3.83x);
            # Kite's own `leverage` field is only the fallback.
            lev = r.get("leverage")
            if r.get("total") and prices.get(s):
                lev = prices[s] / r["total"]
            if lev and lev > 0:
                lev = round(float(lev), 2)
                self._leverage[s] = (now, lev)
                out[s] = lev
            elif s in self._leverage:
                out[s] = self._leverage[s][1]    # fetch failed: keep last known
        return out

    @staticmethod
    def _today_open(q: dict, today) -> float | None:
        """Today's opening price from a quote, or None if it isn't set yet.
        NSE fixes it in the 09:00-09:08 pre-open auction, well before 09:15.
        Until then the quote's ohlc.open is still the previous session's, so
        only trust it once the last trade (the auction match) is from today."""
        ltt = q.get("last_trade_time")
        if not isinstance(ltt, datetime):
            return None
        if ltt.tzinfo is not None:               # Kite sends naive IST; be safe
            ltt = ltt.astimezone(IST)
        if ltt.date() != today:
            return None
        return (q.get("ohlc") or {}).get("open") or None

    # ---- Kite's own market lists for pages 1/3/4/6 ------------------------
    def _quote_wait(self) -> None:
        """Space quote/LTP calls QUOTE_MIN_GAP apart (Kite allows 1 per second)."""
        with self._quote_gate:
            wait = self._quote_last + QUOTE_MIN_GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._quote_last = time.monotonic()

    def _universe_keys(self, universe: str) -> list[str]:
        """Kite quote keys ("NSE:SYM") of every stock in the universe."""
        self._ensure_instruments()
        # Plain "SYMBOL" is the EQ series. Other series carry a two-letter
        # suffix ("-BE", "-SM", "-GB", "-N1"...) and can't be traded MIS anyway;
        # longer hyphenated names (BAJAJ-AUTO, NAM-INDIA) are equities.
        keys = [k for k in self._instruments
                if ("-" not in k or len(k.rsplit("-", 1)[1]) != 2) and k[4:] not in self._etfs]
        if universe == "fno":
            fno = self._ensure_fno()
            keys = [k for k in keys if k[4:] in fno]
        return keys

    def market(self, universe: str = "all") -> "kitecore.Market":
        """Quote sweep of the universe (kitecore.Market, rows held in Rust).
        Fresh for MARKET_SCAN_TTL seconds (MARKET_CLOSED_TTL outside market
        hours); after that, up to MARKET_SCAN_STALE seconds old, the last sweep
        is returned at once while a new one runs in the background (an all-NSE
        sweep takes ~6 s at Kite's 1 quote call per second)."""
        universe = universe if universe in UNIVERSES else "all"
        ttl = MARKET_SCAN_TTL if _market_live() else MARKET_CLOSED_TTL
        sc = self._scan
        age = time.time() - sc[0] if sc and sc[1] == universe else None
        if age is not None and age < ttl:
            return sc[2]
        if age is not None and age < max(MARKET_SCAN_STALE, ttl * 2):
            if not self._scan_lock.locked():
                threading.Thread(target=self._rescan_bg, args=(universe,),
                                 name="market-scan", daemon=True).start()
            return sc[2]
        with self._scan_lock:
            sc = self._scan
            if sc and sc[1] == universe and time.time() - sc[0] < ttl:
                return sc[2]
            return self._do_scan(universe)

    def _rescan_bg(self, universe: str) -> None:
        if not self._scan_lock.acquire(blocking=False):
            return
        try:
            self._do_scan(universe)
        except Exception as e:                   # next request retries / reports it
            warn_throttled("market-scan", f"Market scan failed: {e}")
        finally:
            self._scan_lock.release()

    def _do_scan(self, universe: str) -> "kitecore.Market":
        kite = self._client()                    # not logged in -> KiteError to caller
        keys = self._universe_keys(universe)
        if not keys:
            raise KiteError("Kite returned no instruments for this universe")
        bodies: list[bytes] = []
        for i in range(0, len(keys), QUOTE_CHUNK):
            self._quote_wait()
            r = self._call("Quote", kite._get_raw, "market.quote", {}, {"i": keys[i:i + QUOTE_CHUNK]})
            bodies.append(r.content)
        try:
            # Rust parses the raw replies without the GIL: LTP, day volume,
            # traded value, % change vs previous close; only stocks that traded
            # in the latest session are kept.
            mk = kitecore.Market(bodies)
        except ValueError as e:
            raise KiteError(f"Unexpected quote reply from Kite: {e}")
        self._scan = (time.time(), universe, mk)
        return mk

    def _with_names(self, rows: list[dict]) -> list[dict]:
        """Fill in company names (Kite instrument list) for the rows shown."""
        for r in rows:
            if not r.get("name"):
                r["name"] = self._search_index.name_of(r["symbol"])
        return rows

    def lists(self, f: dict, limit: int = 4) -> dict:
        """All four Kite lists from one sweep, `limit` candidates each:
        top_gainers / top_losers (LTP range + min volume) and active_gainers /
        active_losers (most active by volume and value, LTP range), plus the
        sweep's session date and market breadth."""
        universe = f.get("universe") if f.get("universe") in UNIVERSES else "all"
        self._client()               # logged out -> SessionExpired, even with a cached sweep
        mk = self.market(universe)
        lo, hi = f.get("min_price"), f.get("max_price")
        mv = mk.movers(lo, hi, float(f.get("min_volume") or 0), limit)              # Rust
        act = mk.most_active(lo, hi, MOST_ACTIVE_TOP, limit)                         # Rust
        return {
            "top_gainers": self._with_names(mv["up"]),
            "top_losers": self._with_names(mv["down"]),
            "active_gainers": self._with_names(act["up"]),
            "active_losers": self._with_names(act["down"]),
            "session": mk.session,
            "breadth": mk.breadth(),
            "universe": universe,
        }

    # ---- candles --------------------------------------------------------
    def _key_lock(self, key: str) -> threading.Lock:
        with self._key_locks_lock:
            return self._key_locks.setdefault(key, threading.Lock())

    def candles(self, symbol: str, interval: str, recent: bool = False,
                since: int | None = None, urgent: bool = True) -> "tuple[kitecore.CandleSeries, float]":
        """Candles for the chart.

        * full load (no `recent`/`since`): the interval's whole lookback.
        * `since` (epoch s of the chart's newest bar that came from Kite): live
          refresh, only bars from that one on — a few bars instead of days.
        * `recent` without `since`: the last few days (older frontends).
        week/month always load in full (they are resampled from day bars).
        Returns (series, epoch seconds when its Kite request was sent): the
        browser keeps live-tick values that are newer than that.
        Fetches go through a short shared cache, so two charts on the same
        stock cost one Kite call, and `urgent` (visible-page) calls jump the
        queue of background refreshes."""
        if interval not in INTERVAL_PLAN:
            raise KiteError(f"Unsupported interval {interval}")
        kite = self._client()
        token = self.token_for(symbol)
        native, lookback = INTERVAL_PLAN[interval]
        rule = interval if interval in ("week", "month") else None
        to_dt = datetime.now(IST)          # IST wall-clock, not PC-local time
        full = rule is not None or (since is None and not recent)
        if not full:
            lookback = min(lookback, timedelta(days=10 if interval == "day" else 5))
        from_ts = int((to_dt - lookback).timestamp())
        if not full and since is not None:
            # Start one bar before the newest Kite bar, so the reply overlaps
            # what the chart has (it then merges instead of reloading).
            from_ts = max(from_ts, int(since) - NATIVE_SECS[native])
        want = None if full else from_ts
        key = f"{symbol}|{interval}"

        store = self._candle_store
        hit = store.get(key, want, time.time(), CANDLE_CACHE_SECS)
        if hit is not None:
            return hit
        with self._key_lock(key):          # same chart requested twice: one fetch
            hit = store.get(key, want, time.time(), CANDLE_CACHE_SECS)
            if hit is not None:
                return hit
            self._pacer.wait(urgent)       # Kite: ~3 historical calls/sec
            sent = time.time()
            # Rust parses Kite's raw reply (no per-bar dateutil, no GIL) into
            # the chart's epoch-second series; week/month are aggregated from
            # day bars into ISO weeks / calendar months.
            from_dt = datetime.fromtimestamp(from_ts, IST)
            series = self._call("Historical data", kite.historical_series,
                                token, from_dt, datetime.now(IST), native, rule)
            store.put(key, series, from_ts, full, time.time(), sent)
            return series, sent


service = KiteService()


