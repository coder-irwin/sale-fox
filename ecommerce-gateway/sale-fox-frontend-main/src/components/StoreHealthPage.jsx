import { useCallback, useEffect, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";
import "./OrdersPage.css";

const NAMES = { amazon: "Amazon", flipkart: "Flipkart", croma: "Croma", jiomart: "JioMart", reliance: "Reliance Digital" };
const CLASS = { ok: "ok", degraded: "wait", failing: "bad" };
const LABEL = { ok: "OK", degraded: "Degraded", failing: "Failing" };

// Scheduled checks that catch store website changes (layout changes, blocking) before users do.
export default function StoreHealthPage() {
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${UNIFIED_API_BASE}/store-health`, { signal: AbortSignal.timeout(8000) });
      if (!res.ok) throw new Error(`Server returned ${res.status}`);
      setData(await res.json());
    } catch (err) {
      setMessage(`Could not load store health: ${err.message}`);
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(load, 0);
    const timer = setInterval(load, 10000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  const runNow = async () => {
    try {
      const res = await fetch(`${UNIFIED_API_BASE}/store-health/check`, { method: "POST" });
      const body = await res.json();
      setMessage(res.ok ? "Checking all stores now (about 30-60 seconds)…" : body.message || body.error);
      load();
    } catch (err) {
      setMessage(err.message);
    }
  };

  const stores = data?.stores || {};
  return (
    <main className="main-content orders-page">
      <div className="orders-header">
        <div>
          <h2>Store Health</h2>
          <p>
            A real test search and product-page read on every store
            {data?.interval_hours > 0 ? `, automatically every ${data.interval_hours} hours` : ""}. It flags a store
            when its website changes or blocks us, so the scrapers can be updated.
          </p>
        </div>
        <div className="orders-actions">
          <button type="button" className="orders-btn" onClick={load}>Refresh</button>
          <button type="button" className="orders-btn primary" onClick={runNow} disabled={data?.running}>
            {data?.running ? "Checking…" : "Check now"}
          </button>
        </div>
      </div>

      {message && <div className="orders-error" style={{ background: "#eff6ff", color: "#1e40af", borderColor: "#bfdbfe" }}>{message}</div>}
      <p style={{ color: "#4b5563", fontSize: 13 }}>Last check: {data?.checked_at || "not run yet"}</p>

      <div className="orders-table-wrap" style={{ marginBottom: 20 }}>
        <table className="orders-table">
          <thead>
            <tr><th>Store</th><th>Status</th><th>Test search</th><th>Products / with price</th><th>Product page fields</th><th>Reason</th><th>Checked</th></tr>
          </thead>
          <tbody>
            {Object.entries(stores).map(([id, r]) => (
              <tr key={id}>
                <td>{NAMES[id] || id}</td>
                <td><span className={`order-status ${CLASS[r.status] || "muted"}`}>{LABEL[r.status] || r.status}</span></td>
                <td>{r.query}</td>
                <td>{r.products} / {r.with_price}</td>
                <td className="wrap">
                  {r.detail_fields_found?.length ? `found: ${r.detail_fields_found.join(", ")}` : "—"}
                  {r.detail_fields_missing?.length ? ` · missing: ${r.detail_fields_missing.join(", ")}` : ""}
                </td>
                <td className="wrap">{r.reasons?.join(" ") || "—"}</td>
                <td>{r.checked_at}</td>
              </tr>
            ))}
            {!Object.keys(stores).length && (
              <tr><td colSpan={7} className="orders-empty">No check has run yet. Click "Check now".</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <h3 style={{ margin: "0 0 8px" }}>Alerts (a store got worse)</h3>
      <div className="orders-table-wrap">
        <table className="orders-table">
          <thead><tr><th>Time</th><th>Store</th><th>Change</th><th>Reason</th><th>Email</th></tr></thead>
          <tbody>
            {(data?.alerts || []).map((a, i) => (
              <tr key={i}>
                <td>{a.time}</td><td>{NAMES[a.store] || a.store}</td>
                <td>{LABEL[a.from] || a.from} → <strong>{LABEL[a.to] || a.to}</strong></td>
                <td className="wrap">{(a.reasons || []).join(" ")}</td><td>{a.notified || "—"}</td>
              </tr>
            ))}
            {!(data?.alerts || []).length && <tr><td colSpan={5} className="orders-empty">No alerts.</td></tr>}
          </tbody>
        </table>
      </div>
    </main>
  );
}
