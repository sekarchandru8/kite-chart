# Development

How Kite 2×2 Charts is built, tested and checked. To install and use it, see [README.md](README.md).

## How the lists are built

Everything comes from Kite Connect. (Only the company-size rank after a chart's symbol doesn't: Kite has no market caps, so `market_cap.py` takes them from NSE's daily PRddmmyy.zip, looked for hourly in the background.)

```text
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
```

## Memory: charts on background tabs sleep

The chart library's objects are most of a chart's RAM (about 10 MB each), so only charts in use have them. A tab not opened yet has none, and a tab off screen for 2 minutes (`SLEEP_AFTER_MS`) gives them back: `ChartPanel.sleep()`. A sleeping chart keeps its candles and still takes live ticks and refreshes, so opening its tab draws it at once (`wake()`) without asking Kite. Its zoom is kept; a price axis dragged by hand is fitted again. A chart scrolled back (frozen) doesn't sleep. Anything that touches `this.chart` or a series must first check `_asleep`.

With all six tabs on, on fake data in a 1600x1000 window, this took the window's WebKit process from about 305 MB to 190 MB.

## How Python and Rust split the work

```text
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
```

## Folders and files

```text
Kite Chart.desktop      double-click launcher (calls launcher/KiteChart.sh)
README.md               install and use the app
DEVELOPMENT.md          this file
LICENSE                 MIT licence
docs/images/            the README's pictures (the real app with example settings; made-up trades)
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
    market_cap.py        company-size ranks, from NSE's daily file
    tls.py                certificate checks on every connection to Zerodha
    ticker.py             live ticks (KiteTicker websocket -> the page)
    web.py                Flask: request guard, page files, every /api route
    floorplan.py          the Floorplan tab
    desktop.py            the app window (pywebview)
  templates/            the HTML pages: index.html (main window),
                        floorplan.html, brokerage.html, order.html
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
    tabs.js               pages, tabs, popouts, stock tabs
    watchlist.js          the Watchlist page
    boot.js               RAM meter and boot(), which starts the page
                        A new script file goes in JS_FILES and in
                        templates/index.html, in the same place.
  tests/                Python tests, and js/ with the page's JavaScript tests
                        (see "Run the Python tests" / "Run the JavaScript tests")
  requirements.txt      Python libraries the app needs, exact versions (==)
browser-extension/      Edge / Chrome extension: Buy / Sell open Kite's own order
                        window (background.js sends Kite's internal order event).
                        After a change, raise the version in manifest.json and
                        background.js: running copies then reload themselves
tools/                  checks for a change (lint, security audit, browser,
                        CPU profile, Rust benchmark): see tools/README.txt
kitecore/               the Rust core, built into .venv as the `kitecore` module
  Cargo.toml, Cargo.lock, pyproject.toml
  src/*.rs              kitelists, leverage, instruments, candles, brokerage, ...
launcher/
  files.txt             every file the app needs: the launcher refuses to start when
                        one is missing or empty (a copy cut short). Add new files
                        to it; a test fails until you do
  KiteChart.sh          installs libraries + builds Rust if needed, then runs the app
  update.sh             updates this folder from GitHub (--on: every 5 minutes;
                        the launcher turns it on with --auto)
  icon.png              launcher icon
data/
  config.json           your settings and Kite API key / User ID (created on
                        first run; owner-only). The API secret, password and
                        access token are NOT in here: see "Login secrets".
  kitechart.log         errors, warnings and logins; look here if something goes
                        wrong (trimmed to its last 5,000 lines past 2 MB)
  setup.log             what the last setup did
  update.log            what the automatic updates did
  market-cap.json      NSE's EQ companies by size, from its newest daily file
  login-transfer.json   encrypted login copy, once you set a passphrase
.venv/                  private Python environment (hidden folder)
wheels/                 libraries + built Rust core, for moving to another PC
```

## How Buy / Sell works

```text
chart's Buy / Sell     POST /api/order {symbol, side, qty, price}
web.py                 checks it, opens /order/<one-time token> in the default
                       browser (webbrowser.open)
order.html             carries the order; order-page.js (extension) reads it
background.js          finds the open Kite tab (or opens one) and runs
                       openOrderWindow() inside Kite's page
Kite's page            its own order window opens; the user edits and places it
```

Kite has no link that opens its order window filled in, so `openOrderWindow()` uses the site's internal events, found in its scripts in January 2027:

| Event | Use |
|---|---|
| `orders.order.place` | opens the order window with the values given |
| `orders.order.place.success` | Zerodha accepted the order |
| `orders.order.window_closed` | placed or cancelled: stop listening |
| `addToMarketwatch` | adds the stock to the list open on the left |

They are not an official API. If Kite renames one, the window stops opening and the page says so; look for the new name in Kite's scripts.

- **The app never places an order**, and the extension never presses Kite's button.
- The token works once, for 60 seconds, so another website can't open an order through the app.
- Edge and Chrome keep running the extension copy they loaded. The page sends the version on disk, and an older copy reloads itself. So raise the version in both `manifest.json` and `background.js` with every change (a test checks they match).
- Without the extension, the page offers Kite's documented [basket page](https://kite.trade/docs/connect/v3/basket/). Zerodha returns from it to `/callback` without our login state; that is answered with a note, never used as a login.

## Setup and the Rust core

`launcher/KiteChart.sh` runs setup when it is needed: on a new PC, in a new folder, or after a change to `app/requirements.txt` or the Rust sources. To run it by hand:

```bash
./launcher/KiteChart.sh --setup      # set up, then open the app
./launcher/KiteChart.sh --install    # set up only
./launcher/KiteChart.sh --check      # only check that no app file is missing or empty
```

A successful setup saves the exact Python libraries and the built Rust core in `wheels/`. With the same Python version, a copied folder then needs nothing from PyPI and no compiler, only Debian's own packages. Otherwise setup downloads and compiles them (Rust 1.85 or newer). The output is kept in `data/setup.log`.

To rebuild only the Rust core, from the project folder:

```bash
PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pip install --force-reinstall --no-deps --no-build-isolation ./kitecore
```

This, and `cargo test`, leave about 1 GB of compiler files in `kitecore/target`. They are safe to delete any time; the launcher's own builds delete them by themselves.

To upgrade a Python library, change its version in `app/requirements.txt`, run setup, then run the Python tests.

## Login secrets

Kept in the system keyring (KWallet on KDE, else GNOME Keyring), under "Kite Chart (kiteownversion)": encrypted on disk, locked while you're logged out of the desktop. config.json keeps "" in their place. Any secrets found in config.json move into the keyring on the next start. The first time, KWallet may ask whether "Python keyring library" may use the wallet: allow it (the app waits up to 2 minutes for an answer). Setup adds GNOME Keyring when the PC has no keyring at all, then asks you to log out and in once, so that your login password unlocks it. (With automatic desktop login it asks for its own password instead.) No keyring, or it refuses? The secrets stay in config.json (owner-only), and data/kitechart.log says so. The Floorplan's config.json box shows where they are. To forget them, delete the entries named "Kite Chart (kiteownversion)" in KWallet Manager (or Seahorse); Logout in the app removes only the access token. The keyring doesn't move with a copied folder. If you set a passphrase in the API keys box, data/login-transfer.json holds a copy of the API key, API secret, User ID and password, encrypted with it (scrypt + AES-256-GCM), for the new PC. The passphrase itself isn't saved anywhere: forgotten, set a new one on the old PC, or type the details in again on the new one.

## Connections to Zerodha

Every HTTPS / websocket connection checks Zerodha's certificate against the system's certificates (/etc/ssl/certs, updated by Debian with the normal system updates), so there are no certificates to keep current by hand. kiteconnect's live-tick websocket on its own checks no certificate, and would hand the access token to anyone posing as ws.kite.trade (on public Wi-Fi, say); the app connects it with full checks instead (tls.py). Logging in through Zerodha's website (the link in the API keys box, for when the Login button's 2FA flow fails) comes back to /callback with a one-time code: /callback refuses any login the app didn't start, so no other web page can log the app in to a different Zerodha account.

## Zerodha's charges

The rates are in kitecore/src/brokerage.rs, with RATES_CHECKED, the day they were last compared with zerodha.com/charges (2026-12-21: all equal). Once that is over 6 months old, the Brokerage window and the Floorplan say so. Then: compare the rates with that page, change any that differ (and the figures in that file's tests), set RATES_CHECKED to today, and run the Rust tests. The launcher rebuilds the Rust core on the next start.

## Tests

### Rust

```bash
cd kitecore && cargo test
```

61 tests: top gainers / losers / most-active ranking and filters, market breadth, F&O list, MIS-leverage filter, brokerage + P&L (expected figures worked out by hand from Zerodha's rate card), Kite candle parsing, week / month resampling, the candle cache, live tick frames, the instrument map, symbol search, ETF detection, the Python-matching rounding, and the calendar maths (Kite's timestamps, ISO weeks) checked against Python's datetime for every day from 1900 to 2100 and 5,000 random timestamps. They run the Python-facing functions in an embedded Python, so they need libpython3-dev (apt). Run them after any change in kitecore/src, and after updating Zerodha's rates in brokerage.rs (see "Zerodha's charges" above).

### Python

```bash
.venv/bin/python -m unittest discover -s app/tests -v
```

154 tests (one of them runs the JavaScript tests below).

**`test_kitedesktop.py`**: config.json loading / repair / owner-only saving, the request guard (other websites can't drive the app), login status and the session (8 h, or Zerodha's 06:00 IST logout if that comes first), API keys + password saving, the whole 2FA login against a fake Zerodha (password, code, token saved in the keyring; each failure explained), /callback refusing logins the app didn't start (one-time code: wrong, replayed, expired), the Buy / Sell order page (what is handed to the browser, one-time link, bad orders refused), certificate checks (a fake ws.kite.trade on this PC gets nothing; tls_probe.py), settings saving (login details can't be changed through it), the data routes failing cleanly when logged out, the login secrets in the keyring (moving old ones in, never losing one when the keyring is missing, locked, refusing or silent), the local chart library matching its integrity hash, malformed requests answered with a clear error (never a crash) and unexpected ones logged with their traceback, failures being logged, a clean log (no Flask banner, no colour codes), and the Floorplan seeing every route, Python file and script file.

**`test_kite_data.py`**: everything that fetches market data, against a fake Kite: instruments + search, quotes / LTP / circuits and their caches, MIS leverage (one basket call, then one by one if it fails), the 1-per-second quote pacing, the market sweep and the four lists, candles (paced, cached, refreshed with a one-bar overlap, monthly charts in two requests within Zerodha's 2000-day limit), the raw HTTP layer, the company-size ranks from NSE's file, the live-tick hub (several windows, a slow one never blocks the rest) and every data route.

How much of the code the tests run: `.venv/bin/python tools/coverage_report.py` (90% of lines and branches; the rest is mostly the window itself and the Floorplan's drawing).

**`test_update.py`**: the automatic updates, with a stand-in GitHub and systemd in a temporary folder: turned on when the app opens, again after moving the folder, staying off after --off, and updating a copy whose file permissions changed on a USB stick, but never over a changed file.

**`test_ticks_vs_kiteconnect.py`**: the Rust tick parser gives exactly what kiteconnect's own parser gives, on 3,000 random frames (uses the kitecore installed in .venv, so rebuild it first after changing ticks.rs).

Safe to run any time: each test uses a temporary config (never data/config.json) and an in-memory stand-in keyring (the real one is never touched), and all network access is blocked.

Two tests can fail in the first minute after 06:00 IST, when Zerodha ends every login. Run them again a minute later.

### JavaScript

```bash
node --test app/tests/js/*.test.js
```

40 tests of the page's scripts, in Node with a stand-in browser (no window, no network, a clock the test sets): indicator maths (SMA, VWAP and its bands, volume profile, FVG, order blocks, day volume / change), number formats, the 09:15-15:30 IST session, ChartPanel's methods all on the class, live ticks (the forming candle, the next bar at the interval boundary, nothing outside the session), the frozen-price check, the view (zooming stays live, scrolling the newest candle off screen freezes, the price axis re-fits), charts asleep on background tabs (live ticks kept, redrawn when woken), the qty badge, Buy / Sell, the legend and the price-axis titles, the session messages (when and why the login ends), and failed requests (a logout that didn't go through, a settings save that failed, a saved view the chart can't show). `extension.test.js` runs the browser extension's background.js against a stand-in for Kite's page: what it sends to the order window, a placed order joining the watchlist and a cancelled one not, requests from other sites ignored, and an old copy reloading itself. They also run as part of the Python tests; skipped there if Node.js isn't installed (sudo apt install nodejs).

### Against the real Zerodha

```bash
.venv/bin/python app/tests/live_check.py
```

Log in in the app first. Read-only (no orders, nothing saved): instruments, quotes, circuit limits, leverage, the market sweep, candles, today's trades + charges, and 15 s of the live-tick websocket. Best during market hours. Run it after upgrading kiteconnect or changing how the app talks to Zerodha.

## Checking a change

`tools/` has the code checks (`lint.py`, including mypy type checking), test coverage (`coverage_report.py`), a real-browser check of the pages (`browser_check.py`), a CPU profile of a logged-in live run on a fake account (`profile.py`), and a speed and output check of the Rust core (`rust_bench.py`). See [tools/README.txt](tools/README.txt).

### Known security problems in the libraries

`.venv/bin/python tools/audit.py` checks the Python libraries, the Rust crates and the chart library. `./tools/audit_reminder.sh install` runs it once a month with a desktop notification, and `./tools/audit_reminder.sh status` shows the last result.

Last run 2026-12-21: nothing new. Two advisories are known and accepted, with the reasons in tools/audit.py: both in autobahn 19.11.2 (pinned exactly by kiteconnect), and both in its websocket *server*; the app only uses its client. The Rust crates have none.
