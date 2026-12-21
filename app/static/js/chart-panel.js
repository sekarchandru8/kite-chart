/* ---------------- ChartPanel ---------------- */
class ChartPanel {
  constructor(state, gridEl, { stock = false, unfiltered = stock } = {}) {
    this.state = state;          // reference into one of CONFIG's chart lists
    this.gridEl = gridEl;        // the page grid to render into
    // On a stock tab: own (unsaved) state.
    this.stock = stock;
    // Stock tabs and the watchlist: never hidden by the leverage filter or
    // the frozen-price check.
    this.unfiltered = unfiltered;
    this.candles = [];
    this._applying = false;      // guard: programmatic range changes
    this._suppressUntil = 0;     // ignore range events until this timestamp
    this._userAt = 0;            // last mouse/touch input on the chart
    this._initialised = false;
    this.smaSeries = [];
    this.circuits = null;        // { upper, lower, open } from /api/candles
    this._placeOnShow = null;    // goLive flag for a load that happened while hidden
    this.ucLine = null;          // red price-line: upper circuit
    this.lcLine = null;          // red price-line: lower circuit
    this.openLine = null;        // amber dashed price-line: today's opening price
    this._build();
    this._createChart();
  }

  _build() {
    const el = document.createElement("div");
    el.className = "panel";
    el.innerHTML = `
      <div class="panel-head">
        <span class="sym" title="double-click to copy symbol">${this.state.symbol || "—"}</span>
        <span class="lev-badge" title="Intraday (MIS) leverage — refreshed every 5 min"></span>
        <span class="new-badge">● NEW</span>
        <span class="frozen-badge">● frozen</span>
        <select class="tf-select">
          ${TF.map(([k, l]) => `<option value="${k}" ${k === this.state.interval ? "selected" : ""}>${l}</option>`).join("")}
        </select>
        <div class="ind-toggles">
          ${IND.map(([k, l]) => `<button class="btn sm ind ${this.state.indicators[k]?.enabled ? "active" : ""}" data-ind="${k}">${l}</button>`).join("")}
        </div>
        <div class="spacer"></div>
        ${this.stock ? "" : `<button class="btn sm open-stock" title="Open this stock in its own tab (1m / 5m / 15m / 1D)">⊞</button>`}
        <button class="btn sm zin" title="zoom in">＋</button>
        <button class="btn sm zout" title="zoom out">－</button>
        <button class="btn sm refresh" title="refresh → live candle">⟳</button>
      </div>
      <div class="chart-wrap">
        <div class="legend">
          <div class="legend-row1">
            <span class="legend-vol">Vol —</span>
            <button class="legend-toggle" title="show/hide indicator values">▾</button>
          </div>
          <div class="legend-body"></div>
        </div>
        <div class="vol-stats"></div>
        <div class="candle-timer"></div>
        <div class="qty-badge"></div>
        <canvas class="overlay"></canvas>
      </div>`;
    this.gridEl.appendChild(el);
    this.el = el;
    this.wrap = el.querySelector(".chart-wrap");
    this.overlay = el.querySelector(".overlay");
    this.symEl = el.querySelector(".sym");
    this.levEl = el.querySelector(".lev-badge");
    this.lev = undefined;        // MIS leverage: number, null = none, undefined = not fetched yet
    this.qtyEl = el.querySelector(".qty-badge");
    this.legendVol = el.querySelector(".legend-vol");
    this.legendBody = el.querySelector(".legend-body");
    this.legendToggle = el.querySelector(".legend-toggle");
    this.volStats = el.querySelector(".vol-stats");
    this.timerEl = el.querySelector(".candle-timer");
    this._legendOpen = !!this.state.legend_open;
    this._syncLegendOpen();
    this.legendToggle.addEventListener("click", () => {
      this._legendOpen = !this._legendOpen;
      this.state.legend_open = this._legendOpen;
      this._syncLegendOpen(); persist();
    });
    el.classList.toggle("frozen", !!this.state.frozen);

    this.tfSel = el.querySelector(".tf-select");
    this.tfSel.addEventListener("change", (e) => {
      this.setTimeframe(e.target.value);
      persist(); syncDefaultTf();
    });
    el.querySelector(".open-stock")?.addEventListener("click", () => {
      if (!this.state.symbol) return;
      openStockTab(this.state.symbol, this.symEl.querySelector("small")?.textContent || "",
                   this.state.indicators);
    });
    el.querySelectorAll(".ind").forEach((b) =>
      b.addEventListener("click", () => this._toggleInd(b.dataset.ind, b)));
    el.querySelector(".refresh").addEventListener("click", () => this.refresh());
    el.querySelector(".zin").addEventListener("click", () => this._zoom(0.7));
    el.querySelector(".zout").addEventListener("click", () => this._zoom(1.4));
    this.symEl.addEventListener("dblclick", () => this.state.symbol && copyText(this.state.symbol));
    this.wrap.addEventListener("dblclick", () => this.state.symbol && copyText(this.state.symbol));
  }

  _createChart() {
    const c = LightweightCharts.createChart(this.wrap, {
      layout: { background: { color: "#131722" }, textColor: "#d1d4dc" },
      grid: { vertLines: { color: "#1e2530" }, horzLines: { color: "#1e2530" } },
      timeScale: { timeVisible: true, secondsVisible: false, borderColor: "#2a3242" },
      // autoScale:false => the price axis is manual, so the chart can be dragged
      // UP and DOWN freely (autoScale locks vertical movement). _fitPriceOnce()
      // re-fits the range on each (re)load; double-click the axis to auto-fit.
      rightPriceScale: { borderColor: "#2a3242", autoScale: false },
      handleScale: {
        axisPressedMouseMove: { time: true, price: true },
        axisDoubleClickReset: { time: true, price: true },
        mouseWheel: true,
        pinch: true,
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,     // drag the chart body to pan (both axes)
        horzTouchDrag: true,
        vertTouchDrag: true,
      },
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
      autoSize: true,
    });
    this.chart = c;
    this.candleSeries = c.addCandlestickSeries({
      upColor: "#26a69a", downColor: "#ef5350",
      borderUpColor: "#26a69a", borderDownColor: "#ef5350",
      wickUpColor: "#26a69a", wickDownColor: "#ef5350",
    });
    this.volSeries = c.addHistogramSeries({
      priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false,
    });
    c.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    this.vwapSeries = c.addLineSeries({
      color: "#ff9800", lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
    });
    const band = {
      color: "#ffb74d", lineWidth: 1, lineStyle: LightweightCharts.LineStyle.Dotted,
      priceLineVisible: false, lastValueVisible: false,
    };
    this.vwapUpperSeries = c.addLineSeries(band);
    this.vwapLowerSeries = c.addLineSeries(band);

    // Persist zoom/scroll and mark the chart frozen when the *user* moves it.
    // New live bars and resizes shift the range too, so only count a change
    // that follows real drag/wheel/touch input on the chart.
    const markUser = (e) => { if (e.type !== "pointermove" || e.buttons) this._userAt = Date.now(); };
    ["pointerdown", "pointermove", "wheel", "touchstart", "touchmove"].forEach((t) =>
      this.wrap.addEventListener(t, markUser, { passive: true, capture: true }));
    const onRange = debounce(() => {
      if (this._applying || !this._initialised || Date.now() < this._suppressUntil) return;
      if (Date.now() - this._userAt > 1500) return;
      const vr = this.chart.timeScale().getVisibleRange();
      if (!vr) return;
      this.state.visible_range = { from: vr.from, to: vr.to };
      if (!this.state.frozen) { this.state.frozen = true; this.el.classList.add("frozen"); }
      persist();
    }, 350);
    c.timeScale().subscribeVisibleLogicalRangeChange(onRange);

    // Overlay redraw hooks.
    const redraw = () => { this._drawOverlay(); this._updateTimer(); };
    c.timeScale().subscribeVisibleLogicalRangeChange(redraw);
    // Keep the live candle middle-right (next frame, after the chart settles).
    const keep = () => { if (!this._keepRaf) this._keepRaf = requestAnimationFrame(() => { this._keepRaf = 0; this._keepLive(); }); };
    c.timeScale().subscribeVisibleLogicalRangeChange(keep);
    this._ro = new ResizeObserver(() => {
      this._sizeOverlay(); redraw(); keep();
      // Loaded while its tab was hidden: place the view now that it has a size
      // (next frame, once the chart itself has picked up the new size).
      if (this._placeOnShow != null && this.wrap.clientWidth) {
        requestAnimationFrame(() => { if (this._placeOnShow != null) this._placeView(this._placeOnShow); });
      }
    });
    this._ro.observe(this.wrap);
    this._sizeOverlay();

    // Legend values follow the crosshair (fall back to the last candle).
    c.subscribeCrosshairMove((param) => this._updateLegend(param && param.time));
  }

  _toggleInd(key, btn) {
    const ind = this.state.indicators[key] || (this.state.indicators[key] = {});
    ind.enabled = !ind.enabled;
    btn.classList.toggle("active", ind.enabled);
    persist();
    this._applyIndicators();
    this._drawOverlay();
  }

  _zoom(factor) {
    const ts = this.chart.timeScale();
    const lr = ts.getVisibleLogicalRange();
    if (!lr) return;
    const mid = (lr.from + lr.to) / 2;
    const half = ((lr.to - lr.from) / 2) * factor;
    this._applying = true;
    ts.setVisibleLogicalRange({ from: mid - half, to: mid + half });
    this._applying = false;
    this.state.frozen = true; this.el.classList.add("frozen");
    const vr = ts.getVisibleRange();
    if (vr) this.state.visible_range = { from: vr.from, to: vr.to };
    persist();
    this._drawOverlay();
  }

  // Switch this chart's timeframe (saved with the chart) and reload it live.
  setTimeframe(interval) {
    this.state.interval = interval;
    this.tfSel.value = interval;
    this.state.frozen = false; this.state.visible_range = null;
    this.el.classList.remove("frozen");
    this._kiteLast = null;              // bars of another timeframe
    this.reload(true);
  }

  setSymbol(symbol, name) {
    if (symbol === this.state.symbol) return;
    this.state.symbol = symbol;
    this.state.frozen = false;          // new stock -> jump to live candle
    this.state.visible_range = null;
    this.el.classList.remove("frozen");
    this.symEl.innerHTML = `${symbol}${name ? ` <small>${name}</small>` : ""}`;
    this.setLeverage();                 // old stock's leverage no longer applies
    this._resetLtpClock();              // ...nor its price-freeze clock
    leverageTick([this]);               // fetch the new one now, not in 5 min
    this._flashNew();                   // glow + "NEW" badge so a swap is obvious
    persist();
    syncSubscriptions();                // re-point the live stream at once
    this._kiteLast = null;              // bars of another stock
    return this.reload(true);
  }

  // MIS leverage chip beside the symbol: "5.00x", "3.83x", or hidden.
  // lev: a number; null = Zerodha gave none; omitted = not fetched yet.
  setLeverage(lev) {
    this.lev = lev > 0 ? lev : lev === undefined ? undefined : null;
    this.levEl.textContent = this.lev ? `${this.lev.toFixed(2)}x` : "";
    this.updateQty();
    this.applyLevFilter();
  }

  // Qty chip: how many shares the toolbar Amount buys or shorts intraday.
  // Uses this stock's own MIS leverage (the chip beside the symbol) and its
  // live price — never the leverage filter's threshold value.
  updateQty() {
    const amt = +CONFIG.nse.trade_amount || 0;
    const price = this._lastLtp;
    const lev = this.lev;
    if (!(amt > 0 && price > 0 && lev > 0 && this.state.symbol)) {
      this.qtyEl.textContent = ""; this.qtyEl.title = "";
      return;
    }
    const thr = Math.max(0, +CONFIG.nse.trade_threshold || 0);
    const full = Math.floor((amt / price) * lev + 1e-9);
    const qty = Math.max(0, full - thr);
    this.qtyEl.textContent = `Qty ${qty}`;
    // Sit just left of the price axis, whatever its width.
    try {
      const w = this.chart?.priceScale("right").width();
      if (w > 0) this.qtyEl.style.right = `${w + 8}px`;
    } catch {}
    this.qtyEl.title = `Buy / short qty: (₹${INR0.format(amt)} ÷ ₹${fmtPrice(price)}) × ${lev.toFixed(2)}x`
      + ` = ${full}` + (thr ? ` − threshold ${thr}` : "")
      + ` = ${qty} shares (exposure ₹${fmtPrice(qty * price)})`;
  }

  // A stock is only shown once its leverage is known (and, with the filter on,
  // passes). One with no leverage at all — filter on or off — or that fails the
  // filter is taken out of the chart. List tabs: dropped outright, and the next
  // refresh fills the slot with the next ranked stock that qualifies. Static
  // tab: the slot goes empty but your pick is remembered, so it comes back if
  // its leverage appears or the filter is loosened. While leverage is still
  // loading the chart is kept hidden, but not dropped.
  applyLevFilter() {
    if (this.unfiltered) return;
    const pending = this.lev === undefined;
    const out = !!this.state.symbol
      && (pending || this.lev === null || !levPasses(this.lev));
    if (out && !pending && !this.gridEl.id.endsWith("2")) {
      this.clearSymbol();
      tick();
      return;
    }
    this.el.classList.toggle("lev-out", out);
  }

  /* ---- frozen-price check ----
     A stock whose last traded price hasn't moved for LTP_FREEZE_SECS during the
     session (circuit-locked, halted, no trades) is hidden, and comes back on its
     first price change. Outside 09:15-15:30 nothing counts as frozen. */
  _resetLtpClock() {
    this._lastLtp = undefined;
    this._ltpChangedAt = null;   // epoch the price last moved; null = unknown
    this._checkFrozen();
    this.updateQty();
  }

  // After a full load, work out from the bars when the price last moved, so a
  // stock that was already stuck is hidden at once, not 15 min from now.
  _seedLtpClock() {
    const last = this.candles[this.candles.length - 1];
    if (!last) return;
    const p = last.close;
    const secs = INTERVAL_SECS[this.state.interval];
    let at = nowSec();                     // day/week/month bars: can't tell
    if (secs) {
      at = 0;                              // flat across all history
      for (let i = this.candles.length - 1; i >= 0; i--) {
        const c = this.candles[i];
        if (c.high !== p || c.low !== p) {   // price moved inside this bar
          at = Math.min(nowSec(), c.time - IST_OFFSET + secs);
          break;
        }
      }
    }
    this._lastLtp = p;
    this._ltpChangedAt = at;
    noteMarketMove(at);
    this._checkFrozen();
    this.updateQty();
  }

  _noteLtp(price) {
    if (price === this._lastLtp) return;
    this._lastLtp = price;
    this._ltpChangedAt = nowSec();
    noteMarketMove(this._ltpChangedAt);
    this._checkFrozen();
    this.updateQty();
  }

  _checkFrozen() {
    let frozen = false;
    const now = nowSec();
    if (!this.unfiltered && this.state.symbol && this._ltpChangedAt != null && marketOpen(now)) {
      const sessionStart = now - (istSecOfDay(now) - MKT_OPEN_SEC);
      // No chart has moved since 09:15 -> exchange holiday or a late start:
      // nothing is "frozen", the market just isn't trading.
      frozen = lastMarketMove >= sessionStart
        && now - Math.max(this._ltpChangedAt, sessionStart) >= LTP_FREEZE_SECS;
    }
    this.el.classList.toggle("ltp-frozen", frozen);
  }

  // Re-fetch from Kite and jump back to the live candle (unfreezes the view).
  refresh() {
    this.state.frozen = false; this.el.classList.remove("frozen");
    persist(); this.reload(true);
  }

  // Empty this slot: the chart stays on screen but goes blank.
  clearSymbol() {
    this.state.symbol = "";
    this.state.frozen = false;
    this.state.visible_range = null;
    this.el.classList.remove("frozen");
    this.symEl.innerHTML = "—";
    this.candles = [];
    this._candleMap = new Map();
    this._kiteLast = null;
    this.circuits = null;
    this._updateCircuitLines();
    this.setLeverage();
    this._resetLtpClock();
    this._liveFrom = null;
    this.candleSeries.setData([]);
    this.volSeries.setData([]);
    this._applyIndicators();            // clears SMA/VWAP (recompute on empty data)
    this._drawOverlay();
    this._updateTimer();
    persist();
  }

  // Tear down a chart for good (closed stock tab, or a page hidden from the tab bar).
  destroy() {
    this._dead = true;
    clearTimeout(this._newTimer);
    this._ro.disconnect();
    this.chart.remove();
    this.el.remove();
  }

  // Briefly highlight this panel as freshly swapped to a different stock.
  _flashNew() {
    this.el.classList.remove("new-stock");
    void this.el.offsetWidth;           // restart the animation on rapid re-swaps
    this.el.classList.add("new-stock");
    clearTimeout(this._newTimer);
    this._newTimer = setTimeout(() => this.el.classList.remove("new-stock"), 6000);
  }

  async reload(goLive) {
    if (this._dead || !this.state.symbol) return;
    let data;
    try {
      const j = await api(this._candlesUrl());
      data = j.candles;
      this.circuits = j.circuits;
      noteCandleOk();
    } catch (e) {
      const sessionGone = noteCandleFail(e);
      if (!this._dead && !sessionGone) toast(`${this.state.symbol}: ${e.message}`);
      return;
    }
    if (this._dead) return;      // its stock tab was closed meanwhile
    markFlow();   // candles received from Kite
    this._updateCircuitLines();

    this.candles = data.map((c) => ({ ...c, time: c.time + IST_OFFSET }));
    this._candleMap = new Map(this.candles.map((c) => [c.time, c]));
    this._kiteLast = data.length ? data[data.length - 1].time : null;   // newest bar Kite confirmed (epoch)
    this._setSeriesData();
    this._applyIndicators();
    this._seedLtpClock();

    // A chart on a hidden tab has zero size, so scroll/price fitting would
    // land wrong; do it when the tab is shown instead (see the ResizeObserver).
    this._resetDayVol();
    if (this.wrap.clientWidth) this._placeView(goLive);
    else this._placeOnShow = goLive;
    this._initialised = true;
    this._drawOverlay();
    this._updateTimer();
  }

  // Put the viewport where it belongs after a load: the saved zoom/scroll for a
  // frozen chart, otherwise the live edge; then fit the price range once.
  _placeView(goLive) {
    this._placeOnShow = null;
    this._applying = true;
    this._suppressUntil = Date.now() + 700;   // ignore the resulting range events
    if (!goLive && this.state.frozen && this.state.visible_range) {
      try { this.chart.timeScale().setVisibleRange(this.state.visible_range); } catch {}
    } else {
      this._goLive();
    }
    this._applying = false;
    this._fitPriceOnce();
  }

  // Auto-fit the vertical price range once, then hand control back to the user.
  // We briefly flip the price scale to autoScale so it fits the new data, then
  // switch it back to manual so the chart stays freely draggable up and down.
  _fitPriceOnce() {
    const ps = this.chart.priceScale("right");
    ps.applyOptions({ autoScale: true });
    requestAnimationFrame(() => ps.applyOptions({ autoScale: false }));
  }

  // Blank space (in bars) that puts the newest candle ~70% across the pane
  // (middle-right). Worked out from the pane's pixel width, so it stays right
  // after resizes, layout changes and zoom-level changes.
  _liveOffset() {
    const ts = this.chart.timeScale();
    const w = ts.width() || this.wrap.clientWidth;
    if (!w) return null;
    return Math.max(2, Math.round((w / ts.options().barSpacing) * 0.30));
  }

  // Scroll to the live edge with the newest candle in the middle-right.
  _goLive() {
    const ts = this.chart.timeScale();
    const off = this._liveOffset();
    if (off != null) ts.applyOptions({ rightOffset: off });
    ts.scrollToRealTime();
  }

  // While the chart is live (not frozen, user not touching it), pull the newest
  // candle back to the middle-right if a resize or new bar has moved it.
  _keepLive() {
    if (this._applying || !this._initialised || this.state.frozen || !this.candles.length) return;
    if (Date.now() - this._userAt < 1500) return;
    const off = this._liveOffset();
    if (off == null) return;
    const ts = this.chart.timeScale();
    if (Math.abs(ts.scrollPosition() - off) < 1 && ts.options().rightOffset === off) return;
    this._applying = true;
    this._suppressUntil = Date.now() + 700;
    ts.applyOptions({ rightOffset: off });
    ts.scrollToRealTime();
    this._applying = false;
  }

  // How much of today's traded volume the loaded candles already contain, so a
  // tick's cumulative day volume can be turned into "volume since last tick".
  // Week/month bars mix in earlier days, so they start counting from the
  // first tick instead (null = take the next tick as the baseline).
  _resetDayVol() {
    const secs = INTERVAL_SECS[this.state.interval];
    const today = istDay(Math.floor(nowSec()));
    const isToday = (c) => istDay(c.time - IST_OFFSET) === today;
    if (secs) {
      this._dayVol = this.candles.reduce((sum, c) => sum + (isToday(c) ? c.volume : 0), 0);
    } else if (this.state.interval === "day") {
      const last = this.candles[this.candles.length - 1];
      this._dayVol = last && isToday(last) ? last.volume : 0;
    } else {
      this._dayVol = null;
    }
  }

  // Volume traded since the previous tick (0 if unknown), advancing the baseline.
  _takeVolume(dayVolume) {
    if (dayVolume == null) return 0;              // LTP fallback poll: price only
    if (this._dayVol == null || dayVolume < this._dayVol) {
      this._dayVol = dayVolume;                   // first tick, or bars ran ahead
      return 0;
    }
    const delta = dayVolume - this._dayVol;
    this._dayVol = dayVolume;
    return delta;
  }

  _candlesUrl(extra = "") {
    return `/api/candles?symbol=${encodeURIComponent(this.state.symbol)}&interval=${this.state.interval}${extra}&urgent=${this._urgent()}`;
  }

  // One bar as the candle series and the volume histogram want it.
  static ohlc({ time, open, high, low, close }) { return { time, open, high, low, close }; }
  static volPoint(c) {
    return { time: c.time, value: c.volume,
             color: c.close >= c.open ? "rgba(38,166,154,.5)" : "rgba(239,83,80,.5)" };
  }

  _setSeriesData() {
    this._liveFrom = null;   // full redraw covers any queued live ticks
    this.candleSeries.setData(this.candles.map(ChartPanel.ohlc));
    this.volSeries.setData(this.candles.map(ChartPanel.volPoint));
  }

  // Redraw one bar (oldest first: update() needs ascending time).
  _updateBar(c) {
    this.candleSeries.update(ChartPanel.ohlc(c));
    this.volSeries.update(ChartPanel.volPoint(c));
  }

  // Fast live tick: nudge the forming (last) candle to the latest traded price
  // and add the volume traded since the previous tick.
  applyLtp(price, dayVolume) {
    if (!this.candles.length || price == null) return;
    this._tickAt = nowSec();   // live data newer than any Kite reply fetched before this
    this._noteLtp(price);   // before the session gate: a move un-hides at once
    const secs = INTERVAL_SECS[this.state.interval];   // intraday only
    let last = this.candles[this.candles.length - 1];
    const nowEpoch = Math.floor(nowSec());               // backend IST clock
    const lastStart = last.time - IST_OFFSET;            // true bar-start epoch

    // Session gate. Once 15:30 IST passes the chart holds the closing candle: no
    // new bars, and no rewriting a bar that has already closed. Same before 09:15
    // and at weekends. The second check covers exchange holidays: a tick can only
    // touch a bar belonging to the session we're actually in, so a stale last bar
    // from the previous trading day is left alone.
    if (!marketOpen(nowEpoch)) return;
    if (secs && istDay(lastStart) !== istDay(nowEpoch)) return;

    // Once the wall clock crosses the last bar's interval boundary, open a fresh
    // forming bar (like TradingView) instead of dumping this tick into a bar that
    // has already closed — which is what made a candle's timestamp and close price
    // diverge. Roll forward from the real bar's start so 30/60-min phase is kept
    // (those don't align to UTC-midnight boundaries). liveUpdate reconciles later.
    if (secs) {
      if (nowEpoch >= lastStart + secs) {
        const steps = Math.floor((nowEpoch - lastStart) / secs);
        const start = lastStart + steps * secs;
        if (!marketOpen(start)) return;   // boundary landed outside the session
        const bar = {
          time: start + IST_OFFSET,
          open: price, high: price, low: price, close: price,
          volume: this._takeVolume(dayVolume),
        };
        this.candles.push(bar);
        this._candleMap.set(bar.time, bar);
        this._queueLive(bar);
        return;
      }
    }

    last.close = price;
    if (price > last.high) last.high = price;
    if (price < last.low) last.low = price;
    last.volume += this._takeVolume(dayVolume);
    this._queueLive(last);
  }

  // Ticks only change the bars in memory; the chart, badges and legend are
  // redrawn at most every LIVE_RENDER_MS, and only while this panel is on
  // screen. A panel on a background page catches up when its page is opened.
  _queueLive(bar) {
    if (this._liveFrom == null || bar.time < this._liveFrom) this._liveFrom = bar.time;
    if (this._liveTimer || !currentPanels().includes(this)) return;
    this._liveTimer = setTimeout(() => { this._liveTimer = null; this._flushLive(); }, LIVE_RENDER_MS);
  }

  _flushLive() {
    if (this._liveFrom == null || this._dead) return;
    const from = this._liveFrom;
    this._liveFrom = null;
    let i = this.candles.length;
    while (i > 0 && this.candles[i - 1].time >= from) i--;
    for (const c of this.candles.slice(i)) {   // oldest first: update() needs ascending time
      this._updateBar(c);
    }
    this._updateSmaLabels();
    this._updateVwapLabels();
    this._updateLegend();
    this._renderVolStats();
    this._updateTimer();   // live price moved -> reposition the countdown
  }

  // 1 while this chart is on screen: the server fetches it ahead of charts on
  // background pages.
  _urgent() { return currentPanels().includes(this) ? 1 : 0; }

  // Live refresh that NEVER moves the viewport: only the newest bar(s) change.
  async liveUpdate() {
    if (this._dead || !this.state.symbol) return;
    if (!loggedIn || candleBackingOff()) return;   // dead session / Kite refusing: don't hammer it
    if (!this.candles.length) return this.reload(false);   // nothing loaded yet
    const sym = this.state.symbol, tf = this.state.interval;
    let data, j;
    try {
      // Only the bars from the newest one Kite already gave us (tick-built bars
      // after it get Kite's final values), merged onto what we have.
      const since = this._kiteLast != null ? `&since=${this._kiteLast}` : "";
      j = await api(this._candlesUrl(`&recent=1${since}`));
      data = j.candles;
      this.circuits = j.circuits;
      noteCandleOk();
    } catch (e) { noteCandleFail(e); return; }
    if (this._dead) return;
    // Stock or timeframe changed while waiting: this reply is for the old one.
    if (this.state.symbol !== sym || this.state.interval !== tf) return;
    const fetchedAt = j.fetched_at || 0;
    this._updateCircuitLines();
    if (!data.length) return;
    markFlow();   // fresh candles received from Kite
    this._flushLive();   // chart must hold every queued tick before the merge below
    const shifted = data.map((c) => ({ ...c, time: c.time + IST_OFFSET }));
    this._kiteLast = data[data.length - 1].time;
    const lastOld = this.candles[this.candles.length - 1].time;
    if (shifted[0].time > lastOld) return this.reload(false);   // gap (e.g. PC slept): full reload
    // Bars before our last one can only be corrected with setData — e.g. a bar
    // built from ticks that has since closed, whose final OHLC/volume Kite now has.
    const pastChanged = shifted.some((c) => {
      if (c.time >= lastOld) return false;
      const o = this._candleMap.get(c.time);
      return !o || o.open !== c.open || o.high !== c.high || o.low !== c.low
        || o.close !== c.close || o.volume !== c.volume;
    });
    const first = shifted[0].time;
    const before = this.candles;
    this.candles = this.candles.filter((c) => c.time < first).concat(shifted);
    // Live ticks that arrived after Kite's reply was fetched are newer than
    // it: keep them. The forming candle keeps its tick close/high/low, and a
    // candle the ticks already opened (Kite hasn't got it yet) stays.
    if (this._tickAt != null && this._tickAt > fetchedAt) {
      const last = this.candles[this.candles.length - 1];
      const mine = this._candleMap.get(last.time);
      if (mine) {
        last.high = Math.max(last.high, mine.high);
        last.low = Math.min(last.low, mine.low);
        last.close = mine.close;
        last.volume = Math.max(last.volume, mine.volume);
      }
      for (const c of before) if (c.time > last.time) this.candles.push(c);
    }
    this._candleMap = new Map(this.candles.map((c) => [c.time, c]));
    if (pastChanged) {
      const ts = this.chart.timeScale();
      const lr = ts.getVisibleLogicalRange();   // same bar count -> same view
      this._applying = true;
      this._suppressUntil = Date.now() + 700;
      this._setSeriesData();
      if (lr) ts.setVisibleLogicalRange(lr);
      this._applying = false;
    } else {
      for (const c of shifted) {
        if (c.time < lastOld) continue;          // update() requires time >= last bar
        this._updateBar(c);
      }
    }
    this._noteLtp(this.candles[this.candles.length - 1].close);
    this._resetDayVol();       // Kite's bars are authoritative: re-base tick volume
    this._applyIndicators();   // recompute lines (does not move the time scale)
    this._drawOverlay();
    this._updateTimer();
  }

  _applyIndicators() {
    const ind = this.state.indicators;
    this._ind = { sma: [], vwap: null };   // value lookups for the legend
    // SMA (multiple periods). Reuse the line series while the period set is
    // unchanged — live refreshes then just swap in new data.
    const periods = ind.sma?.enabled ? (ind.sma.periods || [10, 20, 50, 100, 200]) : [];
    const smaKey = periods.join(",");
    if (smaKey !== this._smaKey) {
      this.smaSeries.forEach((s) => this.chart.removeSeries(s));
      this.smaSeries = [];
      this._smaKey = smaKey;
    }
    if (periods.length) {
      const colors = ["#42a5f5", "#ab47bc", "#ffee58", "#ff7043", "#26c6da"];
      periods.forEach((p, i) => {
        const color = colors[i % colors.length];
        const d = sma(this.candles, p);
        const s = this.smaSeries[i] || (this.smaSeries[i] = this.chart.addLineSeries({
          color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, title: "SMA" + p,
        }));
        s.setData(d);
        this._ind.sma.push({
          period: p, color, series: s, map: new Map(d.map((x) => [x.time, x.value])),
        });
      });
      this._updateSmaLabels();
    }
    // Volume
    this.volSeries.applyOptions({ visible: !!ind.volume?.enabled });
    // VWAP
    if (ind.vwap?.enabled) {
      const d = vwap(this.candles);
      const bands = d.filter((x) => x.sd > 0);
      this.vwapSeries.setData(d.map((x) => ({ time: x.time, value: x.value })));
      this.vwapUpperSeries.setData(bands.map((x) => ({ time: x.time, value: x.value + VWAP_BAND_MULT * x.sd })));
      this.vwapLowerSeries.setData(bands.map((x) => ({ time: x.time, value: x.value - VWAP_BAND_MULT * x.sd })));
      this._ind.vwap = new Map(d.map((x) => [x.time, x]));
      this._updateVwapLabels();
    } else {
      this.vwapSeries.setData([]);
      this.vwapUpperSeries.setData([]);
      this.vwapLowerSeries.setData([]);
    }
    this._updateLegend();
    this._renderVolStats();
  }

  // Bright red horizontal lines at today's upper / lower circuit limits.
  _updateCircuitLines() {
    const set = (line, price, title, color = "#ff1744",
                 lineStyle = LightweightCharts.LineStyle.Solid) => {
      if (!price) {
        if (line) this.candleSeries.removePriceLine(line);
        return null;
      }
      const opts = { price, color, lineWidth: 2, lineStyle, axisLabelVisible: true, title };
      if (line) { line.applyOptions(opts); return line; }
      return this.candleSeries.createPriceLine(opts);
    };
    const c = this.circuits || {};
    this.ucLine = set(this.ucLine, c.upper, "UC");
    this.lcLine = set(this.lcLine, c.lower, "LC");
    // Today's opening price — set by the 09:00-09:08 pre-open auction, so it
    // shows up before 09:15 even though no candle has formed yet.
    this.openLine = set(this.openLine, c.open, "OPEN", "#ffb300",
                        LightweightCharts.LineStyle.Dashed);
  }

  // Countdown to the current bar's close, positioned below the live price.
  _updateTimer() {
    const el = this.timerEl;
    if (!el) return;
    const secs = INTERVAL_SECS[this.state.interval];
    if (!secs || !this.candles.length) { el.style.display = "none"; return; }
    const last = this.candles[this.candles.length - 1];
    // Bars are aligned to real interval boundaries; use the last bar's true
    // start (undo the IST display shift) as the anchor and roll forward.
    const anchor = last.time - IST_OFFSET;
    const now = nowSec();                        // backend IST clock
    if (!marketOpen(now)) {                      // session over: nothing is forming
      el.style.display = "block";
      el.textContent = "⏱ closed";
      el.classList.remove("ending");
      return;
    }
    const rem = secs - (((now - anchor) % secs) + secs) % secs;
    el.style.display = "block";                   // fixed to the chart's bottom-left
    el.textContent = "⏱ " + fmtCountdown(rem);
    el.classList.toggle("ending", rem <= 10);    // flash in the last 10s
  }

  // Bold total-volume + change% shown just above the volume histogram.
  _renderVolStats() {
    const st = dayStats(this.candles);
    let html = "";
    if (st) {
      const up = st.changePct >= 0;
      const col = up ? "#26a69a" : "#ef5350";
      html = `<span>Vol ${fmtVol(st.totalVol)}</span>` +
             `<span style="color:${col}">${up ? "+" : ""}${st.changePct.toFixed(2)}%</span>`;
    }
    if (html !== this._volStatsHtml) this.volStats.innerHTML = this._volStatsHtml = html;   // repaint only on change
  }

  /* ---- price badges on the SMA lines ----
     Lightweight Charts prints a series' `title` verbatim in the pane badge and only
     appends a value when lastValueVisible is on — which would also stamp five extra
     labels onto the price axis. So the value goes into the title instead, and the
     line's last point is nudged to match so the badge sits where the number says. */
  _updateSmaLabels() {
    if (!this.candles.length) return;
    const t = this.candles[this.candles.length - 1].time;
    for (const s of (this._ind?.sma || [])) {
      const v = smaLast(this.candles, s.period);
      if (v == null) { s.series.applyOptions({ title: "SMA" + s.period }); continue; }
      s.map.set(t, v);
      s.series.update({ time: t, value: v });
      s.series.applyOptions({ title: `SMA${s.period} ${v.toFixed(2)}` });
    }
  }

  // Same badge trick for VWAP and its bands. VWAP is cumulative for the day,
  // so recompute it to fold a live tick into the last bar.
  _updateVwapLabels() {
    if (!this._ind?.vwap || !this.candles.length) return;
    const x = vwap(this.candles.slice(lastDayStart(this.candles))).at(-1);   // VWAP restarts each day
    this._ind.vwap.set(x.time, x);
    const lines = [
      [this.vwapSeries, "VWAP", x.value],
      [this.vwapUpperSeries, "VWAP UB", x.sd > 0 ? x.value + VWAP_BAND_MULT * x.sd : null],
      [this.vwapLowerSeries, "VWAP LB", x.sd > 0 ? x.value - VWAP_BAND_MULT * x.sd : null],
    ];
    for (const [series, name, v] of lines) {
      if (v == null) { series.applyOptions({ title: "" }); continue; }
      series.update({ time: x.time, value: v });
      series.applyOptions({ title: `${name} ${v.toFixed(2)}` });
    }
  }

  /* ---- top-left legend: volume always shown, rest under the ▾ arrow ---- */
  _syncLegendOpen() {
    this.legendBody.classList.toggle("hidden", !this._legendOpen);
    this.legendToggle.textContent = this._legendOpen ? "▴" : "▾";
  }

  _updateLegend(time) {
    if (!this.candles.length || !this._candleMap) {
      this.legendVol.textContent = "Vol —"; this.legendBody.innerHTML = ""; return;
    }
    let t = time;
    if (t == null || !this._candleMap.has(t)) t = this.candles[this.candles.length - 1].time;
    const c = this._candleMap.get(t);
    this.legendVol.textContent = "Vol " + fmtVol(c ? c.volume : null);   // always visible
    const rows = [];
    for (const s of (this._ind?.sma || [])) {
      const v = s.map.get(t);
      rows.push(`<span style="color:${s.color}">SMA${s.period} ${v != null ? v.toFixed(2) : "—"}</span>`);
    }
    if (this._ind?.vwap) {
      const x = this._ind.vwap.get(t);
      const fmt = (v) => (v != null ? v.toFixed(2) : "—");
      const off = x?.sd > 0 ? VWAP_BAND_MULT * x.sd : null;
      rows.push(`<span style="color:#ffb74d">VWAP UB ${fmt(off != null ? x.value + off : null)}</span>`);
      rows.push(`<span style="color:#ff9800">VWAP ${fmt(x?.value)}</span>`);
      rows.push(`<span style="color:#ffb74d">VWAP LB ${fmt(off != null ? x.value - off : null)}</span>`);
    }
    this.legendBody.innerHTML = rows.join("");
  }

  /* ---- canvas overlay: volume profile, FVG, order blocks ---- */
  _sizeOverlay() {
    const dpr = window.devicePixelRatio || 1;
    const w = this.wrap.clientWidth, h = this.wrap.clientHeight;
    this.overlay.width = w * dpr; this.overlay.height = h * dpr;
    this.overlay.style.width = w + "px"; this.overlay.style.height = h + "px";
    this._ctx = this.overlay.getContext("2d");
    this._ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this._ow = w; this._oh = h;
  }

  _xForTime(t) {
    const x = this.chart.timeScale().timeToCoordinate(t);
    if (x !== null) return x;
    const vr = this.chart.timeScale().getVisibleRange();
    if (!vr) return null;
    if (t <= vr.from) return 0;          // off-screen left -> clamp
    return null;                          // off-screen right -> skip
  }

  // Overlay indicators (volume profile / FVG / order blocks) are computed once
  // per change of the candles, not on every scroll/zoom frame: RAM is cheap
  // here, CPU (the fan) is not.
  _memo(name, fn) {
    const c = this.candles, last = c[c.length - 1];
    const key = `${c.length}|${last.time}|${last.open}|${last.high}|${last.low}|${last.close}|${last.volume}|${c[0].time}`;
    if (this._memoKey !== key) { this._memoKey = key; this._memoVals = new Map(); }
    if (!this._memoVals.has(name)) this._memoVals.set(name, fn());
    return this._memoVals.get(name);
  }

  _drawOverlay() {
    if (!this._ctx || !this.candles.length) { this._ctx && this._ctx.clearRect(0, 0, this._ow, this._oh); return; }
    const ctx = this._ctx, W = this._ow, H = this._oh;
    ctx.clearRect(0, 0, W, H);
    const ind = this.state.indicators;
    const yFor = (p) => this.candleSeries.priceToCoordinate(p);

    // Volume profile (right-anchored horizontal bars)
    if (ind.volume_profile?.enabled) {
      const bins = ind.volume_profile.bins || 24;
      const { rows, poc, maxV } = this._memo("vp" + bins, () => volumeProfile(this.candles, bins));
      const maxW = Math.min(140, W * 0.28);
      for (const r of rows) {
        const y1 = yFor(r.priceHigh), y2 = yFor(r.priceLow);
        if (y1 == null || y2 == null) continue;
        const bw = maxV ? (r.vol / maxV) * maxW : 0;
        ctx.fillStyle = "rgba(120,144,200,.28)";
        ctx.fillRect(W - bw, y1, bw, Math.max(1, y2 - y1) - 1);
      }
      if (poc != null) {
        const y = yFor(poc);
        if (y != null) {
          ctx.strokeStyle = "#f0b90b"; ctx.lineWidth = 1;
          ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
        }
      }
    }

    const drawBox = (t, top, bottom, fill, stroke, label) => {
      const x1 = this._xForTime(t); if (x1 == null) return;
      const yT = yFor(top), yB = yFor(bottom);
      if (yT == null || yB == null) return;
      ctx.fillStyle = fill; ctx.fillRect(x1, yT, W - x1, yB - yT);
      ctx.strokeStyle = stroke; ctx.lineWidth = 1; ctx.strokeRect(x1, yT, W - x1, yB - yT);
      if (label) {
        ctx.fillStyle = stroke; ctx.font = "10px sans-serif";
        ctx.fillText(label, x1 + 3, yT + 10);
      }
    };

    if (ind.fvg?.enabled)
      for (const g of this._memo("fvg", () => findFVG(this.candles)))
        drawBox(g.time, g.top, g.bottom,
          g.type === "bull" ? "rgba(38,166,154,.14)" : "rgba(239,83,80,.14)",
          g.type === "bull" ? "rgba(38,166,154,.7)" : "rgba(239,83,80,.7)", "FVG");

    if (ind.orderblock?.enabled)
      for (const o of this._memo("ob", () => findOrderBlocks(this.candles)))
        drawBox(o.time, o.top, o.bottom,
          o.type === "bull" ? "rgba(66,165,245,.16)" : "rgba(255,152,0,.16)",
          o.type === "bull" ? "rgba(66,165,245,.85)" : "rgba(255,152,0,.85)", "OB");
  }
}

