Kite 2x2 Charts — Debian 13, Python + Rust
==========================================

A desktop app with 2x2 pages of live charts for Zerodha Kite. Every stock list,
quote and candle comes from Zerodha Kite's own data, through Kite Connect.

Unofficial: this app is not made, endorsed or supported by Zerodha. "Zerodha"
and "Kite" are Zerodha's names. It shows market data only and is not financial
advice; check prices, quantities and charges in Kite before you trade.

What you need
  - Debian 13 with a desktop, and an internet connection
  - a Zerodha account
  - a paid Kite Connect API subscription from Zerodha: Rs 500 per month (the
    "Connect" plan, price checked December 2026). The app doesn't work without
    it: the free "Personal" plan has no live prices or past candles. Sign up at
    https://developers.kite.trade, create an app there with the redirect URL
    http://127.0.0.1:5000/callback, then enter its API key and API secret in
    the API keys box

Open the app:  double-click "Kite Chart" (Kite Chart.desktop, in this folder)

On the first double-click a terminal window opens and installs everything the
app needs, with the Rust core (compiled only if wheels/ has no ready-built one),
then opens the app. Later double-clicks open the app directly. Setup runs again automatically when requirements.txt or any
Rust source changes, or the folder is copied to another PC or place.

Top bar
  Always shown: Zerodha Brokerage (today's P&L after charges), Default TF (the
  timeframe of every chart), Login / Logout with the session countdown, and
  Amount ₹ (each chart shows the qty it buys: amount x MIS leverage / price).
  The Static tab adds the symbol search.
  Filters ▾ shows the rest, and hides it again: Universe, Min / Max ₹, Min Vol,
  Refresh, the Leverage filter, Threshold (shares taken off each qty), Refresh
  page, the RAM meter and API keys. Hidden at every start; hidden or not, the
  saved filter values apply.

Tabs (left to right)
  Floorplan              a map of the whole project: what is connected to what,
                         green = working, red = broken (hover a line for why).
                         The checks run inside the app each time the tab opens
                         (live session, tick websocket, routes, Rust module);
                         ↻ Re-check runs them again. Hide / show it from Tabs ▾.
  Top Gainers            the 4 biggest % gainers vs the previous close
  Top Losers             the 4 biggest % losers vs the previous close
  Active Stock Gainers   most active stocks (by volume and by traded value),
                         the 4 biggest % gainers among them
  Active Stock Losers    the same most-active pool, the 4 biggest % losers
  Static                 your own symbols (search box)
  Watchlist              your saved stocks, one chart at a time
  Every tab can be popped out (⧉) or hidden (Tabs ▾).

How the lists are built (all from Kite Connect)
  1. Kite's instrument list gives every NSE equity (EQ series; BE/SM/GB...
     series and ETFs are left out).
  2. One Kite quote sweep of the universe, 500 stocks per call, spaced to Kite's
     1-quote-call-per-second limit: about 6 calls (~6 s) for all NSE, 1 call for
     F&O. The sweep is reused for 20 s while the market is open (5 min when it's
     closed), and refreshed in the background, so the 30 s page refresh doesn't
     wait for it.
  3. Rust (kitecore.Market) ranks the sweep:
       Top Gainers / Losers  % change vs previous close, filtered by your Min ₹ /
                             Max ₹ and Min Vol
       Most active           the 20 highest-volume and the 20 highest-traded-value
                             stocks of the universe, then your Min ₹ / Max ₹, then
                             the biggest % gainers / losers
  4. Each list then goes through the MIS-leverage check (and the
     Leverage filter when it's on): a stock without MIS leverage is skipped and
     the next one moves up.

  Universe (Filters ▾, next to Min ₹)
    All NSE      every NSE equity in Kite's instrument list (default)
    F&O stocks   only stocks with futures, from Kite's NFO instrument list
                 (like the "F&O stocks" universe in Kite's own screener)

  The status bar shows the source and the market breadth, e.g.
    "Lists: Kite · All NSE · 2,312 stocks · ▲1,204 ▼1,031"
  Before 09:15 (or on holidays) the lists show the last trading session; the
  bar then shows "session YYYY-MM-DD".

  The lists need a Kite login (they are built from your Kite session).

How Python and Rust split the work
  Python (app/kitechart/)   everything that talks to the outside world:
                            Flask API + web UI (templates/, static/), Kite Connect login/quotes/
                            historical data, KiteTicker websocket (live ticks),
                            pywebview window, config.json
  Rust   (kitecore/)        the data crunching:
      kitelists.rs    Kite quote sweep -> top gainers / losers / most active,
                      market breadth; F&O stock list from Kite's NFO dump
      leverage.rs     MIS-leverage filter (every chart page)
      instruments.rs  Kite instrument map, page-2 symbol search, company names
      candles.rs      Kite bars -> chart series, week/month resampling, shared cache
      brokerage.rs    "Zerodha Brokerage" window: charges + net P&L
      ticks.rs        KiteTicker binary tick frames
      procmem.rs      top-bar RAM meter
  JSON elsewhere uses Python's own json module.

Folders and files
  Kite Chart.desktop      double-click launcher (calls launcher/KiteChart.sh)
  README.txt              this file
  LICENSE                 MIT licence
  app/
    kitedesktop.py        starts the app (the launcher runs this)
    kitechart/            the Python side, one file per job:
      store.py              data/config.json: settings + Kite login, owner-only
      transfer.py           the encrypted login copy for moving to another PC
      kite.py               KiteService, put together from the kite_*.py parts:
      kite_client.py          the app log, error types, FastKiteConnect
      kite_auth.py            login (User ID + password + 2FA), the session (8 h, or
                              until Zerodha's 06:00 IST logout if that comes first)
      kite_quotes.py          instruments, symbol search, quotes, circuits, MIS
                              leverage (one gate: Kite's 1 quote call a second)
      kite_market.py          Kite's own lists: top gainers / losers / most active
      kite_candles.py         historical candles for the charts
      tls.py                certificate checks on every connection to Zerodha
      ticker.py             live ticks (KiteTicker websocket -> the page)
      web.py                Flask: request guard, page files, every /api route
      floorplan.py          the Floorplan tab
      desktop.py            the app window (pywebview)
    templates/            the HTML pages: index.html (main window),
                          floorplan.html, brokerage.html
    static/style.css      the page's stylesheet
    static/vendor/        the chart library (lightweight-charts 4.1.3, a local
                          copy, Apache-2.0: see its LICENSE file there), so the
                          charts draw without the internet
    static/js/            the page's script, loaded in this order (plain
                          scripts sharing one global scope; see JS_FILES in
                          kitechart/web.py):
      core.js               page state, helpers, market clock, connection bar
      indicators.js         indicator math (SMA, VWAP, volume profile, FVG, OB)
      chart-panel.js        ChartPanel: one chart, its toolbar and controls;
                            the rest of its methods are in the next three:
      chart-panel-load.js     loading candles, the view (live edge / frozen)
      chart-panel-live.js     live ticks, the live refresh, frozen-price check
      chart-panel-draw.js     indicators, labels, legend, overlay drawing
      session.js            saving settings, login, session countdown (8 h / 06:00 IST)
      sync.js               polling, the lists, live ticks
      toolbar.js            filters, leverage filter, amount -> qty, API keys
      tabs.js               pages, tabs, popouts, stock tabs, accounts
      watchlist.js          the Watchlist page
      boot.js               RAM meter and boot(), which starts the page
                          A new script file goes in JS_FILES and in
                          templates/index.html, in the same place.
    tests/                Python tests, and js/ with the page's JavaScript tests
                          (see "Run the Python tests" / "Run the JavaScript tests")
    requirements.txt      Python libraries the app needs, exact versions (==)
  tools/                  checks for a change (lint, security audit, browser,
                          CPU profile, Rust benchmark): see tools/README.txt
  kitecore/               the Rust core, built into .venv as the `kitecore` module
    Cargo.toml, Cargo.lock, pyproject.toml
    src/*.rs              kitelists, leverage, instruments, candles, brokerage, ...
  launcher/
    KiteChart.sh          installs libraries + builds Rust if needed, then runs the app
    icon.png              launcher icon
  data/
    config.json           your settings and Kite API key / User ID (created on
                          first run; owner-only). The API secret, password and
                          access token are NOT in here: see "Login secrets".
    kitechart.log         errors, warnings and logins; look here if something goes
                          wrong (trimmed to its last 5,000 lines past 2 MB)
    setup.log             what the last setup did
    login-transfer.json   encrypted login copy, once you set a passphrase
  .venv/                  private Python environment (hidden folder)
  wheels/                 libraries + built Rust core, for moving to another PC

Run setup again by hand:   ./launcher/KiteChart.sh --setup
Rebuild Rust by hand:      PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pip install \
                               --force-reinstall --no-deps --no-build-isolation ./kitecore
  (run from this folder; the first rebuild takes about a minute). This, and
  cargo test, leave the compiler's working files in kitecore/target (about
  1 GB): safe to delete any time (rm -rf kitecore/target). The launcher's
  own builds delete them by themselves.

Moving to another PC
  1. On the old PC: API keys -> "Passphrase for a new PC" (8+ characters) ->
     Save. Needed once; later password / key changes are included by themselves.
     (API keys: click Filters, or use the button in the Login box.)
  2. Copy the whole folder, hidden files and wheels/ included, into the home
     folder of the new PC (it can't run from a FAT / exFAT USB stick).
  3. Double-click the launcher there. It makes a new .venv for that PC, from
     wheels/ where possible, then the app asks for the passphrase once.
  wheels/ holds the exact Python libraries and the built Rust core, saved by
  every successful setup. With the same Python version (Debian 13 to Debian 13)
  nothing is downloaded from PyPI or compiled; only Debian's own packages still
  need the internet. Otherwise setup downloads / compiles them (Rust 1.85+).
  Setup failed? The reason is in data/setup.log; opening the app retries it.
  No sudo rights? It asks for the root password instead.

Login secrets (API secret, Zerodha password, access token)
  Kept in the system keyring (KWallet on KDE, else GNOME Keyring), under
  "Kite Chart (kiteownversion)": encrypted on disk, locked while you're logged
  out of the desktop. config.json keeps "" in their place. Any secrets found in
  config.json move into the keyring on the next start.
  The first time, KWallet may ask whether "Python keyring library" may use
  the wallet: allow it (the app waits up to 2 minutes for an answer).
  Setup adds GNOME Keyring when the PC has no keyring at all, then asks you to
  log out and in once, so that your login password unlocks it. (With automatic
  desktop login it asks for its own password instead.)
  No keyring, or it refuses? The secrets stay in config.json (owner-only) as
  before, and data/kitechart.log says so. The Floorplan's config.json box
  shows where they are. To forget them, delete the entries named
  "Kite Chart (kiteownversion)" in KWallet Manager (or Seahorse); Logout in
  the app removes only the access token.
  The keyring doesn't move with a copied folder. If you set a passphrase in the
  API keys box, data/login-transfer.json holds a copy of the API key, API
  secret, User ID and password, encrypted with it (scrypt + AES-256-GCM), for
  the new PC. The passphrase itself isn't saved anywhere: forgotten, set a new
  one on the old PC, or type the details in again on the new one.

Connections to Zerodha
  Every HTTPS / websocket connection checks Zerodha's certificate against the
  system's certificates (/etc/ssl/certs, updated by Debian with the normal
  system updates), so there are no certificates to keep current by hand.
  kiteconnect's live-tick websocket on its own checks no certificate, and
  would hand the access token to anyone posing as ws.kite.trade (on public
  Wi-Fi, say); the app connects it with full checks instead (tls.py).
  Logging in through Zerodha's website (the link in the API keys box, for when
  the Login button's 2FA flow fails) comes back to /callback with a one-time
  code: /callback refuses any login the app didn't start, so no other web page
  can log the app in to a different Zerodha account.

Zerodha's charges (the Brokerage window)
  The rates are in kitecore/src/brokerage.rs, with RATES_CHECKED, the day
  they were last compared with zerodha.com/charges (2026-12-21: all equal).
  Once that is over 6 months old, the Brokerage window and the Floorplan say
  so. Then: compare the rates with that page, change any that differ (and
  the figures in that file's tests), set RATES_CHECKED to today, and run the
  Rust tests. The launcher rebuilds the Rust core on the next start.

Upgrade a Python library: change its version in app/requirements.txt, run
  ./launcher/KiteChart.sh --setup, then run the Python tests below.

Run the Rust tests:        cd kitecore && cargo test
  60 tests: top gainers / losers / most-active ranking and filters, market
  breadth, F&O list, MIS-leverage filter, brokerage + P&L (expected figures
  worked out by hand from Zerodha's rate card), Kite candle parsing, week /
  month resampling, the candle cache, live tick frames, the instrument map,
  symbol search, ETF detection, the Python-matching rounding, and the
  calendar maths (Kite's timestamps, ISO weeks) checked against Python's
  datetime for every day from 1900 to 2100 and 5,000 random timestamps.
  They run the Python-facing functions in an embedded Python, so they need
  libpython3-dev (apt). Run them after any change in kitecore/src, and after
  updating Zerodha's rates in brokerage.rs (see "Zerodha's charges" above).

Run the Python tests:      .venv/bin/python -m unittest discover -s app/tests -v
  136 tests (one of them runs the JavaScript tests below). test_kitedesktop.py:
  config.json loading / repair /
  owner-only saving, the request guard (other websites can't drive the app),
  login status and the session (8 h, or Zerodha's 06:00 IST logout if that
  comes first), API keys + password saving, the whole 2FA login against a
  fake Zerodha (password, code, token saved in the keyring; each failure
  explained), /callback refusing logins the app didn't start
  (one-time code: wrong, replayed, expired), certificate checks (a fake
  ws.kite.trade on this PC gets nothing; tls_probe.py), settings saving (login details can't be changed
  through it), the data routes failing cleanly when logged out, the login
  secrets in the keyring (moving old ones in, never losing one when the
  keyring is missing, locked, refusing or silent), the local chart library
  matching its integrity hash, malformed requests answered with a clear
  error (never a crash) and unexpected ones logged with their traceback,
  failures being logged, a clean log (no Flask banner, no colour codes), and
  the Floorplan seeing every route, Python file and script file.
  test_kite_data.py: everything that fetches market data, against a fake
  Kite: instruments + search, quotes / LTP / circuits and their caches, MIS
  leverage (one basket call, then one by one if it fails), the 1-per-second
  quote pacing, the market sweep and the four lists, candles (paced, cached,
  refreshed with a one-bar overlap,
  monthly charts in two requests within Zerodha's 2000-day limit), the raw HTTP layer, the live-tick hub
  (several windows, a slow one never blocks the rest) and every data route.
  How much of the code the tests run:  .venv/bin/python tools/coverage_report.py
  (89% of lines and branches; the rest is mostly the window itself and the
  Floorplan's drawing).
  test_ticks_vs_kiteconnect.py: the Rust tick parser gives exactly what
  kiteconnect's own parser gives, on 3,000 random frames (uses the kitecore
  installed in .venv, so rebuild it first after changing ticks.rs).
  Safe to run any time: each test uses a temporary config (never
  data/config.json) and an in-memory stand-in keyring (the real one is
  never touched), and all network access is blocked.

Run the JavaScript tests:  node --test app/tests/js/*.test.js
  24 tests of the page's scripts, in Node with a stand-in browser (no
  window, no network, a clock the test sets): indicator maths (SMA, VWAP and
  its bands, volume profile, FVG, order blocks, day volume / change),
  number formats, the 09:15-15:30 IST session, ChartPanel's methods all on
  the class, live ticks (the forming candle, the next bar at the interval
  boundary, nothing outside the session), the frozen-price check, the qty
  badge, the legend and the price-axis titles, the session messages (when
  and why the login ends), and failed requests (a logout
  that didn't go through, a settings save that failed, a saved view the
  chart can't show). They also run as part of the
  Python tests; skipped there if Node.js isn't installed
  (sudo apt install nodejs).

Check against the real Zerodha:  .venv/bin/python app/tests/live_check.py
  Log in in the app first. Read-only (no orders, nothing saved): instruments,
  quotes, circuit limits, leverage, the market sweep, candles, today's
  trades + charges, and 15 s of the live-tick websocket. Best during market
  hours. Run it after upgrading kiteconnect or changing how the app talks to
  Zerodha.

Check the libraries for known security problems: done by itself once a
  month (./tools/audit_reminder.sh, installed 2026-12-21), with a desktop
  notification; ./tools/audit_reminder.sh status shows the last result, and
  .venv/bin/python tools/audit.py runs it by hand.
  Python libraries, Rust crates and the chart library. Last run 2026-12-21:
  nothing new. Two advisories are known and accepted, with the reasons in
  tools/audit.py: both in autobahn 19.11.2 (pinned exactly by kiteconnect),
  and both in its websocket *server*; the app only uses its client. The
  Rust crates have none.

Checking a change: tools/ (see tools/README.txt) has the code checks
  (lint.py, including mypy type checking), test coverage
  (coverage_report.py), a real-browser check of the pages (browser_check.py), a CPU
  profile of a logged-in live run on a fake account (profile.py), and a
  speed + output check of the Rust core (rust_bench.py).

Uses port 5000 on this PC, so only one copy of the app can run at a time.

Licence: MIT (see LICENSE): free to use, change and share, with no warranty.
  The chart library in app/static/vendor/ is TradingView's lightweight-charts,
  under Apache-2.0 (see its LICENSE file there).
