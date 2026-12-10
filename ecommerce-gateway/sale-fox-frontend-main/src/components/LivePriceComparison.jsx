import { useCallback, useEffect, useMemo, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";
import "./LivePriceComparison.css";

// Every price per store, read live from each store's product page:
// listed price, EVERY bank / card / cashback offer with the price after it, best price with an offer,
// GST invoice (verified, never assumed) and the price after GST input credit. One click to order.
// 10 Dec 2026: all 5 stores take orders (rehearsed live). The order window shows each store's own payment methods and
// rules (Croma: no COD; Reliance: no COD on low-value items) while the person fills it in.
const ORDER_STORES = new Set(["flipkart", "amazon", "jiomart", "croma", "reliance"]);
const COD_STORES = new Set(["flipkart", "amazon", "jiomart"]);
const NO_ORDER = {};
const inr = (n) =>
  typeof n === "number" && n > 0 ? `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : "—";

export default function LivePriceComparison({ comparisons = [], onOrder }) {
  const rows = useMemo(() => comparisons.filter((c) => c.available && c.url), [comparisons]);
  // Stores without this model are listed too (greyed), so a missing store is never silently dropped.
  const missing = useMemo(() => comparisons.filter((c) => !c.available), [comparisons]);
  const [state, setState] = useState({ loading: true, results: [], error: "", fetchedAt: "" });
  const [open, setOpen] = useState({});
  const [gstChecks, setGstChecks] = useState({});
  const [gstBusy, setGstBusy] = useState("");

  const load = useCallback(() => {
    if (!rows.length) {
      setState({ loading: false, results: [], error: "", fetchedAt: "" });
      return;
    }
    setState((s) => ({ ...s, loading: true, error: "" }));
    fetch(`${UNIFIED_API_BASE}/offers/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        items: rows.map((c) => ({ store: c.storeId, url: c.url, price: c.listedPriceNum, title: c.matchedTitle })),
      }),
      signal: AbortSignal.timeout(150000),
    })
      .then((r) => r.json())
      .then((d) =>
        setState({ loading: false, results: d.results || [], error: d.error || "", fetchedAt: d.fetched_at || "" })
      )
      .catch((e) => setState({ loading: false, results: [], error: `Could not read live offers: ${e.message}`, fetchedAt: "" }));
  }, [rows]);

  useEffect(() => {
    const t = setTimeout(load, 0);
    return () => clearTimeout(t);
  }, [load]);

  // Poll Flipkart GST checks while one is running
  useEffect(() => {
    if (!gstBusy) return undefined;
    const timer = setInterval(async () => {
      const data = await fetch(`${UNIFIED_API_BASE}/offers/gst-checks`).then((r) => r.json()).catch(() => ({}));
      setGstChecks(data);
      const hit = Object.values(data).find((v) => v && v.running);
      if (!hit) {
        setGstBusy("");
        load();
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [gstBusy, load]);

  const byStore = Object.fromEntries(state.results.map((r) => [r.store, r]));
  const lowest = (pick) => {
    const vals = state.results.map(pick).filter((v) => typeof v === "number" && v > 0);
    return vals.length ? Math.min(...vals) : null;
  };
  const lowListed = lowest((r) => r.listed);
  const lowBest = lowest((r) => r.best?.price);
  const lowGst = lowest((r) => r.gst?.price_ex_gst);

  const startGstCheck = async (c) => {
    setGstBusy(c.storeId);
    const res = await fetch(`${UNIFIED_API_BASE}/offers/gst-check`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ store: c.storeId, url: c.url, title: c.matchedTitle, account: 2 }),
    }).then((r) => r.json()).catch((e) => ({ error: e.message }));
    if (res.error) {
      setGstBusy("");
      setState((s) => ({ ...s, error: res.error }));
    }
  };

  if (!rows.length) {
    return <p className="lpc-note">No store listings found for this model yet: search it to compare live offers.</p>;
  }

  return (
    <div className="lpc">
      <div className="lpc-head">
        <div>
          <strong>Live prices with every offer</strong>
          <span className="lpc-sub">
            {state.loading
              ? `Reading offers from ${rows.length} store page${rows.length > 1 ? "s" : ""}… (about 20 s)`
              : `Read from each store's own product page${state.fetchedAt ? ` at ${state.fetchedAt.slice(11, 16)}` : ""}`}
          </span>
        </div>
        <button type="button" className="lpc-btn" onClick={load} disabled={state.loading}>
          {state.loading ? "Reading…" : "↻ Refresh offers"}
        </button>
      </div>
      {state.error && <p className="lpc-error">{state.error}</p>}

      <table className="lpc-table">
        <thead>
          <tr>
            <th>Store</th>
            <th>Listed</th>
            <th>Best with an offer</th>
            <th>GST invoice</th>
            <th>After GST credit</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => {
            const r = byStore[c.storeId];
            const offers = r?.offers || [];
            const gst = r?.gst || {};
            const live = gstChecks[Object.keys(gstChecks).find((k) => c.url.includes(k))] || null;
            return [
              <tr key={c.storeId} className="lpc-row">
                <td>
                  <span className="lpc-store">{c.icon} {c.storeName}</span>
                  <div className="lpc-title">{c.matchedTitle}</div>
                  <div className="lpc-small">
                    <a href={c.url} target="_blank" rel="noopener noreferrer">store page ↗</a>
                    {r?.fetched_at ? ` · read ${r.fetched_at.slice(11, 16)}` : ""}
                  </div>
                </td>
                <td className={r?.listed === lowListed ? "lpc-low" : ""}>{inr(r?.listed ?? c.listedPriceNum)}</td>
                <td className={r?.best?.price === lowBest ? "lpc-low" : ""}>
                  {state.loading && !r ? "…" : r?.best ? (
                    <>
                      <strong title={r.best.explanation}>{inr(r.best.price)}</strong>
                      <div className="lpc-small" title={r.best.explanation}>
                        −{inr(r.best.saving)}{r.best.kind === "cashback" ? " cashback" : ""} · {r.best.eligibility}
                      </div>
                    </>
                  ) : r?.error ? (
                    <span className="lpc-small">{r.error.slice(0, 80)}</span>
                  ) : (
                    <span className="lpc-small">{r?.note || "No bank offer on this page"}</span>
                  )}
                  {offers.length > 0 && (
                    <button type="button" className="lpc-link" onClick={() => setOpen((o) => ({ ...o, [c.storeId]: !o[c.storeId] }))}>
                      {open[c.storeId] ? "Hide" : `All ${offers.length} offers`}
                    </button>
                  )}
                </td>
                <td>
                  {gst.available === true ? (
                    <span className="lpc-ok" title={gst.verified || ""}>✅ Available</span>
                  ) : gst.available === false ? (
                    <span className="lpc-no" title={gst.verified || ""}>❌ Not offered</span>
                  ) : gst.can_check || gst.running || live?.running ? (
                    <button type="button" className="lpc-btn small" disabled={Boolean(gstBusy)} onClick={() => startGstCheck(c)}>
                      {gstBusy === c.storeId || live?.running ? "Checking at checkout…" : "Verify at checkout"}
                    </button>
                  ) : (
                    <span className="lpc-small">{gst.how || "—"}</span>
                  )}
                  {gst.verified && <div className="lpc-small">{gst.verified}</div>}
                </td>
                <td className={gst.price_ex_gst && gst.price_ex_gst === lowGst ? "lpc-low" : ""}>
                  {gst.price_ex_gst ? (
                    <>
                      {inr(gst.price_ex_gst)}
                      <div className="lpc-small">18% input credit</div>
                    </>
                  ) : "—"}
                </td>
                <td>
                  {onOrder && c.sourceProduct && ORDER_STORES.has(c.storeId) ? (
                    <button type="button" className="lpc-btn order" onClick={() => onOrder(c.sourceProduct)}
                      title={COD_STORES.has(c.storeId) ? "Cash on Delivery, UPI, card or net banking" : "UPI, card or net banking (no Cash on Delivery)"}>
                      Order
                    </button>
                  ) : (
                    <span className="lpc-small">{NO_ORDER[c.storeId] || "View only"}</span>
                  )}
                </td>
              </tr>,
              open[c.storeId] && (
                <tr key={`${c.storeId}-offers`} className="lpc-offers-row">
                  <td colSpan={6}>
                    <table className="lpc-offers">
                      <thead>
                        <tr><th>Bank / card</th><th>Offer</th><th>Saving</th><th>Price after</th><th>Note</th></tr>
                      </thead>
                      <tbody>
                        {offers.map((o, i) => (
                          <tr key={i} className={o.applicable ? "" : "lpc-na"}>
                            <td>{o.bank || "—"}{o.card ? <div className="lpc-small">{o.card}</div> : null}</td>
                            <td className="lpc-small">{(o.text || "").slice(0, 140)}</td>
                            <td>{o.saving ? `−${inr(o.saving)}` : "—"}</td>
                            <td><strong>{o.price_after ? inr(o.price_after) : "—"}</strong></td>
                            <td className="lpc-small">{o.note || (o.applicable ? "instant discount" : "")}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </td>
                </tr>
              ),
            ];
          })}
          {missing.map((c) => (
            <tr key={`${c.storeId}-missing`} className="lpc-row lpc-na">
              <td><span className="lpc-store">{c.icon} {c.storeName}</span></td>
              <td colSpan={5} className="lpc-small">No listing of this exact model in this search (not sold there, or not searched yet).</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="lpc-note">
        Offers are read live from each store's product page; final amounts are confirmed by the store at payment.
        Orders are placed Cash on Delivery, so bank offers are shown for comparison. "After GST credit" is shown only
        where a GST invoice is verified (Amazon: product page; Flipkart: a checkout check that stops before payment).
      </p>
    </div>
  );
}
