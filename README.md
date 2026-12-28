# Kite 2×2 Charts

A desktop app for Debian Linux that shows live 2×2 pages of stock charts from **Zerodha Kite**: top gainers, top losers, most active stocks and your own picks, with indicators and ready-worked intraday quantities. Built with Python and Rust.

![Kite 2×2 Charts: the Top Gainers page with four live charts](docs/images/top-gainers.png)

*The pictures on this page use a made-up demo market: the DEMO stocks, prices and quantities aren't real.*

> [!IMPORTANT]
> **This app only works on Debian Linux (Debian 13).** Windows, macOS and other Linux distributions are not supported.

> [!IMPORTANT]
> **A paid Kite Connect API subscription from Zerodha (₹500 per month) is required.** The app doesn't work without it.

> [!NOTE]
> Unofficial: this app is not made, endorsed or supported by Zerodha. "Zerodha" and "Kite" are Zerodha's names. The app places no orders and is not financial advice. Check prices, quantities and charges in Kite before you trade.

## Features

- **Four live charts per page**, updated tick by tick over Kite's websocket
- **Top Gainers and Top Losers**, plus the biggest movers among the **most active** stocks
- **All NSE equities or only F&O stocks**, filtered by price, volume and MIS leverage
- **Indicators:** SMA, VWAP with bands, volume, volume profile, fair value gaps and order blocks
- **Timeframes** from 1 minute to 1 month
- **Quantity on every chart:** what your amount buys with the stock's MIS leverage
- **Watchlist**, your own symbols, and tabs that open in separate windows
- **Zerodha Brokerage window:** today's P&L after all charges
- **Login secrets in the system keyring**, not in a plain file

## What you need

- **Debian 13** with a desktop (no other operating system is supported), and an internet connection
- A Zerodha account
- The **Connect** plan of [Kite Connect](https://developers.kite.trade): ₹500 per month (price checked December 2026). The free Personal plan has no live prices or past candles.

## Install

1. Download the app into your home folder:

   ```bash
   sudo apt install git
   git clone https://github.com/sekarchandru8/kite-chart-linux.git
   ```

2. Open the `kite-chart-linux` folder and double-click **Kite Chart.desktop**. If your desktop asks whether to trust or run it, say yes. From a terminal you can use this instead:

   ```bash
   cd kite-chart-linux
   ./launcher/KiteChart.sh
   ```

The first start opens a terminal window, asks for your password and installs everything the app needs. This includes building the Rust part, which takes a minute or two. After that, double-clicking opens the app directly.

The app has to be on a normal Linux drive. It can't run from a FAT or exFAT USB stick.

## Connect it to Zerodha

1. Sign up at [developers.kite.trade](https://developers.kite.trade) and create an app on the Connect plan with this redirect URL:

   ```
   http://127.0.0.1:5000/callback
   ```

2. In Kite Chart, click **API keys**. Enter the API key, the API secret, your Zerodha User ID and your password, then click **Save**.
3. Click **Login** and type your 2FA / app code.

A login lasts 8 hours, or until 06:00 IST, when Zerodha ends every login.

## Using the app

### Your first few minutes

1. Click **Login** and type your code. The status beside it changes to **live**.
2. Type the money you want to use in **Amount ₹**. Every chart then shows a **Qty**.
3. Open **Top Gainers**. The four charts fill by themselves and follow the market.
4. Choose a timeframe for all charts in **Default TF**, or for one chart in its own menu.
5. Click **Filters ▾** to set the price range, volume and leverage you want.
6. To follow a stock of your own, add it in **Watchlist**, or search for it in **Static**.

### Reading a chart

The picture at the top of this page shows four of these.

| On the chart | What it means |
|---|---|
| **DEMO150** | The stock's symbol. Double-click it to copy it. |
| **5.00x** | The stock's intraday (MIS) leverage |
| **5m** | This chart's timeframe, from 1 minute to 1 month |
| **Qty 122** | How many shares your amount buys or shorts intraday: amount × leverage ÷ price, minus the Threshold |
| **⏱ 2:40** | Time left until the current candle closes |
| **Vol 2.61M +5.92%** | Volume so far today, and the change from the previous close |
| **OPEN** | Today's opening price (yellow dashed line). Before today's is set (about 09:08) and on holidays, the last session's. |
| **+10% / -10% / +19.75% / -19.75%** | That far above or below the opening price (thin red lines, when in view), with the price on the right axis |
| **Lower circuit / Upper circuit: no price move since …** | The price has been stuck at that limit for 15 minutes or more. A stock stuck at any other price says **No price move since …** |
| **● frozen** | You moved or zoomed this chart, so it stopped following the live candle. Click **⟳** to return to live. |

The buttons along the top of each chart:

| Button | What it does |
|---|---|
| **SMA** | Moving averages of 10, 20, 50, 100 and 200 candles |
| **VOL** | Volume bars |
| **VP** | Volume profile: how much was traded at each price |
| **VWAP** | Volume-weighted average price, with its upper (UB) and lower (LB) bands |
| **FVG** | Fair value gaps |
| **OB** | Order blocks |
| **⊞** | Opens the stock in its own tab, with 1m, 5m, 15m and 1D charts |
| **＋ / －** | Zooms in or out |
| **⟳** | Refreshes the chart and returns to the live candle |

### Tabs

| Tab | What it shows |
|---|---|
| **Floorplan** | A map of the app's connections: green works, red is broken |
| **Top Gainers** | The 4 biggest % gainers against the previous close |
| **Top Losers** | The 4 biggest % losers against the previous close |
| **Active Stock Gainers** | The 4 biggest % gainers among the most active stocks |
| **Active Stock Losers** | The 4 biggest % losers among the most active stocks |
| **Static** | Up to 4 symbols of your own. Search for one, choose Chart 1 to 4, then click **Search**. |
| **Watchlist** | Your saved stocks, one chart at a time |

Click **⧉** on a tab to open it in its own window. **Tabs ▾** hides or shows tabs. **Accounts ▾** opens Kite in Microsoft Edge (or Firefox, if Edge isn't installed), with up to three Zerodha accounts signed in side by side.

Before 09:15 and on holidays, the lists show the last trading session.

### Filters

![The top bar with Filters open](docs/images/filters.png)

The top bar normally shows only Zerodha Brokerage, the RAM meter, Default TF, **API keys** (your Zerodha details, and the passphrase for a new PC), Login / Logout and Amount ₹. Click **Filters ▾** for the rest:

| Setting | What it does |
|---|---|
| **Universe** | Ranks all NSE equities, or only F&O stocks |
| **Min ₹ / Max ₹** | Only lists stocks in this price range |
| **Min Vol** | The lowest day volume for Top Gainers and Top Losers |
| **Refresh** | How often the lists are updated, in seconds |
| **auto** | Applies a change at once. Without it, click **Apply**. |
| **Leverage** | Only shows stocks with at least (≥) or at most (≤) this MIS leverage |
| **Threshold** | Shares taken off every Qty, as a safety margin |
| **⟳ Refresh page** | Reloads every chart on the page |

The filters are hidden each time the app starts, but **their saved values still apply**. A stock without MIS leverage is always skipped in the four lists.

### Watchlist

![The Watchlist page: one large chart and the saved stocks](docs/images/watchlist.png)

Type a symbol in **Add symbol** to save it. Click a stock in the list to chart it, or **✕** to remove it. Last price, change and volume keep updating.

### Zerodha Brokerage

This button opens a window with today's profit or loss after Zerodha's charges, worked out from your trades of the day.

## Moving to another PC

1. On the old PC, open **API keys**, choose a **Passphrase for a new PC** (at least 8 characters) and click **Save**.
2. Copy the whole folder, hidden files included, into the home folder of the new PC.
3. Double-click **Kite Chart.desktop** there and type the passphrase when asked.

The copied `wheels` folder saves downloading and compiling the libraries again when both PCs have the same Python version.

## Your login details

- The API secret, Zerodha password and access token are kept in the **system keyring** (KWallet or GNOME Keyring). Setup installs GNOME Keyring if there is none, then asks you to log out and in once.
- If no keyring can be used, they stay in `data/config.json`, readable only by your user account.
- The copy for a new PC is encrypted with your passphrase, which isn't saved anywhere.
- Every connection to Zerodha checks its certificate.
- Git ignores the `data` folder. **Never publish or share it.**

## Troubleshooting

| Problem | What to do |
|---|---|
| Setup fails | Open the app again to retry. The reason is in `data/setup.log`. |
| "This user can't use sudo" | Type the root password when asked. |
| "Kite Chart is already running" | Close the other window. The app uses port 5000, so only one copy can run. |
| The lists are empty | Log in first, then check the values under **Filters ▾**. |
| Something else | Look at the **Floorplan** tab and `data/kitechart.log`. |

## For developers

[DEVELOPMENT.md](DEVELOPMENT.md) covers how the app is built, the files, the tests and the checking tools.

## Licence

[MIT](LICENSE): free to use, change and share, with no warranty. The chart library is TradingView's [lightweight-charts](https://github.com/tradingview/lightweight-charts), under Apache-2.0.
