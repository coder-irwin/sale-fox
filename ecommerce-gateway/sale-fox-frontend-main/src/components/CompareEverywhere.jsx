import { useEffect, useMemo, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";
import { normalizeChannelKey } from "../services/offersService";
import "./CompareEverywhere.css";

// One click on any product: the same model on all 10 stores, every storage and colour (backend
// compare_everywhere.py), then every bank / card / cashback / EMI offer and GST for each store's listing.
const ORDERING = new Set(["flipkart", "amazon", "croma", "jiomart", "reliance"]); // the 5 stores with checkout
const OFFER_STORES = new Set(["flipkart", "amazon", "croma", "jiomart", "reliance"]);
const STATUS = {
  SUCCESS: "sells this model",
  NO_MATCH: "does not list this exact model",
  RELATED_ONLY: "only other models",
  BLOCKED_BY_STORE: "store blocked the check",
  STORE_NOT_REACHABLE: "store not reachable",
  RATE_LIMITED: "store asked us to slow down",
  TEMPORARY_ERROR: "store error, try again",
  PARSE_ERROR: "store page changed",
  TIMEOUT: "no answer in time",
  ERROR: "error",
};
const inr = (n) => (n || n === 0 ? `₹${Math.round(n).toLocaleString("en-IN")}` : "—");
const gb = (g) => (!g ? "size n/a" : g >= 1024 ? `${g / 1024} TB` : `${g} GB`);

export default function CompareEverywhere({ product, onClose, onOrder }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [storage, setStorage] = useState(null);
  const [offers, setOffers] = useState({}); // store -> breakdown
  const [offersLoading, setOffersLoading] = useState(false);
  const [openOffers, setOpenOffers] = useState(null);
  const title = product?.name || product?.title || "";
  const store = normalizeChannelKey(product?.channel || product?.badgeType || product?.seller);

  const load = (refresh = false) => {
    setData(null);
    setError("");
    setOffers({});
    fetch(`${UNIFIED_API_BASE}/compare-everywhere`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, store, refresh }),
      signal: AbortSignal.timeout(150000),
    })
      .then((r) => r.json())
      .then((d) => {
        if (d.error) throw new Error(d.error);
        setData(d);
        const own = d.target?.storage_gb;
        setStorage(d.variants?.includes(own) ? own : d.variants?.[0] ?? null);
      })
      .catch((e) => setError(`Could not compare: ${e.message}`));
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => load(false), [title, store]);

  // per store: listings of the chosen storage (cheapest first) and the other storages it sells
  const rows = useMemo(() => {
    if (!data) return [];
    return data.stores
      .map((s) => {
        const chosen = s.listings.filter((l) => (l.storage_gb || 0) === (storage || 0)).sort((a, b) => a.price - b.price);
        const otherSizes = [...new Set(s.listings.map((l) => l.storage_gb || 0))].filter((g) => g !== (storage || 0));
        return { ...s, chosen, best: chosen[0] || null, otherSizes };
      })
      .sort((a, b) => (a.best ? a.best.price : Infinity) - (b.best ? b.best.price : Infinity));
  }, [data, storage]);
  const cheapest = rows.find((r) => r.best)?.best?.price;

  const loadOffers = (refresh = false) => {
    const items = rows
      .filter((r) => r.best && OFFER_STORES.has(r.store))
      .map((r) => ({ store: r.store, url: r.best.url, price: r.best.price, title: r.best.title }));
    if (!items.length) return;
    setOffersLoading(true);
    fetch(`${UNIFIED_API_BASE}/offers/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items, refresh }),
      signal: AbortSignal.timeout(180000),
    })
      .then((r) => r.json())
      .then((d) => {
        const map = {};
        (d.results || []).forEach((res) => (map[res.store] = res));
        setOffers(map);
      })
      .finally(() => setOffersLoading(false));
  };

  // Start reading offers & GST as soon as the comparison is on screen (it was only on click: 60-95 s wait). The
  // backend reads the stores in parallel and caches each listing for 15 min, so the button is usually instant.
  const offersKey = data ? `${data.checked_at}|${storage}` : "";
  useEffect(() => {
    if (offersKey && rows.some((r) => r.best && OFFER_STORES.has(r.store))) loadOffers(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offersKey]);

  return (
    <div className="ce-overlay" onClick={onClose}>
      <div className="ce-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Compare on all stores">
        <div className="ce-head">
          <div>
            <div className="ce-kicker">Compare on all 10 stores</div>
            <h2 className="ce-title">{data?.target ? productName(data, title) : title}</h2>
            {data && (
              <div className="ce-sub">
                Searched “{data.query}” on every store · exact model only (no FE / Ultra / refurbished / accessories) ·
                read {data.checked_at?.slice(11, 16)}{data.from_cache ? " (cached)" : ""} · {data.stores_with_model} of 10 stores sell it
              </div>
            )}
          </div>
          <button type="button" className="ce-close" onClick={onClose} aria-label="Close">✕</button>
        </div>

        {!data && !error && (
          <div className="ce-loading">
            <span className="ce-spinner" /> Searching this model on Amazon, Flipkart, Croma, JioMart, Reliance, Samsung,
            Apple, vivo, OPPO and Mi… (6–20 s)
          </div>
        )}
        {error && <div className="ce-error">{error} <button type="button" onClick={() => load(true)}>Try again</button></div>}

        {data && (
          <>
            <div className="ce-toolbar">
              <span>Storage:</span>
              {data.variants.map((g) => (
                <button key={g} type="button" className={`ce-chip ${g === storage ? "on" : ""}`} onClick={() => setStorage(g)}>
                  {gb(g)} {data.best?.[String(Math.round(g))] && <small>from {inr(data.best[String(Math.round(g))].price)}</small>}
                </button>
              ))}
              <span className="ce-spacer" />
              <button type="button" className="ce-action" onClick={() => loadOffers(Object.keys(offers).length > 0)} disabled={offersLoading}>
                {offersLoading ? "Reading every offer…" : Object.keys(offers).length ? "↻ Re-read offers & GST" : "Show all bank offers & GST"}
              </button>
              <button type="button" className="ce-action ghost" onClick={() => load(true)}>↻ Refresh prices</button>
            </div>

            <table className="ce-table">
              <thead>
                <tr>
                  <th>Store</th>
                  <th>Price ({gb(storage)})</th>
                  <th>Colours & prices</th>
                  <th>Best with an offer</th>
                  <th>GST invoice</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const off = offers[r.store];
                  return (
                    <tr key={r.store} className={r.best ? (r.best.price === cheapest ? "ce-best" : "") : "ce-missing"}>
                      <td>
                        <strong>{r.name}</strong>
                        <div className="ce-small">{r.best ? `${r.chosen.length} listing${r.chosen.length > 1 ? "s" : ""}` : STATUS[r.status] || r.status}</div>
                      </td>
                      {r.best ? (
                        <>
                          <td>
                            <div className="ce-price">{inr(r.best.price)}</div>
                            {r.best.mrp && r.best.mrp > r.best.price && <div className="ce-small ce-mrp">MRP {inr(r.best.mrp)}</div>}
                            {r.best.price === cheapest && <div className="ce-tag">Lowest</div>}
                            {r.otherSizes.length > 0 && <div className="ce-small">also {r.otherSizes.map(gb).join(", ")}</div>}
                          </td>
                          <td>
                            <div className="ce-colours">
                              {r.chosen.map((l) => (
                                <a key={l.url + l.colour} href={l.url} target="_blank" rel="noreferrer" className="ce-colour" title={l.title}>
                                  {l.colour || "colour n/a"} <b>{inr(l.price)}</b>
                                  {l.in_stock === false && <em> out of stock</em>}
                                </a>
                              ))}
                            </div>
                          </td>
                          <td>
                            {!OFFER_STORES.has(r.store) ? (
                              <span className="ce-small">listed price only (brand store)</span>
                            ) : off ? (
                              <OfferCell off={off} open={openOffers === r.store} onToggle={() => setOpenOffers(openOffers === r.store ? null : r.store)} />
                            ) : (
                              <span className="ce-small">{offersLoading ? "reading…" : "press “Show all bank offers”"}</span>
                            )}
                          </td>
                          <td className="ce-small">{gstText(off?.gst)}</td>
                          <td>
                            <a className="ce-link" href={r.best.url} target="_blank" rel="noreferrer">Open ↗</a>
                            {ORDERING.has(r.store) && onOrder && (
                              <button type="button" className="ce-order" onClick={() => onOrder({ ...product, name: r.best.title, title: r.best.title, url: r.best.url, price: inr(r.best.price), priceNum: r.best.price, channel: r.store })}>
                                Order
                              </button>
                            )}
                          </td>
                        </>
                      ) : (
                        <td colSpan={5} className="ce-small">
                          {r.listings.length ? `sells it only in ${r.otherSizes.map(gb).join(", ")}` : `${r.name}: ${r.reason || STATUS[r.status] || r.status}`}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {openOffers && offers[openOffers] && (
              <div className="ce-offers">
                <div className="ce-offers-head">
                  All offers on {data.stores.find((s) => s.store === openOffers)?.name} ({offers[openOffers].offers.length}) · read{" "}
                  {offers[openOffers].fetched_at?.slice(11, 16)} · {offers[openOffers].source}
                </div>
                <table className="ce-table small">
                  <thead><tr><th>Bank / card</th><th>Type</th><th>Saving</th><th>Price after</th><th>Who / conditions</th></tr></thead>
                  <tbody>
                    {offers[openOffers].offers.map((o, i) => (
                      <tr key={i}>
                        <td>{[o.bank, o.card].filter(Boolean).join(" · ") || o.type}</td>
                        <td>{o.kind}</td>
                        <td>{o.saving ? `−${inr(o.saving)}` : "—"}</td>
                        <td>{o.price_after ? inr(o.price_after) : "—"}</td>
                        <td className="ce-small">{o.eligibility}{o.note ? ` · ${o.note}` : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="ce-foot">
              Prices are read live from each store; offers and GST from each store's product page. Exact model only:
              listings for other models, refurbished units and accessories are left out. Final amounts are confirmed by the
              store at checkout.
            </p>
          </>
        )}
      </div>
    </div>
  );
}

function productName(data, fallback) {
  const t = data.target;
  if (t?.name) return t.name; // one name for the model everywhere (backend product_identity.display_name)
  const words = (data.query || "").split(" ").map((w) => (w === "iphone" ? "iPhone" : /^[a-z]\d/.test(w) ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)));
  return words.join(" ") + (t.refurbished ? " (refurbished)" : "") || fallback;
}

function OfferCell({ off, open, onToggle }) {
  if (off.error) return <span className="ce-small">offers not read: {String(off.error).slice(0, 80)}</span>;
  const n = off.offers?.length || 0;
  return (
    <div>
      {off.best ? (
        <>
          <div className="ce-price small">{inr(off.best.price)}</div>
          <div className="ce-small">−{inr(off.best.saving)} · {off.best.eligibility}</div>
        </>
      ) : (
        <div className="ce-small">{n ? "no offer applies as a price cut" : off.note || "no bank offers on the page"}</div>
      )}
      {n > 0 && (
        <button type="button" className="ce-linkbtn" onClick={onToggle}>
          {open ? "Hide" : `All ${n} offers`}
        </button>
      )}
    </div>
  );
}

function gstText(gst) {
  if (!gst) return "—";
  if (gst.available === true) return `✅ GST invoice (${gst.verified || gst.how})`;
  if (gst.available === false) return `❌ no GST invoice (${gst.verified || gst.how})`;
  return gst.how || "not checked";
}
