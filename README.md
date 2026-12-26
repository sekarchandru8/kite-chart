# Kite 2×2 Charts

A desktop app for Debian Linux that shows live 2×2 pages of stock charts from **Zerodha Kite**: top gainers, top losers, most active stocks and your own picks, with indicators and ready-worked intraday quantities. Built with Python and Rust.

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

- Debian 13 with a desktop, and an internet connection
- A Zerodha account
- The **Connect** plan of [Kite Connect](https://developers.kite.trade): ₹500 per month (price checked December 2026). The free Personal plan has no live prices or past candles.

## Install

1. Download the app into your home folder:

   ```bash
   sudo apt install git
   git clone https://github.com/sekarchandru8/kite-chart.git
   ```

2. Open the `kite-chart` folder and double-click **Kite Chart.desktop**. If your desktop asks whether to trust or run it, say yes. From a terminal you can use this instead:

   ```bash
   cd kite-chart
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

### Tabs

| Tab | What it shows |
|---|---|
| **Floorplan** | A map of the app's connections: green works, red is broken |
| **Top Gainers** | The 4 biggest % gainers against the previous close |
| **Top Losers** | The 4 biggest % losers against the previous close |
| **Active Stock Gainers** | The 4 biggest % gainers among the most active stocks |
| **Active Stock Losers** | The 4 biggest % losers among the most active stocks |
| **Static** | Your own symbols, picked with the search box |
| **Watchlist** | Your saved stocks, one chart at a time |

Click **⧉** on a tab to open it in its own window. **Tabs ▾** hides or shows tabs.

### Top bar

- **Always shown:** Zerodha Brokerage, Default TF (the timeframe of every chart), Login / Logout and Amount ₹. The Static tab adds the symbol search.
- **Filters ▾** shows the rest: Universe, Min / Max ₹, Min Vol, Refresh, Leverage, Threshold, Refresh page, the RAM meter and API keys.

The filters are hidden each time the app starts, but **their saved values still apply**. A stock without MIS leverage is always skipped in the four lists.

Before 09:15 and on holidays, the lists show the last trading session.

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
