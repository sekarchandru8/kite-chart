"""Speed and output of the Rust core (kitecore) on real Zerodha replies.
For checking a change to the Rust code, or a Rust / PyO3 upgrade.

    .venv/bin/python tools/rust_bench.py record          # once, logged in (read-only)
    .venv/bin/python tools/rust_bench.py run --save before
        ... change / rebuild the Rust core ...
    .venv/bin/python tools/rust_bench.py run --save after
    .venv/bin/python tools/rust_bench.py compare before after

record   fetches the instrument list, one full market sweep (about 2.7 MB of
         quotes) and two sets of candles with the session the app saved,
         into data/tools/zerodha_replies.json (data/ is never in git).
         Read-only: no orders; nothing in the app's settings changes.
run      times every kitecore function on those replies (best of 7) and
         takes a fingerprint of everything they return.
compare  shows the change in speed per function and whether the outputs
         are identical. Differences of a few % are noise."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import random
import struct
import sys
import timeit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "tools")
REPLIES = os.path.join(OUT, "zerodha_replies.json")
sys.path.insert(0, os.path.join(ROOT, "app"))


def record():
    from kitechart import kite, kite_client, store
    cls = next(c for c in vars(kite_client).values() if isinstance(c, type) and hasattr(c, "_get_raw"))
    orig, rec = cls._get_raw, {}

    def spy(self, route, url_args, params=None):
        r = orig(self, route, url_args, params)
        rec.setdefault(route, []).append(base64.b64encode(r.content).decode())
        return r
    cls._get_raw = spy
    svc = kite.service
    svc._invalidate = lambda: None             # a rejected session isn't saved as logged out
    if not svc.status()["logged_in"]:
        raise SystemExit("not logged in: log in in the app first")
    try:
        svc._ensure_instruments()
        svc.lists({**store.load()["nse"], "universe": "all"}, limit=4)
        for iv in ("5minute", "day"):
            svc.candles("SBIN", iv)
    except kite.KiteError as e:      # SessionExpired too: Zerodha ends every login around 6 AM IST
        raise SystemExit(f"Zerodha refused: {e} (log in again in the app; logins end around 6 AM IST daily)")
    need = ("market.instruments", "market.quote", "market.historical")
    if not all(rec.get(k) for k in need):
        raise SystemExit(f"some replies were served from the app's cache, try again: got {list(rec)}")
    os.makedirs(OUT, exist_ok=True)
    with open(REPLIES, "w") as f:
        json.dump({k: rec[k] for k in need}, f)
    print(f"saved {REPLIES}: " + ", ".join(f"{k} {len(v)}x" for k, v in rec.items()))


def load_replies() -> dict[str, list[bytes]]:
    if not os.path.exists(REPLIES):
        raise SystemExit("no recorded replies: run `rust_bench.py record` first (logged in)")
    with open(REPLIES) as f:
        return {k: [base64.b64decode(x) for x in v] for k, v in json.load(f).items()}


def cases(kitecore, rec):
    """(name, function) pairs timed by `run`, and the outputs fingerprinted."""
    csv, quotes, hist = rec["market.instruments"][0], rec["market.quote"], rec["market.historical"]
    _inst, idx = kitecore.instruments_from_csv(csv)
    mk = kitecore.Market(quotes)
    rng = random.Random(1)

    def packet(n):
        tok = (rng.randrange(1, 1 << 24) << 8) | 1
        return struct.pack(f">{n // 4}I", tok, *[rng.randrange(1, 1 << 20) for _ in range(n // 4 - 1)])
    frame = struct.pack(">H", 24) + b"".join(struct.pack(">H", 44) + packet(44) for _ in range(24))
    trades = [{"exchange": "NSE", "tradingsymbol": f"S{i % 5}", "product": "MIS", "transaction_type": side,
               "quantity": 500, "average_price": float(px), "order_id": f"{side}{i}"}
              for i in range(30) for side, px in (("BUY", 500 + i), ("SELL", 505 + i))]
    return {
        "instrument list (CSV) + search index": lambda: kitecore.instruments_from_csv(csv),
        "market sweep: parse every quote": lambda: kitecore.Market(quotes),
        "4 lists: movers + most active": lambda: (mk.movers(50.0, 10000.0, 0.0, 40),
                                                  mk.most_active(50.0, 10000.0, 100, 40), mk.breadth()),
        "candles 5-min -> chart JSON": lambda: kitecore.kite_candles(hist[0], None),
        "candles daily -> weekly": lambda: kitecore.kite_candles(hist[1], "week"),
        "live-tick frame (24 quotes)": lambda: kitecore.parse_ticks(frame),
        "symbol search": lambda: idx.search("RELI", 8),
        "company name lookup": lambda: idx.name_of("SBIN"),
        "brokerage report (60 trades)": lambda: kitecore.brokerage_report(trades),
    }


def fingerprint(value) -> str:
    """A hash of what a function returned. Maps are sorted first (Rust hands
    back items in a different order every run), and Rust objects are known
    by what their methods return, not by their memory address."""
    def norm(v):
        if v is None or isinstance(v, (bool, int, float, str, bytes)):
            return v
        if isinstance(v, (list, tuple)):
            return [norm(x) for x in v]
        if isinstance(v, dict):
            return sorted((repr(k), norm(x)) for k, x in v.items())
        if isinstance(v, (set, frozenset)):
            return sorted(repr(norm(x)) for x in v)
        if hasattr(v, "json") and hasattr(v, "last_close"):               # CandleSeries
            return ("series", v.json, v.last_close)
        if hasattr(v, "movers") and hasattr(v, "breadth"):                # Market
            return ("market", v.session, norm(v.breadth()), norm(v.movers(0.0, 1e12, 0.0, 50)),
                    norm(v.most_active(0.0, 1e12, 100, 50)))
        if hasattr(v, "search") and hasattr(v, "name_of"):                # SymbolIndex
            return ("index", [norm(v.search(q, 50)) for q in ("A", "TA", "RELI", "SB")])
        raise TypeError(f"rust_bench can't fingerprint a {type(v).__name__}: add it to fingerprint()")
    return hashlib.sha256(repr(norm(value)).encode()).hexdigest()[:16]


def run(save: str | None):
    import kitecore
    rec = load_replies()
    out = {}
    for name, fn in cases(kitecore, rec).items():
        first = fn()
        n, t = 1, 0.0
        while t < 0.2:
            n *= 2
            t = timeit.timeit(fn, number=n)
        best = min(timeit.repeat(fn, number=n, repeat=7)) / n
        out[name] = {"seconds": best, "output": fingerprint(first)}
        print(f"{name:40s} {best * 1e6:10.1f} µs   output {out[name]['output']}", flush=True)
    if save:
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, f"rust_bench_{save}.json")
        with open(path, "w") as f:
            json.dump({"kitecore": kitecore.__file__, "results": out}, f, indent=1)
        print(f"saved as '{save}' ({path})")


def compare(a: str, b: str) -> int:
    def load(n):
        path = os.path.join(OUT, f"rust_bench_{n}.json")
        if not os.path.exists(path):
            raise SystemExit(f"no saved run '{n}' (rust_bench.py run --save {n})")
        with open(path) as f:
            return json.load(f)["results"]
    ra, rb = load(a), load(b)
    print(f"{'':40s} {a:>11s} {b:>11s}  change   output")
    differ = 0
    for k in ra:
        if k not in rb:
            continue
        x, y = ra[k]["seconds"], rb[k]["seconds"]
        same = ra[k]["output"] == rb[k]["output"]
        differ += not same
        print(f"{k:40s} {x * 1e6:9.1f}µs {y * 1e6:9.1f}µs  {100 * (y - x) / x:+5.1f}%   {'same' if same else 'DIFFERENT'}")
    print("\noutputs identical" if not differ else f"\n{differ} function(s) return something different")
    return 1 if differ else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("record", help="record real Zerodha replies (logged in, read-only)")
    r = sub.add_parser("run", help="time the Rust core on the recorded replies")
    r.add_argument("--save", help="name to save this run under")
    c = sub.add_parser("compare", help="compare two saved runs")
    c.add_argument("a")
    c.add_argument("b")
    args = ap.parse_args()
    if args.cmd == "record":
        record()
    elif args.cmd == "run":
        run(args.save)
    else:
        sys.exit(compare(args.a, args.b))
