// browser-extension/background.js: what it sends to Kite's page, with a
// stand-in for Kite's Vue app.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const SRC = fs.readFileSync(path.resolve(__dirname, "../../../browser-extension/background.js"), "utf8");
const ORDER = { variety: "regular", exchange: "NSE", tradingsymbol: "SBIN", transaction_type: "SELL",
  product: "MIS", order_type: "LIMIT", quantity: 490, price: 812.35 };

// load() makes setTimeout fire on the next turn: two turns later it has.
const turn = () => new Promise((r) => setImmediate(r));
const wait = async () => { await turn(); await turn(); };

function load(kite) {
  const sent = [], on = {};
  let listener;
  const app = kite && { isInstrumentsLoaded: true,
    instrumentManager: { get: (s, _seg, ex) => ({ tradingsymbol: s, exchange: ex, isFound: s === "SBIN" }) },
    $events: { emit: (name, o) => { sent.push([name, o]); on[name]?.(o); },
      on: (name, fn) => { on[name] = fn; }, off: (name) => { delete on[name]; } } };
  const ctx = vm.createContext({ console, URL,
    setTimeout: (fn) => setImmediate(fn),
    document: { getElementById: () => (app ? { __vue__: { $parent: app } } : {}),
                querySelector: () => (sent.length ? {} : null) },
    chrome: { runtime: { onMessage: { addListener: (f) => { listener = f; } } } } });
  ctx.window = ctx;
  vm.runInContext(SRC, ctx);
  return { ctx, emit: app && app.$events.emit, sent, listener, open: (o) => ctx.openOrderWindow(o) };
}

test("extension: opens Kite's order window with the stock, side, qty, MIS and price", async () => {
  const k = load(true);
  assert.equal(await k.open(ORDER), "opened");
  const [[name, o]] = k.sent;
  assert.equal(name, "orders.order.place");
  assert.deepEqual([o.instrument.tradingsymbol, o.transactionType, o.quantity, o.product, o.orderType, o.price],
                   ["SBIN", "SELL", 490, "MIS", "LIMIT", 812.35]);
  assert.equal(await load(true).open({ ...ORDER, tradingsymbol: "NOPE" }), "unknown_stock");
  assert.equal(await load(false).open(ORDER), "not_ready");          // logged out
});

test("extension: only Kite Chart's order link may ask", () => {
  const { listener } = load(true);
  for (const url of ["https://evil.example/order/x", "http://127.0.0.1.evil.example/order/x", "http://127.0.0.1:5000/"])
    assert.equal(listener({ kiteOrder: ORDER }, { tab: { id: 1 }, url }, () => assert.fail()), undefined);
});

test("extension: a placed order joins Kite's watchlist, a cancelled one doesn't", async () => {
  const SUCCESS = "orders.order.place.success", CLOSED = "orders.order.window_closed";
  const k = load(true);
  const added = () => k.sent.filter(([n]) => n === "addToMarketwatch").map(([, o]) => o.instrument.tradingsymbol);
  await k.open(ORDER);
  k.emit(CLOSED, {}); await wait();                                  // Cancel
  k.emit(SUCCESS, { instrument: { tradingsymbol: "SBIN" } });        // a later order made in Kite itself
  assert.deepEqual(added(), []);
  await k.open(ORDER);
  k.emit(SUCCESS, { instrument: { tradingsymbol: "SBIN" } });
  k.emit(CLOSED, {});
  assert.deepEqual(added(), ["SBIN"]);
});

test("extension: an old running copy reloads itself instead of opening the order", async () => {
  const { ctx, listener, sent } = load(true);
  const manifest = JSON.parse(fs.readFileSync(path.resolve(__dirname, "../../../browser-extension/manifest.json"), "utf8"));
  assert.match(SRC, new RegExp(`const VERSION = "${manifest.version}"`));      // the two must be changed together
  let reloads = 0, answer;
  ctx.chrome.runtime.reload = () => { reloads++; };
  const page = { url: "http://127.0.0.1:5000/order/abc", tab: { id: 1 } };
  listener({ kiteOrder: ORDER, version: "99" }, page, (r) => { answer = r.result; });
  await wait();
  assert.deepEqual([answer, reloads, sent.length], ["updated", 1, 0]);
});
