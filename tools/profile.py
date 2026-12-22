"""Where the page spends its CPU while logged in and live.

    .venv/bin/python tools/profile.py                 # 20 s warm-up, 60 s measured
    .venv/bin/python tools/profile.py --webkit        # in WebKitGTK, like the app window
    .venv/bin/python tools/profile.py --window 30 --top 15 --json data/tools/prof.json

Runs the app logged in on fake Kite data (300 made-up stocks, candles built
by the real Rust code, live ticks once a second, a market clock fixed at
11:00 IST on a weekday), all charts filled, in a headless browser. Prints:
the browser's total CPU, each app JavaScript function's own time, the
event-loop lag, and requests per minute. Nothing real is used or changed
(see _sandbox.py). Compare two runs, before and after a change: the numbers
move by a few % between identical runs, so look for bigger differences."""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import random
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import _sandbox as sb
import kitecore
from flask import jsonify, request

from kitechart import kite, store, ticker
web = sb.web

IST = timezone(timedelta(hours=5, minutes=30))
T0 = time.time()
FAKE0 = datetime(2026, 12, 22, 11, 0, tzinfo=IST).timestamp()     # a Tuesday, market open


def fake_now() -> float:
    return FAKE0 + (time.time() - T0)


SYMS = [f"STK{i:03d}" for i in range(300)]
STEP = {"minute": 60, "3minute": 180, "5minute": 300, "10minute": 600, "15minute": 900,
        "30minute": 1800, "60minute": 3600, "day": 86400}


def _h(s: str) -> int:
    return int(hashlib.md5(s.encode()).hexdigest()[:6], 16)


base = {s: 50 + _h(s) % 3000 for s in SYMS}
price = {s: round(base[s] * (1 + random.Random(s).uniform(-.06, .06)), 2) for s in SYMS}
dayvol = {s: random.Random(s + "v").randint(50_000, 5_000_000) for s in SYMS}


def setup_fake_account():
    """A logged-in config with every chart list filled, and Kite answered
    from the fake market above."""
    def fill(c):
        c["kite"].update(api_key="fake", user_id="FAKE01", access_token_time=fake_now())
        for n, key in enumerate(store.CHART_KEYS):
            for i, ch in enumerate(c[key]):
                ch["symbol"] = SYMS[n * 4 + i]
        c["watchlist"] = [{"symbol": s, "name": s} for s in SYMS[40:50]]
        c["watchlist_chart"]["symbol"] = SYMS[40]
    store.update(fill)
    sb.VAULT.d.update(api_secret="s", password="p", access_token="t")

    svc = kite.service
    svc._client = lambda: None
    svc.status = lambda: {"has_keys": True, "has_credentials": True, "logged_in": True,
                          "session_expires_at": time.time() + 7 * 3600, "session_seconds": 8 * 3600}
    svc.token_for = lambda s: 100000 + _h(s)
    cache = {}

    def bars(sym, native, start, end):
        st, r, p, out = STEP[native], random.Random(sym + native), base.get(sym, 100), []
        t = start - start % st
        while t <= end:
            d = datetime.fromtimestamp(t, IST)
            if d.weekday() < 5 and (native == "day" or 9 * 60 + 15 <= d.hour * 60 + d.minute < 15 * 60 + 30):
                o = p
                p = max(1, p * (1 + r.gauss(0, 0.003)))
                hi, lo = max(o, p) * (1 + abs(r.gauss(0, .001))), min(o, p) * (1 - abs(r.gauss(0, .001)))
                when = d.replace(tzinfo=None) if native != "day" else d.replace(hour=0, minute=0, tzinfo=None)
                out.append({"date": when, "open": round(o, 2), "high": round(hi, 2), "low": round(lo, 2),
                            "close": round(p, 2), "volume": r.randint(1000, 90000)})
            t += st
        return out

    def candles(symbol, interval, recent=False, since=None, urgent=True):
        native, lookback = store.INTERVAL_PLAN[interval]
        rule = interval if interval in ("week", "month") else None
        now = fake_now()
        start = now - lookback.total_seconds()
        if since is not None and rule is None:
            start = max(start, since - STEP[native])
        key = (symbol, interval, int(start) // 60, int(now) // 30)
        if key not in cache:
            cache[key] = kitecore.candles_series_obj(bars(symbol, native, int(start), int(now)), rule)
        return cache[key], time.time()

    lim = lambda s: {"upper": round(base.get(s, 100) * 1.2, 2), "lower": round(base.get(s, 100) * .8, 2),
                     "open": base.get(s, 100)}
    svc.candles = candles
    svc.circuits = lim
    svc.circuits_many = lambda ss, max_age=50: {s: lim(s) for s in ss}
    svc.leverage_many = lambda ss, max_age=290: {s: 5.0 for s in ss}
    svc.ltp = lambda ss: {s: price.get(s, 100) for s in ss}
    svc.quotes_many = lambda ss: {s: {"ltp": price.get(s, 100), "open": base.get(s, 100),
                                      "volume": dayvol.get(s, 0)} for s in ss}
    svc.search_symbols = lambda q, limit=12: [{"symbol": s, "name": s} for s in SYMS if s.startswith(q.upper())][:limit]
    svc.trades_today = lambda: []
    day = datetime.fromtimestamp(FAKE0, IST).strftime("%Y-%m-%d %H:%M:%S")

    def market(universe="all"):
        data = {f"NSE:{s}": {"last_price": price[s], "volume": dayvol[s], "average_price": (base[s] + price[s]) / 2,
                             "ohlc": {"open": base[s], "high": max(price[s], base[s]), "low": min(price[s], base[s]),
                                      "close": base[s]},
                             "last_trade_time": day, "upper_circuit_limit": base[s] * 1.2,
                             "lower_circuit_limit": base[s] * .8} for s in SYMS}
        return kitecore.Market([json.dumps({"status": "success", "data": data}).encode()])
    svc.market = market
    web.app.view_functions["api_time"] = lambda: jsonify({"epoch": fake_now(), "ist": "", "date": "2026-12-22"})


def tick_loop():
    """One batch of live ticks a second for every symbol on screen."""
    hub, r = ticker.ticker_hub, random.Random(7)
    hub._apply_symbols = lambda union: None          # no real websocket
    while True:
        time.sleep(1)
        with hub._lock:
            syms = sorted({s for v in hub._wants.values() for s in v})
        ticks = []
        for s in syms:
            price[s] = round(price.get(s, 100) * (1 + r.gauss(0, 0.0005)), 2)
            dayvol[s] = dayvol.get(s, 0) + r.randint(0, 500)
            ticks.append({"symbol": s, "price": price[s], "volume": dayvol[s]})
        if ticks:
            hub._fanout(ticks)


# Wraps every app function (and ChartPanel method) to measure its own time.
PROFILER = b"""<script>
(() => {
  const stats = {}, stack = [];
  const wrap = (name, f) => function (...a) {
    const t0 = performance.now(); stack.push(0); let r;
    try { r = f.apply(this, a); } finally {
      const dt = performance.now() - t0, child = stack.pop();
      const s = stats[name] || (stats[name] = { n: 0, self: 0, total: 0 });
      s.n++; s.total += dt; s.self += dt - child;
      if (stack.length) stack[stack.length - 1] += dt;
    }
    return r;
  };
  for (const n of Object.getOwnPropertyNames(window)) {
    let f; try { f = window[n]; } catch { continue; }
    if (typeof f !== "function" || n.startsWith("__")) continue;
    const src = Function.prototype.toString.call(f);
    if (src.includes("[native code]") || /^class\\b/.test(src)) continue;
    window[n] = wrap(n, f);
  }
  const P = ChartPanel.prototype;
  for (const n of Object.getOwnPropertyNames(P)) if (n !== "constructor") P[n] = wrap("ChartPanel." + n, P[n]);
  const raf = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = (cb) => raf(wrap("(chart library drawing: animation frames)", cb));
  let lagMax = 0, lagSum = 0, lagN = 0, last = performance.now();
  setInterval(() => { const now = performance.now(), lag = Math.max(0, now - last - 50); last = now;
                      lagSum += lag; lagN++; if (lag > lagMax) lagMax = lag; }, 50);
  window.__prof = {
    reset() { for (const k in stats) delete stats[k]; lagMax = lagSum = lagN = 0; this.t = performance.now(); },
    report() { return { wall_ms: performance.now() - this.t, stats, lag_max: lagMax, lag_avg: lagSum / Math.max(1, lagN),
                        canvases: document.querySelectorAll('canvas').length, errs: window.__errs || [] }; },
  };
})();
</script>"""


def browser_cpu_seconds(root_pid: int) -> float:
    """CPU time used so far by the browser and all its child processes."""
    kids: dict[int, list[int]] = {}
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open(f"/proc/{pid}/stat") as f:
                    kids.setdefault(int(f.read().rsplit(")", 1)[1].split()[1]), []).append(int(pid))
            except OSError:
                pass
    total, todo = 0, [root_pid]
    while todo:
        p = todo.pop()
        todo += kids.get(p, [])
        try:
            with open(f"/proc/{p}/stat") as f:
                fields = f.read().rsplit(")", 1)[1].split()
            total += int(fields[11]) + int(fields[12])
        except OSError:
            pass
    return total / os.sysconf("SC_CLK_TCK")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--warmup", type=float, default=20, help="seconds before measuring (default 20)")
    ap.add_argument("--window", type=float, default=60, help="seconds measured (default 60)")
    ap.add_argument("--webkit", action="store_true", help="WebKitGTK instead of headless Firefox")
    ap.add_argument("--no-ticks", action="store_true", help="no live ticks (to see their share)")
    ap.add_argument("--top", type=int, default=20, help="functions listed (default 20)")
    ap.add_argument("--json", help="also save the full result here")
    args = ap.parse_args()

    setup_fake_account()
    if not args.no_ticks:
        threading.Thread(target=tick_loop, daemon=True).start()
    driver = (f"<script>setTimeout(() => {{ __prof.reset(); fetch('/__mark_start'); }}, {int(args.warmup * 1000)});"
              f"setTimeout(() => fetch('/__report', {{method: 'POST', headers: {{'Content-Type': 'application/json'}},"
              f" body: JSON.stringify(__prof.report())}}), {int((args.warmup + args.window) * 1000)});</script>").encode()
    sb.inject(head=sb.ERROR_CATCHER, before_boot=PROFILER, body_end=driver)

    counts, counting, mark, result, done = collections.Counter(), [False], {}, {}, threading.Event()

    @web.app.before_request
    def _count():
        if counting[0]:
            counts["/static/*" if request.path.startswith("/static") else request.path] += 1

    @web.app.get("/__mark_start")
    def _mark():
        counts.clear()
        counting[0] = True
        mark.update(cpu=browser_cpu_seconds(br.proc.pid), t=time.time())
        return jsonify(ok=True)

    @web.app.post("/__report")
    def _report():
        result.update(request.get_json())
        done.set()
        return jsonify(ok=True)

    port = sb.serve()
    print(f"profiling: {args.warmup:.0f} s warm-up + {args.window:.0f} s measured "
          f"in {'WebKitGTK' if args.webkit else 'Firefox'}...", flush=True)
    br = sb.Browser(f"http://127.0.0.1:{port}/", webkit=args.webkit)
    try:
        ok = done.wait(args.warmup + args.window + 60)
        counting[0] = False
        wall = time.time() - mark.get("t", time.time())
        cpu = browser_cpu_seconds(br.proc.pid) - mark.get("cpu", 0)
    finally:
        br.close()
        sb.cleanup()
    if not ok:
        print("FAIL: no report from the page")
        return 1
    result["browser_cpu_pct"] = round(100 * cpu / max(wall, 1e-9), 1)
    result["requests_per_min"] = {k: round(v * 60 / max(wall, 1e-9), 1) for k, v in counts.most_common()}
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w") as f:
            json.dump(result, f, indent=1)

    w, st = result["wall_ms"], result["stats"]
    tot = sum(s["self"] for s in st.values())
    print(f"browser CPU {result['browser_cpu_pct']}% of one core | app JavaScript {tot:.0f} ms = "
          f"{100 * tot / w:.1f}% | event-loop lag avg {result['lag_avg']:.1f} ms, max {result['lag_max']:.0f} ms | "
          f"{result['canvases']} canvases | {len(result['errs'])} JS errors")
    for e in result["errs"][:10]:
        print("   ", e)
    print(f"\n{'function':52} {'calls':>7} {'self ms':>9} {'total ms':>9} {'µs/call':>8}")
    for k, s in sorted(st.items(), key=lambda kv: -kv[1]["self"])[:args.top]:
        print(f"{k[:52]:52} {s['n']:7d} {s['self']:9.1f} {s['total']:9.1f} {1000 * s['self'] / s['n']:8.1f}")
    print("\nrequests/min:", ", ".join(f"{k} {v}" for k, v in result["requests_per_min"].items()))
    return 1 if result["errs"] else 0


if __name__ == "__main__":
    sys.exit(main())
