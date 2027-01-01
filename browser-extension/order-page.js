// Runs in Kite Chart's own /order/... page (app/templates/order.html): hands
// the order to background.js, and shows the page's other choices if that fails.
"use strict";
(() => {
  const data = document.getElementById("order-data");
  if (!data) return;                       // link already used: nothing to open
  const WHY = {
    updated: "The Kite Chart extension has just updated itself. Click Buy or Sell in Kite Chart again.",
    not_ready: "Kite didn't finish loading. If it shows its login page, log in there, then click Buy or Sell in Kite Chart again.",
    unknown_stock: "Kite's website doesn't know this stock.",
    failed: "Kite's order window didn't open. Zerodha may have changed its website.",
  };
  const msg = { kiteOrder: JSON.parse(data.textContent), version: data.dataset.version };
  chrome.runtime.sendMessage(msg, (r) => {
    // No answer: the browser still runs an older background.js. Leave the page
    // to show how to reload the extension.
    if (chrome.runtime.lastError || !r || r.result === "opened") return;
    document.getElementById("why").textContent = WHY[r.result] || WHY.failed;
    document.getElementById("other").hidden = r.result === "updated";
  });
  // background.js answers this at once (the order itself takes longer).
  chrome.runtime.sendMessage({ ping: true }, (r) => {
    if (!chrome.runtime.lastError && r) document.documentElement.dataset.helper = "1";
  });
})();
