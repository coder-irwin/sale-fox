import { useCallback, useEffect, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";
import "./SetupPage.css";

// Admin dashboard (11 Dec 2026): users, every store account and its owner, every order with one-click cancel.
// Backend: /api/admin/* (admin only, security.py) + /api/orders/cancel.
const STORE_NAMES = { amazon: "Amazon", flipkart: "Flipkart", jiomart: "JioMart", croma: "Croma", reliance: "Reliance Digital" };
const TABS = ["Overview", "Users", "Store accounts", "Orders"];

async function api(path, options = {}) {
  const res = await fetch(`${UNIFIED_API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(60000), ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Server returned ${res.status}`);
  return data;
}

export default function AdminPage() {
  const [data, setData] = useState(null);
  const [tab, setTab] = useState("Overview");
  const [msg, setMsg] = useState(null);
  const [newUser, setNewUser] = useState({ username: "", password: "" });
  const [confirm, setConfirm] = useState("");

  const load = useCallback(async () => {
    try {
      setData(await api("/admin/overview"));
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const run = async (fn, okText) => {
    setMsg(null);
    try {
      await fn();
      setMsg({ kind: "ok", text: okText });
      load();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  };
  const owners = ["admin", ...(data?.users || []).filter((u) => !u.disabled).map((u) => u.username)];

  return (
    <main className="main-content setup-page" data-testid="admin-page">
      <div className="setup-hero">
        <div>
          <h2>Admin dashboard</h2>
          <p>Every user, store account and order in one place. Clients see only their own accounts and orders.</p>
        </div>
        <button type="button" className="btn" onClick={load}>Refresh</button>
      </div>
      <nav className="setup-steps">
        {TABS.map((t) => (
          <button key={t} type="button" className={`setup-step ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>{t}</button>
        ))}
      </nav>
      {msg && <div className={`setup-msg ${msg.kind}`} role="status">{msg.text}</div>}
      {!data && !msg && <p>Loading…</p>}

      {data && tab === "Overview" && (
        <div className="setup-card">
          <h3>Orders per user</h3>
          <div className="setup-grid">
            {Object.entries(data.orders_by_owner).map(([who, s]) => (
              <div key={who} className="card-item">
                <strong>{who}</strong>
                <span>{s.orders} orders · {s.confirmed} confirmed · {s.cancelled} cancelled</span>
              </div>
            ))}
          </div>
          <p style={{ marginTop: 14 }}>{data.users.length} user(s) ·{" "}
            {Object.values(data.stores).reduce((n, rows) => n + rows.length, 0)} store accounts ·{" "}
            {Object.values(data.stores).reduce((n, rows) => n + rows.filter((r) => r.signin?.signed_in).length, 0)} signed in on this server
          </p>
        </div>
      )}

      {data && tab === "Users" && (
        <div className="setup-card">
          <h3>Users</h3>
          <p>Create a login for each client. They sign in with username + password and set up their own store accounts.</p>
          <div className="setup-grid" style={{ alignItems: "end" }}>
            <div className="setup-field"><label>Username</label>
              <input value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value.toLowerCase().trim() })} placeholder="e.g. client1" /></div>
            <div className="setup-field"><label>Password (8+ characters)</label>
              <input type="password" autoComplete="new-password" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} /></div>
            <button type="button" className="btn primary" disabled={!newUser.username || newUser.password.length < 8}
              onClick={() => run(() => api("/admin/users", { method: "POST", body: JSON.stringify(newUser) }).then(() => setNewUser({ username: "", password: "" })),
                `User ${newUser.username} created.`)}>Create client user</button>
          </div>
          <table className="admin-table" style={{ width: "100%", marginTop: 16, borderCollapse: "collapse" }}>
            <thead><tr><th>User</th><th>Role</th><th>Created</th><th>Status</th><th /></tr></thead>
            <tbody>
              {data.users.map((u) => (
                <tr key={u.username}>
                  <td>{u.username}</td><td>{u.role}</td><td>{u.created_at}</td>
                  <td><span className={`badge ${u.disabled ? "bad" : "ok"}`}>{u.disabled ? "Disabled" : "Active"}</span></td>
                  <td style={{ textAlign: "right" }}>
                    <button type="button" className="btn small" onClick={() => {
                      const pw = window.prompt(`New password for ${u.username} (8+ characters)`);
                      if (pw) run(() => api(`/admin/users/${u.username}`, { method: "POST", body: JSON.stringify({ password: pw }) }), `Password changed for ${u.username}.`);
                    }}>Reset password</button>{" "}
                    <button type="button" className="btn small" onClick={() => run(() => api(`/admin/users/${u.username}`,
                      { method: "POST", body: JSON.stringify({ disabled: !u.disabled }) }), `${u.username} ${u.disabled ? "enabled" : "disabled"}.`)}>
                      {u.disabled ? "Enable" : "Disable"}</button>
                  </td>
                </tr>
              ))}
              {!data.users.length && <tr><td colSpan={5}>No client users yet.</td></tr>}
            </tbody>
          </table>
        </div>
      )}

      {data && tab === "Store accounts" && (
        <div className="setup-card">
          <h3>Store accounts</h3>
          <p>Who owns each account (clients can only use their own). Sign-ins are done in Account Setup.</p>
          <table className="admin-table" style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr><th>Store</th><th>Profile</th><th>Name</th><th>Login</th><th>GSTIN</th><th>Signed in</th><th>Owner</th></tr></thead>
            <tbody>
              {Object.entries(data.stores).flatMap(([store, rows]) => rows.map((r) => (
                <tr key={`${store}-${r.account}`}>
                  <td>{STORE_NAMES[store]}</td><td>{r.account}</td><td>{r.label}</td><td>{r.login || "—"}</td><td>{r.gst_number || "—"}</td>
                  <td><span className={`badge ${r.signin?.signed_in ? "ok" : r.signin?.checked_at ? "bad" : "none"}`}>
                    {r.signin?.signed_in ? "Yes" : r.signin?.checked_at ? "No" : "Not checked"}</span></td>
                  <td>
                    <select value={r.owner} onChange={(e) => run(() => api("/admin/accounts/owner",
                      { method: "POST", body: JSON.stringify({ store, account: r.account, owner: e.target.value }) }),
                      `${STORE_NAMES[store]} profile ${r.account} now belongs to ${e.target.value}.`)}>
                      {[...new Set([...owners, r.owner])].map((o) => <option key={o} value={o}>{o}</option>)}
                    </select>
                  </td>
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      )}

      {data && tab === "Orders" && (
        <div className="setup-card">
          <h3>Orders (latest 60)</h3>
          <p>One-click cancel on the store (Amazon, Flipkart, JioMart, Croma) for confirmed orders.</p>
          <table className="admin-table" style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr><th>When</th><th>User</th><th>Store</th><th>Product</th><th>Status</th><th>Order ID</th><th>Total</th><th /></tr></thead>
            <tbody>
              {data.recent_orders.map((o) => {
                const canCancel = o.order_id && o.status === "Confirmed" && data.cancellable_stores.includes(o.store);
                return (
                  <tr key={o.id}>
                    <td>{o.recorded_at}</td><td>{o.owner}</td><td>{o.store} · p{o.account}</td>
                    <td style={{ maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={o.product_name}>{o.product_name}</td>
                    <td>{o.cancel_state?.state === "running" ? "Cancelling…" : o.status}</td><td>{o.order_id || "—"}</td>
                    <td>{o.total_amount ? `₹${Number(o.total_amount).toLocaleString("en-IN")}` : "—"}</td>
                    <td style={{ textAlign: "right" }}>
                      {canCancel && (confirm === o.order_id ? (
                        <>
                          <button type="button" className="btn small" style={{ background: "#b91c1c", color: "#fff", borderColor: "#b91c1c" }}
                            onClick={() => { setConfirm(""); run(() => api("/orders/cancel", { method: "POST",
                              body: JSON.stringify({ recorded_at: o.recorded_at, store: o.store, confirm: true }) }), `Cancelling ${o.order_id} on ${o.store}…`); }}>
                            Confirm cancel</button>{" "}
                          <button type="button" className="btn small" onClick={() => setConfirm("")}>Keep</button>
                        </>
                      ) : (
                        <button type="button" className="btn small" onClick={() => setConfirm(o.order_id)}>Cancel order</button>
                      ))}
                      {o.cancel_state?.state === "error" && <small style={{ color: "#b91c1c" }}>{o.cancel_state.message}</small>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
