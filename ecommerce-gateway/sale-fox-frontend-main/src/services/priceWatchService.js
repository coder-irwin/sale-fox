// Price-drop alert API calls (backend: price_watch.py)
import { UNIFIED_API_BASE } from "./scrapersConfig";

export const WATCHABLE_STORES = new Set(["amazon", "flipkart", "croma", "jiomart", "reliance"]);

async function call(path, options = {}) {
  const res = await fetch(`${UNIFIED_API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    signal: AbortSignal.timeout(10000),
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.message || `Server returned ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return data;
}

// Explicit match only. (offersService.normalizeChannelKey falls back to "jiomart" for unknown
// stores, which would watch the wrong site.) Returns "" when the store is not recognised.
export function storeKeyFor(product) {
  const text = `${product.channel || ""} ${product.badgeType || ""}`.toLowerCase();
  if (text.includes("jiomart") || text.includes("jio mart")) return "jiomart";
  if (text.includes("reliance")) return "reliance";
  if (text.includes("flipkart")) return "flipkart";
  if (text.includes("amazon")) return "amazon";
  if (text.includes("croma")) return "croma";
  return "";
}

export const addPriceWatch = (product) => {
  if (!WATCHABLE_STORES.has(storeKeyFor(product))) {
    return Promise.reject(new Error("Price alerts work for Amazon, Flipkart, Croma, JioMart and Reliance Digital."));
  }
  return call("/price-watch", {
    method: "POST",
    body: JSON.stringify({
      store: storeKeyFor(product),
      product_url: product.url,
      title: product.name || product.title,
      price: product.priceNum || product.price,
    }),
  });
};

export const listPriceWatches = () => call("/price-watch");
export const updatePriceWatch = (id, conditions) =>
  call(`/price-watch/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(conditions) });
export const removePriceWatch = (id) => call(`/price-watch/${encodeURIComponent(id)}`, { method: "DELETE" });
export const checkPricesNow = () => call("/price-watch/check", { method: "POST", body: "{}" });
export const listPriceAlerts = () => call("/price-alerts");
export const markPriceAlertsRead = () => call("/price-alerts/read", { method: "POST", body: "{}" });
