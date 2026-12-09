import { useCallback, useEffect, useMemo, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";
import "./OrdersPage.css";

const COLUMNS = [
  { key: "recorded_at", label: "Time" },
  { key: "store", label: "Platform" },
  { key: "account", label: "Account" },
  { key: "login_email", label: "Email ID" },
  { key: "gst_number", label: "GST" },
  { key: "delivery_address", label: "Address" },
  { key: "product_name", label: "Product" },
  { key: "quantity", label: "Qty" },
  { key: "unit_price", label: "Unit price" },
  { key: "total_amount", label: "Total" },
  { key: "payment_method", label: "Payment" },
  { key: "order_id", label: "Order ID" },
  { key: "status", label: "Status" },
  { key: "_tracking", label: "Tracking (live)" },
  { key: "details", label: "Details" },
  { key: "_manage", label: "Cancel / manage" },
];

// The store's own "My Orders" page, where an order is cancelled (signed in with that row's ID / browser profile).
const MANAGE_URLS = {
  Flipkart: "https://www.flipkart.com/account/orders",
  Amazon: "https://www.amazon.in/gp/css/order-history",
  JioMart: "https://www.jiomart.com/profile/orders",
  Croma: "https://www.croma.com/my-account/orders",
  "Reliance Digital": "https://www.reliancedigital.in/c/order/tracking",
};

const STATUS_CLASS = {
  Confirmed: "ok",
  "Awaiting confirmation": "wait",
  "Awaiting UPI payment": "wait",
  "Not placed": "muted",
  Stopped: "muted",
  Failed: "bad",
  Cancelled: "muted",
  "Cancellation requested": "wait",
  "COD not available": "wait",
  "Awaiting bank login": "wait",
  "Card check passed": "ok",
};

const PAGE_SIZE = 50;
const money = (v) => (typeof v === "number" && v > 0 ? `₹${v.toLocaleString("en-IN", { maximumFractionDigits: 2 })}` : "—");

export default function OrdersPage() {
  const [orders, setOrders] = useState([]);
  const [confirmCancel, setConfirmCancel] = useState("");  // order_id waiting for 'Confirm cancel'
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [onlyReal, setOnlyReal] = useState(false);  // hide test runs (stopped / failed / no Order ID)
  const [store, setStore] = useState("all");
  const [status, setStatus] = useState("all");
  const [text, setText] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [sort, setSort] = useState({ key: "recorded_at", dir: "desc" });
  const [page, setPage] = useState(0);
  const [reveal, setReveal] = useState(false);  // personal data shown in full (audited on the server)
  const [detail, setDetail] = useState(null);   // {row, events}

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${UNIFIED_API_BASE}/orders${reveal ? "?reveal=1" : ""}`, { signal: AbortSignal.timeout(8000) });
      if (!res.ok) throw new Error(`Server returned ${res.status}`);
      const data = await res.json();
      setOrders(Array.isArray(data.orders) ? data.orders : []);
      setError("");
    } catch (err) {
      setError(`Could not load orders: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, [reveal]);

  useEffect(() => {
    const first = setTimeout(load, 0); // first load on the next tick, then every 10 s
    const timer = setInterval(load, 10000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  const stores = useMemo(() => [...new Set(orders.map((o) => o.store).filter(Boolean))].sort(), [orders]);
  const statuses = useMemo(() => [...new Set(orders.map((o) => o.status).filter(Boolean))].sort(), [orders]);

  const visible = useMemo(() => {
    const needle = text.trim().toLowerCase();
    return orders.filter(
      (o) =>
        (!onlyReal || Boolean(o.order_id)) &&
        (store === "all" || o.store === store) &&
        (status === "all" || o.status === status) &&
        (!needle || COLUMNS.some((c) => String(o[c.key] || "").toLowerCase().includes(needle))) &&
        (!from || (o.recorded_at || "").slice(0, 10) >= from) &&
        (!to || (o.recorded_at || "").slice(0, 10) <= to)
    ).sort((a, b) => {
      const x = a[sort.key] ?? "", y = b[sort.key] ?? "";
      const cmp = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
      return sort.dir === "asc" ? cmp : -cmp;
    });
  }, [orders, store, status, text, onlyReal, from, to, sort]);
  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const pageRows = visible.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const sortBy = (key) => {
    if (key.startsWith("_")) return;
    setSort((s) => ({ key, dir: s.key === key && s.dir === "desc" ? "asc" : "desc" }));
  };
  const openDetail = async (o) => {
    const ev = await fetch(`${UNIFIED_API_BASE}/orders/${o.row_id}/events`).then((r) => r.json()).catch(() => ({ events: [] }));
    setDetail({ row: o, events: ev.events || [] });
  };

  const confirmed = orders.filter((o) => o.status === "Confirmed").length;
  const waiting = orders.filter((o) => (o.status || "").startsWith("Awaiting")).length;
  const failed = orders.filter((o) => o.status === "Failed").length;

  return (
    <main className="main-content orders-page">
      <div className="orders-header">
        <div>
          <h2>Order Tracking</h2>
          <p>Every checkout run from this dashboard: confirmed, waiting, not placed, failed or stopped. Tracking is read from the store's own My Orders page every 3 hours (or with Refresh tracking).</p>
        </div>
        <div className="orders-actions">
          <button type="button" className="orders-btn" onClick={load}>Refresh</button>
          <button
            type="button"
            className="orders-btn"
            title="Read each order's current status from the store's My Orders page (uses that order's logged-in profile)"
            onClick={async () => {
              await fetch(`${UNIFIED_API_BASE}/orders/tracking/refresh`, { method: "POST" });
              setTimeout(load, 20000);
            }}
          >
            Refresh tracking
          </button>
          <a className="orders-btn primary" href={`${UNIFIED_API_BASE}/orders/export.csv`} download>
            Export to Excel (CSV)
          </a>
        </div>
      </div>

      <div className="orders-stats">
        <div><strong>{orders.length}</strong><span>Total runs</span></div>
        <div className="ok"><strong>{confirmed}</strong><span>Confirmed</span></div>
        <div className="wait"><strong>{waiting}</strong><span>Awaiting</span></div>
        <div className="bad"><strong>{failed}</strong><span>Failed</span></div>
      </div>

      <div className="orders-filters">
        <label className="orders-toggle" title="Show only orders that were actually placed on a store (have an Order ID)">
          <input type="checkbox" checked={onlyReal} onChange={(e) => setOnlyReal(e.target.checked)} /> Placed orders only
        </label>
        <select value={store} onChange={(e) => setStore(e.target.value)} aria-label="Filter by platform">
          <option value="all">All platforms</option>
          {stores.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
          <option value="all">All statuses</option>
          {statuses.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <input
          type="search"
          placeholder="Search order ID, email, GST, product…"
          value={text}
          onChange={(e) => { setText(e.target.value); setPage(0); }}
          aria-label="Search orders"
        />
        <label className="orders-toggle">From <input type="date" value={from} onChange={(e) => { setFrom(e.target.value); setPage(0); }} aria-label="From date" /></label>
        <label className="orders-toggle">To <input type="date" value={to} onChange={(e) => { setTo(e.target.value); setPage(0); }} aria-label="To date" /></label>
        <label className="orders-toggle" title="Show login IDs and addresses in full (recorded in the audit log)">
          <input type="checkbox" checked={reveal} onChange={(e) => setReveal(e.target.checked)} /> Show personal data
        </label>
      </div>

      {detail && (
        <div className="orders-detail" role="dialog" aria-label="Order detail">
          <button type="button" className="orders-btn" style={{ float: "right" }} onClick={() => setDetail(null)}>Close</button>
          <h3>{detail.row.store} · {detail.row.order_id || "no Order ID"} · {detail.row.status}</h3>
          <dl>
            {["recorded_at", "account", "login_email", "gst_number", "delivery_address", "product_name", "quantity", "unit_price",
              "total_amount", "payment_method", "batch", "status_title", "details"].map((k) => (
              <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd>{["unit_price", "total_amount"].includes(k) ? money(detail.row[k]) : detail.row[k] || "—"}</dd></div>
            ))}
          </dl>
          <h4>History</h4>
          <ol>{detail.events.map((e, i) => <li key={i}><code>{e.at}</code> {e.event} {e.detail ? `· ${e.detail}` : ""}</li>)}</ol>
        </div>
      )}

      {error && <div className="orders-error">{error}</div>}
      {notice && <div className="orders-notice" role="status" style={{ padding: "8px 12px", background: "#ecfdf5", color: "#065f46", borderRadius: 6, margin: "8px 0" }}>{notice}</div>}

      <div className="orders-table-wrap">
        <table className="orders-table">
          <thead>
            <tr>
              <th>#</th>
              {COLUMNS.map((c) => (
                <th key={c.key} onClick={() => sortBy(c.key)} style={{ cursor: c.key.startsWith("_") ? "default" : "pointer" }}
                    title={c.key.startsWith("_") ? "" : "Sort"}>
                  {c.label}{sort.key === c.key ? (sort.dir === "asc" ? " ▲" : " ▼") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {pageRows.map((o, i) => (
              <tr key={`${o.recorded_at}-${i}`}>
                <td><button type="button" className="orders-link" onClick={() => openDetail(o)} title="Order detail">{visible.length - page * PAGE_SIZE - i}</button></td>
                {COLUMNS.map((c) => (
                  <td key={c.key} className={c.key === "details" || c.key === "delivery_address" ? "wrap" : ""}>
                    {c.key === "status" ? (
                      <span className={`order-status ${STATUS_CLASS[o.status] || "muted"}`}>{o.status || "—"}</span>
                    ) : c.key === "_tracking" ? (
                      o.tracking_stage ? (
                        <span title={`Checked ${o.tracking_checked_at}`}>
                          <strong>{o.tracking_stage}</strong>
                          {o.tracking_detail ? <><br /><small>{o.tracking_detail}</small></> : null}
                          <br /><small style={{ color: "#6b7280" }}>checked {o.tracking_checked_at}</small>
                        </span>
                      ) : o.order_id ? "Not checked yet" : "—"
                    ) : c.key === "_manage" ? (
                      o.cancel_state?.state === "running" ? (
                        <small>Cancelling… {o.cancel_state.message}</small>
                      ) : o.order_id && ["Flipkart", "Amazon", "JioMart", "Croma"].includes(o.store) && o.status === "Confirmed" ? (
                        <span>
                          {confirmCancel === o.order_id ? (
                            <>
                              <button
                                type="button"
                                className="orders-btn"
                                style={{ background: "#b91c1c", color: "#fff" }}
                                onClick={async () => {
                                  setConfirmCancel("");
                                  const res = await fetch(`${UNIFIED_API_BASE}/orders/cancel`, {
                                    method: "POST",
                                    headers: { "Content-Type": "application/json" },
                                    body: JSON.stringify({ recorded_at: o.recorded_at, store: o.store, confirm: true }),
                                  });
                                  const data = await res.json();
                                  if (!res.ok) setError(data.error || "Could not start the cancellation.");
                                  load();
                                }}
                              >
                                Confirm cancel on {o.store}
                              </button>{" "}
                              <button type="button" className="orders-btn" onClick={() => setConfirmCancel("")}>Keep order</button>
                            </>
                          ) : (
                            <button type="button" className="orders-btn" onClick={() => setConfirmCancel(o.order_id)}>Cancel order</button>
                          )}
                          {o.cancel_state?.state === "error" ? <><br /><small style={{ color: "#b91c1c" }}>{o.cancel_state.message}</small></> : null}
                          <br />
                          <a href={MANAGE_URLS[o.store]} target="_blank" rel="noopener noreferrer">Open {o.store} orders ↗</a>
                        </span>
                      ) : o.order_id && /\bdelivered\b/i.test(`${o.tracking_stage} ${o.status}`) && !/not delivered|undelivered/i.test(`${o.tracking_stage} ${o.status}`) ? (
                        <span>
                          <button
                            type="button"
                            className="orders-btn"
                            title={`Opens ${o.store} order ${o.order_id} in profile ${o.account}'s window on the second screen; choose item, reason and pickup there`}
                            onClick={async () => {
                              const res = await fetch(`${UNIFIED_API_BASE}/orders/return`, {
                                method: "POST",
                                headers: { "Content-Type": "application/json" },
                                body: JSON.stringify({ recorded_at: o.recorded_at, store: o.store }),
                              });
                              const data = await res.json().catch(() => ({}));
                              setError(res.ok ? "" : data.error || "Could not open the return page.");
                              if (res.ok) setNotice(`Return page for ${o.order_id} opened on the second screen: finish the return there.`);
                            }}
                          >
                            Return order
                          </button>
                        </span>
                      ) : MANAGE_URLS[o.store] && ["Confirmed", "Awaiting confirmation"].includes(o.status) ? (
                        <a href={MANAGE_URLS[o.store]} target="_blank" rel="noopener noreferrer"
                           title={`Open ${o.store} My Orders (profile ${o.account}) to cancel${o.order_id ? ` ${o.order_id}` : ""}`}>
                          Open {o.store} orders ↗
                        </a>
                      ) : "—"
                    ) : c.key === "unit_price" || c.key === "total_amount" ? (
                      money(o[c.key])
                    ) : c.key === "product_name" && o.product_url ? (
                      <a href={o.product_url} target="_blank" rel="noopener noreferrer">{o.product_name}</a>
                    ) : (
                      o[c.key] || "—"
                    )}
                  </td>
                ))}
              </tr>
            ))}
            {!loading && visible.length === 0 && (
              <tr>
                <td colSpan={COLUMNS.length + 1} className="orders-empty">
                  {orders.length === 0
                    ? "No checkout runs yet. Orders appear here as soon as a checkout finishes or stops."
                    : "No orders match these filters."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="orders-pager">
        <button type="button" className="orders-btn" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>‹ Prev</button>
        <span>Page {page + 1} of {pages} · {visible.length} rows</span>
        <button type="button" className="orders-btn" disabled={page >= pages - 1} onClick={() => setPage((p) => p + 1)}>Next ›</button>
      </div>
    </main>
  );
}
