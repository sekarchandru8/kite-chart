// Opens Kite's own order window, filled in, in the Kite tab that is already
// open (or in a new one). Only Kite Chart's /order/... page can ask for it.
"use strict";
const KITE = "https://kite.zerodha.com/";
const LOAD_MS = 20000;
// Same as in manifest.json. Edge and Chrome keep running the copy they loaded
// when these files change, so the order page sends the version on disk: if it
// differs, this copy is old and reloads itself.
const VERSION = "1.3";

// Runs inside Kite's page. Uses the same internal event as Kite's own B / S
// buttons, so the window is Kite's: every field can be edited, and nothing is
// placed until the user presses its Buy / Sell button.
async function openOrderWindow(order) {
  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
  const app = () => {
    let v = document.getElementById("app")?.__vue__;
    while (v && !("isInstrumentsLoaded" in v)) v = v.$parent;
    return v && v.isInstrumentsLoaded && v.instrumentManager && v.$events ? v : null;
  };
  let kite = app();
  for (let i = 0; !kite && i < 80; i++) { await sleep(250); kite = app(); }
  if (!kite) return "not_ready";
  await sleep(300);                        // its order window starts listening just after
  const instrument = kite.instrumentManager.get(order.tradingsymbol, null, order.exchange);
  if (!instrument || instrument.isFound === false) return "unknown_stock";
  // Placed in this window: add the stock to Kite's watchlist on the left (the
  // list that is open there; Kite skips one it already has). Cancelled: stop
  // listening. An order still on its way when the window is closed gets a few
  // seconds more.
  const on = { "orders.order.place.success": placed, "orders.order.window_closed": closed };
  let isClosed = false;
  function stop() { for (const [name, fn] of Object.entries(on)) kite.$events.off(name, fn); }
  function placed(o) {
    const stock = o?.instrument;
    if (!stock || (isClosed && stock.tradingsymbol !== order.tradingsymbol)) return;
    kite.$events.emit("addToMarketwatch", { instrument: stock });
  }
  function closed() { isClosed = true; setTimeout(stop, 10000); }
  window.__kiteChartStop?.();              // the previous Buy / Sell click's
  window.__kiteChartStop = stop;
  for (const [name, fn] of Object.entries(on)) kite.$events.on(name, fn);
  kite.$events.emit("orders.order.place", {
    instrument, transactionType: order.transaction_type, product: order.product,
    variety: order.variety, orderType: order.order_type,
    quantity: order.quantity, price: order.price, lastPrice: order.price,
  });
  for (let i = 0; i < 12; i++) {
    await sleep(250);
    if (document.querySelector(".order-window")) return "opened";
  }
  return "failed";
}

// Wait until the tab shows a loaded Kite page.
async function kiteLoaded(tabId) {
  for (const end = Date.now() + LOAD_MS; Date.now() < end;) {
    const t = await chrome.tabs.get(tabId);
    if (t.status === "complete" && (t.url || "").startsWith(KITE)) return true;
    await new Promise((done) => setTimeout(done, 200));
  }
  return false;
}

// The user's normal Kite tab: not a popped-out chart or an API login / basket page.
async function findKiteTab() {
  const tabs = (await chrome.tabs.query({ url: KITE + "*" }))
    .filter((t) => !/^\/(connect|chart|multiplechart|markets\/ext|terminal)\b/.test(new URL(t.url).pathname));
  return tabs.sort((a, b) => (b.lastAccessed || 0) - (a.lastAccessed || 0))[0];
}

async function open(order, from) {
  const found = await findKiteTab();
  const tab = found || await chrome.tabs.create({ url: KITE + "dashboard", windowId: from.windowId });
  await chrome.tabs.update(tab.id, { active: true });
  await chrome.windows.update(tab.windowId, { focused: true });
  if (!await kiteLoaded(tab.id)) return "not_ready";
  const [r] = await chrome.scripting.executeScript({
    target: { tabId: tab.id }, world: "MAIN", func: openOrderWindow, args: [order] });
  return r?.result || "failed";
}

const ORDER_LINK = /^http:\/\/127\.0\.0\.1(:\d+)?\/order\/[\w-]+$/;
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const url = sender.url || "";
  if (!sender.tab || !ORDER_LINK.test(url)) return;
  if (msg?.ping) return void reply({ version: VERSION });
  if (!msg?.kiteOrder) return;
  if (msg.version !== VERSION) {
    reply({ result: "updated" });
    setTimeout(() => chrome.runtime.reload(), 300);      // after the reply is out
    return;
  }
  open(msg.kiteOrder, sender.tab).catch((e) => { console.error(e); return "failed"; }).then(async (result) => {
    reply({ result });
    // Done: close Kite Chart's in-between tab. Not logged in: leave Kite in front.
    if (result === "opened") await chrome.tabs.remove(sender.tab.id);
    else if (result !== "not_ready") await chrome.tabs.update(sender.tab.id, { active: true });
  });
  return true;                             // reply comes later
});
