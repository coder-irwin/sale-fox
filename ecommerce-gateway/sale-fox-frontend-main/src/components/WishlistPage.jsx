import { useCallback, useEffect, useState } from "react";
import {
  checkPricesNow,
  listPriceAlerts,
  listPriceWatches,
  updatePriceWatch,
  markPriceAlertsRead,
  removePriceWatch,
} from "../services/priceWatchService";
import "./OrdersPage.css";

const inr = (n) => (typeof n === "number" ? `₹${Math.round(n).toLocaleString("en-IN")}` : "—");

// Price-drop alerts (PRD 3.4): watched products + alerts raised by the backend checker.
function WishlistPage({ onExploreProducts }) {
  const [watches, setWatches] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [checking, setChecking] = useState(false);
  const [intervalMin, setIntervalMin] = useState(null);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const [w, a] = await Promise.all([listPriceWatches(), listPriceAlerts()]);
      setWatches(w.watches || []);
      setChecking(Boolean(w.checking));
      setIntervalMin(w.interval_minutes);
      setAlerts(a.alerts || []);
    } catch (err) {
      setMessage(`Could not load price alerts: ${err.message}`);
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(load, 0); // first load on the next tick, then every 15 s
    const timer = setInterval(load, 15000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  const runCheck = async () => {
    try {
      await checkPricesNow();
      setChecking(true);
      setMessage("Checking prices now. This takes about 10-30 seconds per product.");
    } catch (err) {
      setMessage(err.message);
    }
  };

  const remove = async (id) => {
    try {
      await removePriceWatch(id);
      load();
    } catch (err) {
      setMessage(err.message);
    }
  };

  const markRead = async () => {
    await markPriceAlertsRead().catch(() => {});
    load();
  };

  const unread = alerts.filter((a) => !a.read).length;

  return (
    <main className="main-content orders-page">
      <div className="orders-header">
        <div>
          <h2>Price Alerts</h2>
          <p>
            Click ♡ on any Amazon, Flipkart, Croma, JioMart or Reliance product to watch it.
            {intervalMin > 0 ? ` Prices are re-checked automatically every ${intervalMin} minutes.` : " Automatic checks are off."}
          </p>
        </div>
        <div className="orders-actions">
          <button type="button" className="orders-btn" onClick={load}>Refresh</button>
          <button type="button" className="orders-btn primary" onClick={runCheck} disabled={checking || !watches.length}>
            {checking ? "Checking…" : "Check prices now"}
          </button>
        </div>
      </div>

      {message && <div className="orders-error" style={{ background: "#eff6ff", color: "#1e40af", borderColor: "#bfdbfe" }}>{message}</div>}

      <div className="orders-header" style={{ marginTop: 18 }}>
        <h3 style={{ margin: 0 }}>🔔 Price drops {unread > 0 && <span className="order-status bad">{unread} new</span>}</h3>
        {unread > 0 && <button type="button" className="orders-btn" onClick={markRead}>Mark all as read</button>}
      </div>
      <div className="orders-table-wrap" style={{ margin: "8px 0 24px", maxHeight: "32vh" }}>
        <table className="orders-table">
          <thead>
            <tr><th>Time</th><th>Store</th><th>Product</th><th>Was</th><th>Now</th><th>Drop</th><th>Note</th></tr>
          </thead>
          <tbody>
            {alerts.map((a) => (
              <tr key={a.id} style={a.read ? undefined : { background: "#f0fdf4" }}>
                <td>{a.time}</td>
                <td>{a.store}</td>
                <td className="wrap"><a href={a.product_url} target="_blank" rel="noopener noreferrer">{a.title}</a></td>
                <td>{inr(a.old_price)}</td>
                <td><strong>{inr(a.new_price)}</strong></td>
                <td><span className="order-status ok">-{inr(a.drop_amount)} ({a.drop_percent}%)</span></td>
                <td>{[a.target_reached && "Target reached", a.in_stock === false && "Out of stock", a.notified === "email sent" && "Emailed"].filter(Boolean).join(" • ") || "—"}</td>
              </tr>
            ))}
            {alerts.length === 0 && (
              <tr><td colSpan={7} className="orders-empty">No price drops yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <h3 style={{ margin: "0 0 8px" }}>Watching ({watches.length})</h3>
      <div className="orders-table-wrap">
        <table className="orders-table">
          <thead>
            <tr><th>Store</th><th>Product</th><th>Added at</th><th>Last price</th><th>Lowest seen</th><th>Alert when</th><th>Last checked</th><th>Status</th><th></th></tr>
          </thead>
          <tbody>
            {watches.map((w) => (
              <tr key={w.id}>
                <td>{w.store}</td>
                <td className="wrap"><a href={w.product_url} target="_blank" rel="noopener noreferrer">{w.title}</a></td>
                <td>{inr(w.first_price)}</td>
                <td><strong>{inr(w.last_price)}</strong></td>
                <td>{inr(w.lowest_price)}</td>
                <td><WatchConditions watch={w} onSaved={load} /></td>
                <td>{w.last_checked || "Not yet"}</td>
                <td className="wrap">
                  {w.last_error
                    ? <span className="order-status wait" title={w.last_error}>{w.last_error}</span>
                    : <span className="order-status ok">{w.in_stock === false ? "Out of stock" : "OK"}</span>}
                </td>
                <td><button type="button" className="orders-btn" onClick={() => remove(w.id)}>Remove</button></td>
              </tr>
            ))}
            {watches.length === 0 && (
              <tr>
                <td colSpan={9} className="orders-empty">
                  Nothing watched yet.{" "}
                  <button type="button" className="orders-btn" onClick={onExploreProducts}>Find products</button>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </main>
  );
}

export default WishlistPage;


// Alert conditions for one watch: empty = alert on any drop. Thresholds count from the last alerted price.
function WatchConditions({ watch, onSaved }) {
  const [target, setTarget] = useState(watch.target_price ?? "");
  const [amount, setAmount] = useState(watch.min_drop_amount ?? "");
  const [percent, setPercent] = useState(watch.min_drop_percent ?? "");
  const [msg, setMsg] = useState("");
  const save = async () => {
    try {
      await updatePriceWatch(watch.id, { target_price: target, min_drop_amount: amount, min_drop_percent: percent });
      setMsg("Saved");
      onSaved?.();
    } catch (e) {
      setMsg(e.message);
    }
  };
  const box = { width: 64, fontSize: 11, padding: "2px 4px" };
  return (
    <div style={{ display: "flex", gap: 4, alignItems: "center", flexWrap: "wrap", fontSize: 11 }}>
      ≤₹<input style={box} value={target} onChange={(e) => setTarget(e.target.value)} placeholder="target" aria-label="Target price" />
      −₹<input style={box} value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="any" aria-label="Minimum drop in rupees" />
      −<input style={{ ...box, width: 40 }} value={percent} onChange={(e) => setPercent(e.target.value)} placeholder="any" aria-label="Minimum drop percent" />%
      <button type="button" className="orders-btn" style={{ padding: "2px 6px" }} onClick={save}>Save</button>
      {msg && <span style={{ opacity: 0.7 }}>{msg}</span>}
    </div>
  );
}
