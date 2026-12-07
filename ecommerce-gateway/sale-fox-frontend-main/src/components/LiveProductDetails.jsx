import { useEffect, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";
import { storeKeyFor } from "../services/priceWatchService";

const STORE_NAMES = { amazon: "Amazon", flipkart: "Flipkart", jiomart: "JioMart", croma: "Croma", reliance: "Reliance Digital" };

const box = { border: "1px solid #e5e7eb", borderRadius: 10, padding: 14, background: "#fff", color: "#111827", marginBottom: 14 };
const muted = { color: "#6b7280" };
const row = { display: "grid", gridTemplateColumns: "170px 1fr", gap: 8, padding: "5px 0", borderBottom: "1px dashed #f1f5f9", fontSize: 14 };

// Live details read from the store's own product page by the backend (/api/product-details).
// Every value is real or shown as "Not available" - nothing is estimated.
export default function LiveProductDetails({ product }) {
  const store = storeKeyFor(product || {});
  const url = product?.url || "";
  const [state, setState] = useState({ loading: true, data: null, error: "" });

  useEffect(() => {
    let active = true;
    if (!store || !/^https?:\/\//.test(url) || /\/(search|searchb|s)(\?|\/|$)/i.test(url)) {
      Promise.resolve().then(() => active && setState({ loading: false, data: null, error: "This listing has no product page link to read details from." }));
      return () => { active = false; };
    }
    const qs = new URLSearchParams({ store, url }).toString();
    fetch(`${UNIFIED_API_BASE}/product-details?${qs}`, { signal: AbortSignal.timeout(60000) })
      .then(async (res) => {
        const body = await res.json();
        if (!res.ok) throw new Error(body.error || `Server returned ${res.status}`);
        if (active) setState({ loading: false, data: body, error: body.error || "" });
      })
      .catch((err) => active && setState({ loading: false, data: null, error: err.message }));
    return () => { active = false; };
  }, [store, url]);

  const storeName = STORE_NAMES[store] || "this store";
  const na = <span style={muted}>Not available from {storeName}</span>;
  const f = state.data?.fields || {};

  return (
    <div style={box} data-testid="live-details">
      <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap", marginBottom: 6 }}>
        <strong>🔎 Live details from {storeName}</strong>
        {state.data && (
          <span style={{ ...muted, fontSize: 12 }}>
            Source: {state.data.source} · fetched {state.data.fetched_at}
          </span>
        )}
      </div>

      {state.loading && <p style={muted}>Reading the {storeName} product page…</p>}
      {!state.loading && state.error && <p style={{ color: "#b45309", fontSize: 13 }}>{state.error}</p>}
      {state.data?.note && <p style={{ ...muted, fontSize: 13 }}>{state.data.note}</p>}

      {state.data && (
        <>
          <div style={row}><span style={muted}>Delivery</span><span>
            {f.delivery ? (
              <>
                {f.delivery.standard}
                {f.delivery.fastest ? <span style={muted}> · fastest: {f.delivery.fastest}</span> : null}
              </>
            ) : na}
          </span></div>
          <div style={row}><span style={muted}>Max quantity per order</span><span>{f.max_quantity ?? na}</span></div>
          <div style={row}><span style={muted}>Colour</span><span>{f.colour || na}</span></div>
          <div style={row}><span style={muted}>Model</span><span>{f.model || na}</span></div>
          <div style={row}><span style={muted}>Seller</span><span>{f.seller || na}</span></div>
          <div style={row}><span style={muted}>Stock</span><span>
            {f.in_stock === true ? "In stock" : f.in_stock === false ? "Out of stock" : na}
          </span></div>

          <div style={{ marginTop: 10 }}>
            <strong style={{ fontSize: 14 }}>Bank offers ({(f.bank_offers || []).length})</strong>
            {(f.bank_offers || []).length ? (
              <ul style={{ margin: "6px 0 0 18px", padding: 0, fontSize: 13 }}>
                {f.bank_offers.map((o, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>
                    <strong>{[o.bank, o.card].filter(Boolean).join(" · ") || o.type}</strong>
                    {o.discount ? <> — <span style={{ color: "#15803d" }}>{o.discount}</span></> : null}
                    <div style={muted}>{o.text}</div>
                  </li>
                ))}
              </ul>
            ) : <div style={{ fontSize: 13 }}>{na}</div>}
          </div>

          {(f.other_offers || []).length > 0 && (
            <div style={{ marginTop: 10 }}>
              <strong style={{ fontSize: 14 }}>Other offers</strong>
              <ul style={{ margin: "6px 0 0 18px", padding: 0, fontSize: 13 }}>
                {f.other_offers.map((o, i) => <li key={i}><strong>{o.type}:</strong> {o.text}</li>)}
              </ul>
            </div>
          )}

          <div style={{ marginTop: 10 }}>
            <strong style={{ fontSize: 14 }}>Specifications</strong>
            {(f.specs || []).length ? (
              <ul style={{ margin: "6px 0 0 18px", padding: 0, fontSize: 13, columns: 2 }}>
                {f.specs.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            ) : <div style={{ fontSize: 13 }}>{na}</div>}
          </div>
        </>
      )}
    </div>
  );
}
