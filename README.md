# Kite 2×2 Charts

A desktop app for Debian Linux that shows live 2×2 pages of stock charts from **Zerodha Kite**: top gainers, top losers, most active stocks and your own picks, with indicators and ready-worked intraday quantities. Built with Python and Rust.

![Kite 2×2 Charts: the Top Gainers page with four live charts](docs/images/top-gainers.png)

*The chart pictures show the real app after the market closed on 1 January 2027. The Amount and watchlist are examples, some lists had price and leverage filters set, and the trades in the Brokerage picture are made up. The stocks are simply what the lists held that day, not recommendations.*

**Contents:** [What you need](#what-you-need) · [Install](#install) · [Connect it to Zerodha](#connect-it-to-zerodha) · [Using the app](#using-the-app) · [Buying and selling](#buying-and-selling) · [Updating](#updating) · [Moving to another PC](#moving-to-another-pc) · [Your login details](#your-login-details) · [Troubleshooting](#troubleshooting)

> [!IMPORTANT]
> **This app only works on Debian Linux (Debian 13).** Windows, macOS and other Linux distributions are not supported.

> [!IMPORTANT]
> **A paid Kite Connect API subscription from Zerodha (₹500 per month) is required.** The app doesn't work without it.

> [!NOTE]
> Unofficial: this app is not made, endorsed or supported by Zerodha. "Zerodha" and "Kite" are Zerodha's names. The app places no orders itself (Buy and Sell only open Kite's order window, where you place it) and is not financial advice. Check prices, quantities and charges in Kite before you trade.

## Features

- **Four live charts per page**, updated tick by tick over Kite's websocket
- **Top Gainers and Top Losers**, plus the biggest movers among the **most active** stocks
- **All NSE equities or only F&O stocks**, filtered by price, volume and MIS leverage
- **Indicators:** SMA, VWAP with bands, volume, volume profile, fair value gaps and order blocks
- **Timeframes** from 1 minute to 1 month
- **Quantity on every chart:** what your amount buys with the stock's MIS leverage
- **Buy and Sell on every chart:** open Kite's own order window in your browser, filled in for you to check and place
- **Company-size rank after every symbol**, by market cap among NSE's EQ stocks
- **Watchlist**, your own symbols, and tabs that open in separate windows
- **Zerodha Brokerage window:** today's P&L after all charges
- **Login secrets in the system keyring**, not in a plain file

## What you need

- **Debian 13** with a desktop (no other operating system is supported), and an internet connection
- A Zerodha account
- For the Buy and Sell buttons only: Microsoft Edge or Google Chrome, as your default browser
- The **Connect** plan of [Kite Connect](https://developers.kite.trade): ₹500 per month (price checked December 2026). The free Personal plan has no live prices or past candles.

## Install

1. Download the app into your home folder:

   ```bash
   sudo apt update
   sudo apt install git
   git clone https://github.com/sekarchandru8/kite-chart-linux.git
   ```

2. Open the `kite-chart-linux` folder and double-click **Kite Chart.desktop**. If your desktop asks whether to trust or run it, say yes. From a terminal you can use this instead:

   ```bash
   cd kite-chart-linux
   ./launcher/KiteChart.sh
   ```

The first start opens a terminal window, asks for your password if system packages are missing, and installs everything the app needs. It ends like this, and then the app opens:

```text
=== Kite Chart — setup ===
>> Creating Python environment in /home/you/kite-chart-linux/.venv
>> Installing Python libraries
>> Building the Rust core (kitecore) — takes a minute or two
>> Checking that everything loads
>> Saving the libraries in ./wheels, for moving to another PC
=== Setup complete ===
```

This takes about 3 minutes on a new PC, longer on a slow connection.

If your PC had no keyring for storing passwords, setup installs one and says so at the end. In that case, press Enter, **log out of the desktop and back in once**, then double-click **Kite Chart.desktop** again.

After that, double-clicking opens the app directly.

The app has to be on a normal Linux drive. It can't run from a FAT or exFAT USB stick.

## Connect it to Zerodha

You do steps 1 to 3 only once.

**1. Create your Kite Connect app.** Sign up at [developers.kite.trade](https://developers.kite.trade) and create an app on the **Connect** plan. Enter your Zerodha User ID and exactly this redirect URL:

```
http://127.0.0.1:5000/callback
```

Zerodha then shows you an **API key** and an **API secret**.

**2. Open Kite Chart.** Until your keys are saved, the top bar says **no keys**. Click **API keys**.

![The top bar before setup: "no keys", with the API keys button beside it](docs/images/bar-no-keys.png)

**3. Enter your details and click Save.** Fill in the API key, the API secret, your Zerodha User ID and your Zerodha password. Leave **Passphrase for a new PC** empty unless you are [moving to another PC](#moving-to-another-pc).

![The API keys window](docs/images/api-keys.png)

**4. Log in.** The status is now **logged out**. Click **Login**.

![The top bar when logged out](docs/images/bar-logged-out.png)

**5. Type your code and click Log in.** The window says which code Zerodha wants: the app code from the Kite mobile app, or the 6-digit code from your authenticator app.

![The login window, asking for the 2FA or app code](docs/images/login.png)

**6. You are connected.** The status changes to **live**, with the time left in this login beside it, and the charts fill in.

![The top bar when logged in: "live" and the time left](docs/images/bar-live.png)

A login lasts 8 hours, or until 06:00 IST, when Zerodha ends every login. Next time you only need steps 4 and 5.

If the **Login** button doesn't work, open **API keys** and use **Log in on Zerodha's website** instead.

## Using the app

### Your first few minutes

1. Click **Login** and type your code. The status beside it changes to **live**.
2. Type the money you want to use in **Amount ₹**. Every chart then shows a **Qty**.
3. Open **Top Gainers**. The four charts fill by themselves and follow the market.
4. Choose a timeframe for all charts in **Default TF**, or for one chart in its own menu.
5. Click **Filters ▾** to set the price range, volume and leverage you want.
6. To follow a stock of your own, add it in **Watchlist**, or search for it in **Static**.

### Reading a chart

![One chart, with its stock, leverage, quantity, open price and percentage lines](docs/images/chart.png)

| On the chart | What it means |
|---|---|
| **AFFLE** | The stock's symbol. Double-click it to copy it. |
| **-323/2473** (right after the symbol, as in AFFLE-323/2473) | The company's size: its rank by market value (market cap) among NSE's normally traded (EQ) companies, 1 being the biggest. Updated from NSE's daily file. Blank for anything else, such as an ETF, an SME stock or a delivery-only (BE/BZ) stock. It is never copied with the symbol. |
| **5.00x** | The stock's intraday (MIS) leverage |
| **5m** | This chart's timeframe, from 1 minute to 1 month |
| **Qty 29** | How many shares your amount buys or shorts intraday: amount × leverage ÷ price, minus the Threshold. It uses Kite's latest price, which after the market closes can differ slightly from the last candle. |
| **Buy / Sell** | Opens Kite's own order window in your web browser, filled in. See [Buying and selling](#buying-and-selling). |
| **⏱ closed** | The market is closed. While it is open, this counts down to the end of the current candle. |
| **Vol 3.14M +8.71%** | Volume so far today, and the change from the previous close |
| **OPEN** | Today's opening price (yellow dashed line). Before today's is set (about 09:08) and on holidays, the last session's. |
| **+10% / -10% / +20% / -20%** | That far above or below the opening price (thin red lines, when in view), with the price on the right axis |
| **Lower circuit / Upper circuit: no price move since …** | The price has been stuck at that limit for 15 minutes or more. A stock stuck at any other price says **No price move since …** |
| **● frozen** | You scrolled this chart back until its newest candle went off screen, so it stopped following the live price. Click **⟳**, or scroll forward again, to return to live. Zooming with the newest candle in view keeps the chart live, and a live chart re-fits its price axis by itself if the price runs off the top or bottom. |

Click **▾** beside the volume at the top left to list every indicator's value. Here the chart has also been scrolled back, so it says **● frozen**:

![A scrolled-back chart: "frozen", with the list of indicator values open](docs/images/chart-frozen.png)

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

#### Buying and selling

![A chart with Buy and Sell under its Qty](docs/images/buy-sell.png)

Type your **Amount ₹** first, so the chart shows a **Qty**. Then click **Buy** or **Sell** under it. Kite's own order window opens in the Kite tab of your web browser, with the stock, the Qty, **Intraday (MIS)** and a limit at the latest price filled in. Change anything you like there. **Sell** without holding the stock is a short.

**Nothing is bought or sold until you press Buy or Sell in Kite's window.** Close it and no order is placed.

When you place the order, the stock is added to the watchlist on the left of Kite's website, in the list that is open there. If you cancel, it isn't.

Set it up once, in Edge or Chrome:

1. Open `edge://extensions` (in Chrome, `chrome://extensions`) and turn on **Developer mode**.
2. Click **Load unpacked** and choose the `browser-extension` folder inside the Kite Chart folder.

After an update of Kite Chart the extension updates itself: if the page says so, click Buy or Sell once more. To do it by hand, click **Reload ⟳** on it in `edge://extensions`.

The extension can only act on kite.zerodha.com and on Kite Chart's own order link. It uses the way Kite's website works today, not an official Zerodha feature, so a change to that website can stop it. The link then offers Zerodha's basket page instead. If Kite asks you to log in, do that and click Buy or Sell again.

The order goes to whichever account is logged in to Kite in the browser. Its user ID is at the top right of Kite.

#### What each indicator looks like

| | |
|---|---|
| **SMA**: five moving averages<br>![SMA](docs/images/ind-sma.png) | **VOL**: volume of each candle<br>![Volume](docs/images/ind-vol.png) |
| **VP**: volume at each price; the yellow line is the most traded price<br>![Volume profile](docs/images/ind-vp.png) | **VWAP**: the average price, with a band above and below<br>![VWAP](docs/images/ind-vwap.png) |
| **FVG**: green gaps are bullish, red gaps bearish<br>![Fair value gaps](docs/images/ind-fvg.png) | **OB**: blue blocks are bullish, orange blocks bearish<br>![Order blocks](docs/images/ind-ob.png) |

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

Click **⧉** on a tab to open it in its own window.

**Top Losers**

![The Top Losers page](docs/images/top-losers.png)

**Active Stock Gainers**

![The Active Stock Gainers page](docs/images/active-gainers.png)

**Active Stock Losers**

![The Active Stock Losers page](docs/images/active-losers.png)

**Static**: type part of a symbol or company name and pick it from the list. It goes into the chart chosen beside the box.

![The Static page, searching for a symbol](docs/images/static.png)

**One stock, four timeframes**: click **⊞** on any chart to open that stock in its own tab with 1m, 5m, 15m and 1D charts. Click **✕** on the tab to close it. In a page opened in its own window, **⊞** opens the stock in another new window.

![A stock in its own tab with four timeframes](docs/images/stock-tab.png)

**Floorplan**: checks every part of the app and its connection to Zerodha. Click **↻ Re-check** to run the checks again. Look here first if something doesn't work.

![The Floorplan page with every connection working](docs/images/floorplan.png)

**Tabs ▾** hides or shows tabs:

![The Tabs menu](docs/images/menu-tabs.png)

On a PC with little memory, hide the tabs you don't use: a hidden tab loads no charts. Charts on tabs you haven't looked at for 2 minutes also give most of their memory back, and are drawn again when you open the tab.

Before 09:15 and on holidays, the lists show the last trading session.

### Filters

![The top bar with Filters open](docs/images/filters.png)

The top bar normally shows only Zerodha Brokerage, **⟳ Refresh page** (reloads every chart on the page), the RAM meter, Default TF, **API keys** (your Zerodha details, and the passphrase for a new PC), Login / Logout and Amount ₹. Click **Filters ▾** for the rest:

| Setting | What it does |
|---|---|
| **Universe** | Ranks all NSE equities, or only F&O stocks |
| **Top 100** | Ticked: the 100 biggest companies (rank 1–100 after the symbol) can appear in the lists. Unticked: they are left out, and the remaining stocks take their places. The Static and Watchlist tabs always show what you picked |
| **Min ₹ / Max ₹** | Only lists stocks in this price range |
| **Min Vol** | The lowest day volume for Top Gainers and Top Losers |
| **Refresh** | How often the lists are updated, in seconds |
| **auto** | Applies a change at once. Without it, click **Apply**. |
| **Leverage** | Only shows stocks with at least (≥) or at most (≤) this MIS leverage |
| **Threshold** | Shares taken off every Qty, as a safety margin |

The filters are hidden each time the app starts, but **their saved values still apply**. A stock without MIS leverage is always skipped in the four lists.

### Watchlist

![The Watchlist page: one large chart and the saved stocks](docs/images/watchlist.png)

Type a symbol in **Add symbol** to save it. Click a stock in the list to chart it, or **✕** to remove it. Last price, change and volume keep updating.

### Zerodha Brokerage

This button opens a window with today's profit or loss after Zerodha's charges, worked out from your trades of the day. Hold the mouse over a charge to see what it is made of. (These trades are made up.)

![The Zerodha Brokerage window with example trades](docs/images/brokerage.png)

## Updating

Kite Chart updates itself from GitHub. There is nothing to turn on: opening the app does it, also after you move the folder or copy it to another PC.

It checks GitHub every 5 minutes while you are logged in to the desktop. An update installs while Kite Chart is closed, and a notification says so. If the app is open, the update waits until you close it. If the update needs it, setup runs by itself the next time you open Kite Chart. Your settings and login stay as they are, and a file you changed yourself is never overwritten.

| Command | What it does |
|---|---|
| `./launcher/update.sh` | Check now |
| `./launcher/update.sh --status` | Is it on, and what it did last |
| `./launcher/update.sh --off` | Turn it off; it stays off until you turn it on |
| `./launcher/update.sh --on` | Turn it on again |

Run these in a terminal, in the Kite Chart folder. With several copies on one PC, the one you opened last is kept up to date. A folder from GitHub's **Download ZIP** can't update itself: install with `git clone` as above, or copy a folder that was.

## Moving to another PC

1. On the old PC, open **API keys**, choose a **Passphrase for a new PC** (at least 8 characters) and click **Save**.
2. Copy the whole folder, hidden files included, into the home folder of the new PC. With a USB drive, click **Eject** and wait until it says it is safe before unplugging, on both PCs.
3. Double-click **Kite Chart.desktop** there and type the passphrase when asked.

   ![The window that asks for the passphrase on the new PC](docs/images/restore.png)

The copied `wheels` folder saves downloading and compiling the libraries again when both PCs have the same Python version.

The Buy and Sell buttons need their browser extension on the new PC too: see [Buying and selling](#buying-and-selling).

## Your login details

- The API secret, Zerodha password and access token are kept in the **system keyring** (KWallet or GNOME Keyring). Setup installs GNOME Keyring if there is none, then asks you to log out and in once.
- The API key, User ID and your settings are in `data/config.json`, readable only by your user account.
- If no keyring can be used, the secrets stay in `data/config.json`, readable only by your user account.
- The copy for a new PC is encrypted with your passphrase, which isn't saved anywhere.
- Every connection to Zerodha checks its certificate.
- The browser extension never gets your login details. It is given only the order you clicked (stock, Buy or Sell, Qty, price).
- The company-size ranks come from NSE's public website. Nothing about you or your stocks is sent there.
- Git ignores the `data` folder, so it isn't sent to GitHub. **Never publish or share it**, or a copy of the whole folder, which includes it.

## Troubleshooting

| Problem | What to do |
|---|---|
| Setup fails | Open the app again to retry. The reason is in `data/setup.log`. |
| "This user can't use sudo" | Type the root password when asked. |
| "This copy of Kite Chart is damaged" | Some files arrived missing or empty, usually because a USB drive was unplugged too early. Copy the whole folder again from the old PC. Your settings and login on the old PC aren't affected. |
| "Kite Chart is already running" | Close the other window. The app uses port 5000, so only one copy can run. |
| The status says **no keys** | Click **API keys** and save your details. See [Connect it to Zerodha](#connect-it-to-zerodha). |
| The app code doesn't arrive, or Login fails | Check the User ID and password in **API keys**, or use **Log in on Zerodha's website** there. |
| The lists are empty | Log in first, then check the values under **Filters ▾**. |
| Buy or Sell says to type your Amount, or that there is no Qty yet | Type your **Amount ₹**. The stock also needs a price and MIS leverage, so log in first. |
| Buy or Sell shows setup steps instead of Kite's order window | Add the extension, or click **Reload ⟳** on it in `edge://extensions`. See [Buying and selling](#buying-and-selling). It has to be in the browser (and browser profile) that opens links. |
| "Kite's order window didn't open" | Zerodha may have changed its website. Use the basket page offered there, or order in Kite, until Kite Chart is updated. |
| A placed order's stock isn't in Kite's watchlist | Look in the list that was open on the left when you placed it. Kite Chart's own **Watchlist** tab is a separate list. Refresh the Kite tab after reloading the extension. |
| Something else | Look at the **Floorplan** tab and `data/kitechart.log`. |

## For developers

[DEVELOPMENT.md](DEVELOPMENT.md) covers how the app is built, the files, the tests and the checking tools.

## Licence

[MIT](LICENSE): free to use, change and share, with no warranty. The chart library is TradingView's [lightweight-charts](https://github.com/tradingview/lightweight-charts), under Apache-2.0.
