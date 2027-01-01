// ChartPanel (chart-panel*.js): how the class is put together, live ticks, the
// frozen-price check, the qty badge, the legend and the price-axis titles.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const { loadPage, makePanel, fakeSeries, ist, JS_DIR } = require("./sandbox");

const IST_OFFSET = 5.5 * 3600;
const barAt = (epoch, o, h, l, c, v) => ({ time: epoch + IST_OFFSET, open: o, high: h, low: l, close: c, volume: v });

function freshPage(config = { trade_amount: 0, trade_threshold: 0 }) {
  const page = loadPage();
  page.run(`CONFIG = { nse: ${JSON.stringify(config)} }`);
  return page;
}

// ---- how the class is put together ------------------------------------------
test("every method in chart-panel-*.js is on ChartPanel, like a method written in the class", () => {
  const page = freshPage();
  const P = page.ChartPanel.prototype;
  const parts = fs.readdirSync(JS_DIR).filter((f) => /^chart-panel-.+\.js$/.test(f));
  assert.deepEqual(parts.sort(), ["chart-panel-draw.js", "chart-panel-live.js", "chart-panel-load.js"]);
  let n = 0;
  for (const file of parts) {
    const src = fs.readFileSync(path.join(JS_DIR, file), "utf8");
    for (const m of src.matchAll(/^ {2}(?:async )?([A-Za-z_$][\w$]*)\(.*\) \{/gm)) {
      const d = Object.getOwnPropertyDescriptor(P, m[1]);
      assert.ok(d && typeof d.value === "function", `${file}: ${m[1]} missing`);
      assert.equal(d.enumerable, false, `${m[1]} must not be enumerable`);
      assert.throws(() => d.value.caller, (e) => e.name === "TypeError", `${m[1]} must be strict mode`);
      n++;
    }
  }
  assert.ok(n >= 30, `found only ${n} methods`);
});

test("_addMethods refuses a method name that is already defined", () => {
  const page = freshPage();
  assert.throws(() => page.ChartPanel._addMethods({ reload() {} }), /ChartPanel\.reload is defined twice/);
  page.ChartPanel._addMethods({ _brandNewForTest() { return 7; } });
  assert.equal(Object.create(page.ChartPanel.prototype)._brandNewForTest(), 7);
});

// ---- live ticks -------------------------------------------------------------
function livePanel(page) {
  const t0 = ist(2026, 12, 22, 9, 55), t1 = ist(2026, 12, 22, 10, 0);
  const p = makePanel(page, { candles: [barAt(t0, 99, 100, 98, 99.5, 800), barAt(t1, 100, 101, 99, 100, 1000)] });
  p._dayVol = 50000;
  return { p, t1 };
}

test("a tick moves the forming candle: close, high/low, volume since the last tick", () => {
  const page = freshPage();
  const { p } = livePanel(page);
  page.setNow(ist(2026, 12, 22, 10, 2));
  p.applyLtp(102, 50300);
  assert.deepEqual([p.candles[1].close, p.candles[1].high, p.candles[1].low, p.candles[1].volume], [102, 102, 99, 1300]);
  p.applyLtp(98.5, 50200);                    // day volume went back: new baseline, no volume added
  assert.deepEqual([p.candles[1].close, p.candles[1].low, p.candles[1].volume], [98.5, 98.5, 1300]);
  p.applyLtp(null, 50900);                    // no price: ignored
  assert.equal(p.candles[1].close, 98.5);
  assert.equal(p.candles.length, 2);
});

test("a tick past the bar's end opens the next bar at the interval boundary", () => {
  const page = freshPage();
  const { p, t1 } = livePanel(page);
  page.setNow(ist(2026, 12, 22, 10, 2));
  p.applyLtp(101, 50100);
  page.setNow(ist(2026, 12, 22, 10, 11, 30));  // two bars later
  p.applyLtp(103, 50400);
  assert.equal(p.candles.length, 3);
  assert.deepEqual({ ...p.candles[2] }, barAt(t1 + 600, 103, 103, 103, 103, 300));
  assert.equal(p._candleMap.get(p.candles[2].time), p.candles[2]);
});

test("ticks outside 09:15-15:30, or for a bar from an earlier day, change nothing", () => {
  const page = freshPage();
  const { p } = livePanel(page);
  const before = JSON.stringify(p.candles);
  page.setNow(ist(2026, 12, 22, 15, 31));
  p.applyLtp(150, 60000);
  page.setNow(ist(2026, 12, 26, 11, 0));      // Saturday
  p.applyLtp(150, 60000);
  page.setNow(ist(2026, 12, 23, 10, 2));      // next day, chart still holds yesterday's bars
  p.applyLtp(150, 60000);
  assert.equal(JSON.stringify(p.candles), before);
});

test("frozen-price check: labelled after 15 minutes without a price change, cleared by the next move", () => {
  const page = freshPage();
  const p = makePanel(page);
  page.setNow(ist(2026, 12, 22, 10, 0));
  p._noteLtp(100);
  const label = () => p.lockEl.textContent;
  page.setNow(ist(2026, 12, 22, 10, 14, 59)); p._checkFrozen();
  assert.equal(label(), "");
  page.setNow(ist(2026, 12, 22, 10, 15)); p._checkFrozen();
  assert.equal(label(), "No price move since 10:00");
  p.circuits = { lower: 100, upper: 150 }; p._checkFrozen();
  assert.equal(label(), "Lower circuit: no price move since 10:00");
  p.circuits = { lower: 50, upper: 100 }; p._checkFrozen();
  assert.equal(label(), "Upper circuit: no price move since 10:00");
  p._noteLtp(100);                       // same price: still stuck
  assert.equal(label(), "Upper circuit: no price move since 10:00");
  page.setNow(ist(2026, 12, 22, 15, 30)); p._checkFrozen();   // session over
  assert.equal(label(), "");
  page.setNow(ist(2026, 12, 22, 11, 0)); p._checkFrozen();
  assert.notEqual(label(), "");
  p._noteLtp(99.95);
  assert.equal(label(), "");
  const all = makePanel(page, { unfiltered: true });   // stock tabs / watchlist: no label
  all._noteLtp(5);
  page.setNow(ist(2026, 12, 22, 12, 0)); all._checkFrozen();
  assert.equal(all.lockEl.textContent, "");
});

test("red lines at 10% and 20% either side of the open, gone when there is no open", () => {
  const page = freshPage();
  const lines = new Set();
  const candleSeries = {
    createPriceLine(o) {
      const line = { o, applyOptions(n) { Object.assign(o, n); } };
      lines.add(line);
      return line;
    },
    removePriceLine(line) { lines.delete(line); },
  };
  const p = makePanel(page, { candleSeries, openPctLines: [], circuits: { open: 200 } });
  const pct = () => [...lines].filter((l) => l.o.title.endsWith("%"))
    .map((l) => [l.o.title, l.o.price.toFixed(2), l.o.color, l.o.axisLabelVisible]);
  const expect = (...prices) => ["+20%", "+10%", "-10%", "-20%"]
    .map((t, i) => [t, prices[i], "#ff1744", true]);
  p._updateOpenLines();
  assert.deepEqual(pct(), expect("240.00", "220.00", "180.00", "160.00"));
  p.circuits = { open: 100 }; p._updateOpenLines();   // moved, not drawn twice
  assert.deepEqual(pct(), expect("120.00", "110.00", "90.00", "80.00"));
  p.circuits = null; p._updateOpenLines();
  assert.equal(lines.size, 0);
});

// ---- qty badge ----------------------------------------------------------------
test("qty badge: (amount / price) x leverage, minus the threshold, clear of the axis and line labels", () => {
  const page = freshPage({ trade_amount: 100000, trade_threshold: 2 });
  const p = makePanel(page, { lev: 4, chart: { priceScale: () => ({ width: () => 60 }) } });
  p._lastLtp = 812.35;
  p.updateQty();                               // floor(100000 / 812.35 * 4) = 492, minus 2
  assert.equal(p.qtyEl.textContent, "490");
  assert.equal(p.tradeBox.style.right, "190px");
  p.chart.priceScale = () => ({ width: () => 75 });   // the axis got wider: the buttons move with it
  p._placeTradeBox();
  assert.equal(p.tradeBox.style.right, "205px");
  assert.match(p.qtyEl.title, /^Buy \/ short qty: .* = 492 − threshold 2 = 490 shares/);
  p.lev = null; p.updateQty();                 // Zerodha gave no MIS leverage
  assert.deepEqual([p.qtyEl.textContent, p.qtyEl.title], ["", ""]);
  p.lev = 5; page.run("CONFIG.nse.trade_amount = 0"); p.updateQty();
  assert.equal(p.qtyEl.textContent, "");
});

test("qty badge after the close: stays on Kite's last price when a candle's close differs", () => {
  const page = freshPage({ trade_amount: 10000, trade_threshold: 0 });
  page.setNow(ist(2026, 12, 22, 16, 0));
  const p = makePanel(page, { lev: 4.32, candles: [barAt(ist(2026, 12, 22, 15, 25), 440, 441, 439, 439.7, 10)] });
  const qty = () => p.qtyEl.textContent;
  p._seedLtpClock();
  assert.equal(qty(), "98");                   // only the candle known so far
  p.applyLtp(452);
  assert.equal(qty(), "95");
  p._noteLtp(439.7);                           // the 30 s candle refresh
  assert.equal(qty(), "95");
  p._seedLtpClock();                           // a full reload
  assert.equal(qty(), "95");
  p.applyLtp(439.7);                           // Kite moves to a price the candle already had
  assert.equal(qty(), "98");
  page.setNow(ist(2026, 12, 23, 10, 0));       // market open: the newest price, whichever brings it
  p._noteLtp(432);
  assert.equal(qty(), "100");
  p._resetLtpClock();                          // another stock: the old price is forgotten
  assert.equal(qty(), "");
});

// ---- Buy / Sell ---------------------------------------------------------------
test("Buy / Sell: sends the Qty and price on screen once, and nothing without a Qty", async () => {
  const page = freshPage({ trade_amount: 100000, trade_threshold: 2 });
  const p = makePanel(page, { lev: 4, unfiltered: true, levEl: {} });
  const sent = [];
  page.ctx.fetch = async (url, opts) => {
    sent.push([url, JSON.parse(opts.body)]);
    return { ok: true, status: 200, json: async () => ({ ok: true }) };
  };
  p.updateQty(); await p.openOrder("BUY");     // no price yet
  assert.equal(sent.length, 0);
  p._lastLtp = 812.35; p.updateQty();
  await Promise.all([p.openOrder("SELL"), p.openOrder("SELL")]);   // double-click
  assert.deepEqual(sent, [["/api/order", { symbol: "SBIN", side: "SELL", qty: 490, price: 812.35 }]]);
  p._ordering = false;
  page.run("CONFIG.nse.trade_threshold = 9999"); p.updateQty(); await p.openOrder("BUY");   // Qty 0
  p.setLeverage(null); await p.openOrder("BUY");                   // no MIS leverage
  assert.equal(sent.length, 1);
});

// ---- rank after the symbol ------------------------------------------------------
test("rank: shown as -rank/total after the symbol, never copied, gone with the stock", async () => {
  const page = freshPage();
  const p = makePanel(page);
  let asked;
  p.symEl.append = (...n) => { p.symEl.nodes = n; };
  p.showSymbol();
  assert.deepEqual([p.symEl.textContent, p.symEl.nodes[0], p.rankEl.textContent], ["SBIN", p.rankEl, ""]);
  page.ctx.fetch = async (url) => {
    asked = url;
    return { ok: true, status: 200, json: async () => ({ ranks: { SBIN: [12, 2470] } }) };
  };
  page.run("loggedIn = true");
  await page.run("rankTick")([p]);
  assert.equal(asked, "/api/ranks?symbols=SBIN");
  assert.equal(p.rankEl.textContent, "-12/2470");
  assert.equal(p.state.symbol, "SBIN");         // what a double-click copies
  p.state.symbol = "TCS"; p.showSymbol();       // another stock: the old rank goes
  assert.deepEqual([p.symEl.textContent, p.rankEl.textContent], ["TCS", ""]);
  p.setRank([3, 2470]); p.setRank(null);        // no rank
  assert.equal(p.rankEl.textContent, "");
});

// ---- legend and price-axis titles -------------------------------------------
function legendPanel(page) {
  const start = ist(2026, 12, 22, 9, 15);
  const candles = Array.from({ length: 30 }, (_, i) =>
    barAt(start + i * 300, 100 + i, 101 + i, 99 + i, 100 + i, 1000 + i));
  const p = makePanel(page, { candles });
  p._ind = { sma: [{ period: 10, color: "#42a5f5", series: fakeSeries("sma10"), map: new Map() }], vwap: new Map() };
  p.vwapSeries = fakeSeries("vwap"); p.vwapUpperSeries = fakeSeries("ub"); p.vwapLowerSeries = fakeSeries("lb");
  return p;
}
const sma10 = (p) => p.candles.slice(-10).reduce((s, c) => s + c.close, 0) / 10;

test("the legend's indicator rows are built only while it is open, and are current when it opens", () => {
  const page = freshPage();
  const p = legendPanel(page);
  p._updateSmaLabels(); p._updateVwapLabels(); p._updateLegend();
  const vol = (c) => "Vol " + page.run("fmtVol")(c.volume);
  assert.equal(p.legendVol.textContent, vol(p.candles.at(-1)));   // last bar's volume, always shown
  assert.equal(p.legendVol.textContent, "Vol 1.03K");
  assert.equal(p.legendBody.innerHTML, "", "closed legend: rows not built");

  p._legendOpen = true; p._syncLegendOpen();                   // what the ▾ button does
  assert.match(p.legendBody.innerHTML, new RegExp(`SMA10 ${sma10(p).toFixed(2)}<`));
  assert.match(p.legendBody.innerHTML, /VWAP UB .*VWAP .*VWAP LB /);

  p._legendOpen = false; p._syncLegendOpen();
  p.candles.at(-1).close = 140; p._updateSmaLabels(); p._updateLegend();   // ticks while closed
  p._legendOpen = true; p._syncLegendOpen();
  assert.match(p.legendBody.innerHTML, new RegExp(`SMA10 ${sma10(p).toFixed(2)}<`), "reopened: latest values");

  p._updateLegend(p.candles[5].time);                          // crosshair on an older bar
  assert.equal(p.legendVol.textContent, vol(p.candles[5]));
  assert.match(p.legendBody.innerHTML, /SMA10 —/);
});

test("an SMA's price-axis title is re-set only when its 2-decimal text changes", () => {
  const page = freshPage();
  const p = legendPanel(page);
  const s = p._ind.sma[0].series;
  p._updateSmaLabels();
  assert.equal(s.title, `SMA10 ${sma10(p).toFixed(2)}`);
  assert.equal(s.optionCalls, 1);
  p._updateSmaLabels();                                        // nothing moved
  p.candles.at(-1).close += 0.04;                              // SMA moves 0.004: same text
  p._updateSmaLabels();
  assert.equal(s.optionCalls, 1);
  assert.equal(s.updates, 3, "the line itself still follows every tick");
  assert.equal(s.last.value, sma10(p));
  p.candles.at(-1).close += 1;                                 // SMA moves 0.1: new text
  p._updateSmaLabels();
  assert.equal(s.optionCalls, 2);
  assert.equal(s.title, `SMA10 ${sma10(p).toFixed(2)}`);
});

test("the newest candle leaves room for Qty, Buy and Sell, in narrow windows too", () => {
  const page = freshPage();
  const offset = (width) => page.ChartPanel.prototype._liveOffset.call(
    { wrap: {}, chart: { timeScale: () => ({ width: () => width, options: () => ({ barSpacing: 1 }) }) } });
  assert.equal(offset(1000), 300);   // wide: 30% of the chart
  assert.equal(offset(600), 230);    // narrow: what the labels and buttons need
  assert.equal(offset(400), 192);    // very narrow: still over half for candles
  assert.equal(offset(0), null);
});

test("a late reply for the stock before this one is ignored: its price must not reach Buy / Sell", async () => {
  const page = freshPage({ trade_amount: 10000, trade_threshold: 0 });
  const replies = {};
  page.ctx.fetch = (url) => new Promise((done) => {
    const sym = new URLSearchParams(String(url).split("?")[1]).get("symbol");
    replies[sym] = (close) => done({ ok: true, status: 200, json: async () => ({
      candles: [{ time: ist(2026, 7, 1, 10), open: close, high: close, low: close, close, volume: 1 }],
      circuits: { open: close } }) });
  });
  const p = makePanel(page, { lev: 5, wrap: { clientWidth: 0 } });
  for (const m of ["_updateOpenLines", "_setSeriesData", "_applyIndicators", "_drawOverlay", "_updateTimer", "_placeTradeBox"]) p[m] = () => {};
  p.state.symbol = "TCS"; const old = p.reload(true);
  p.state.symbol = "AFFLE"; const now = p.reload(true);
  replies.AFFLE(1679); await now;
  replies.TCS(2504.6); await old;              // arrives last
  assert.equal(p.candles[0].close, 1679);
  assert.equal(p.circuits.open, 1679);
  assert.equal(p._order.price, 1679);
});

// A panel with a stand-in chart, for sleep() / wake().
function sleeper(page) {
  const t0 = ist(2026, 12, 22, 11, 0) + 19800;
  const bar = (time, close) => ({ time, open: close, high: close, low: close, close, volume: 10 });
  const made = [];
  const p = makePanel(page, {
    candles: [bar(t0 - 300, 100), bar(t0, 101)], _initialised: true, _asleep: false, _seenAt: 0,
    smaSeries: [], openPctLines: [], overlay: { width: 5, height: 5 }, _placeOnShow: null,
  });
  p._createChart = function () {
    const c = { removed: false, remove() { this.removed = true; }, timeScale: () => ({ options: () => ({ barSpacing: 9 }) }) };
    made.push(c);
    this.chart = c;
    this._ro = { disconnect() {} };
    for (const s of ["candleSeries", "volSeries", "vwapSeries", "vwapUpperSeries", "vwapLowerSeries"]) this[s] = fakeSeries(s);
  };
  p._createChart();
  return { p, made };
}

test("a sleeping chart drops its chart object, keeps taking live ticks, and wakes up with them", () => {
  const page = freshPage();
  page.setNow(ist(2026, 12, 22, 11, 1));
  const { p, made } = sleeper(page);
  p.sleep();
  assert.equal(made[0].removed, true);
  assert.equal(p.chart, null);
  assert.equal(p._barSpacing, 9);
  p.applyLtp(105, null);
  p._flushLive(); p._applyIndicators(); p._updateOpenLines(); p._keepLive(); p._keepPriceInView(); p._noteView();
  assert.equal(p.candles.at(-1).close, 105);
  p.wake();
  assert.equal(made.length, 2);
  assert.equal(p.candleSeries.data.at(-1).close, 105);
  assert.equal(p._placeOnShow, false);
  p.wake();
  assert.equal(made.length, 2);            // already awake: nothing rebuilt
});

test("only a chart off screen for a while sleeps, and never one scrolled back", () => {
  const page = freshPage();
  const { p } = sleeper(page);
  const now = page.run("Date.now()"), after = page.run("SLEEP_AFTER_MS");
  p._seenAt = now - after - 1;
  p.sleepIfIdle(true);                     // on screen
  assert.equal(p._asleep, false);
  p.sleepIfIdle(false);                    // just left
  assert.equal(p._asleep, false);
  p._seenAt = now - after - 1;
  p.state.frozen = true;
  p.sleepIfIdle(false);
  assert.equal(p._asleep, false);
  p.state.frozen = false;
  p.sleepIfIdle(false);
  assert.equal(p._asleep, true);
});
