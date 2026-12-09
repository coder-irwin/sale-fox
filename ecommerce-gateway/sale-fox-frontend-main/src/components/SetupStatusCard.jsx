import { useEffect, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";

// Client setup as loaded by the app (tools/apply_setup.py -> accounts.json, cards.local.json, mail.env), 9 Dec 2026.
const STORES = [
  ["amazon", "Amazon"],
  ["flipkart", "Flipkart"],
  ["jiomart", "JioMart"],
  ["croma", "Croma"],
  ["reliance", "Reliance"],
];

const cell = { padding: "6px 10px", borderBottom: "1px solid #e5e7eb", textAlign: "left", fontSize: 13 };

export default function SetupStatusCard() {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [mailNote, setMailNote] = useState("");
  const [sending, setSending] = useState(false);

  useEffect(() => {
    let active = true;
    fetch(`${UNIFIED_API_BASE}/setup/status`, { signal: AbortSignal.timeout(10000) })
      .then(async (res) => {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || `Server returned ${res.status}`);
        if (active) setStatus(data);
      })
      .catch((err) => active && setError(err.message));
    return () => {
      active = false;
    };
  }, []);

  const sendTest = async () => {
    setSending(true);
    setMailNote("");
    try {
      const res = await fetch(`${UNIFIED_API_BASE}/notifications/test`, { method: "POST", signal: AbortSignal.timeout(20000) });
      const data = await res.json().catch(() => ({}));
      setMailNote(data.message || data.error || `Server returned ${res.status}`);
    } catch (err) {
      setMailNote(err.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="placeholder-card" data-testid="setup-status" style={{ textAlign: "left" }}>
      <h3>Client setup</h3>
      <p style={{ marginTop: 0 }}>
        Loaded from the setup file (<code>tools/apply_setup.py</code>). Cards are matched by their last 4 digits to the
        card saved on each store account; CVV, PIN and OTP are typed by the person in the store window.
      </p>
      {error && <p role="alert" style={{ color: "#b91c1c" }}>{error}</p>}
      {!status && !error && <p>Loading…</p>}
      {status && (
        <>
          <table style={{ borderCollapse: "collapse", width: "100%" }}>
            <thead>
              <tr>
                <th style={cell}>Store</th>
                <th style={cell}>Profiles</th>
                <th style={cell}>GST profiles</th>
                <th style={cell}>Cards</th>
              </tr>
            </thead>
            <tbody>
              {STORES.map(([key, name]) => {
                const s = status.stores?.[key] || {};
                const cards = (s.cards || []).map((c) =>
                  `••${c.last4}${c.profiles?.length ? ` (profile ${c.profiles.join(", ")})` : ""}${c.full_details ? " · typed from file" : ""}`);
                return (
                  <tr key={key}>
                    <td style={cell}>{name}</td>
                    <td style={cell}>{s.profiles || 0}{s.profiles ? ` (${s.with_login} with login ID)` : ""}</td>
                    <td style={cell}>{s.gst_profiles?.length ? s.gst_profiles.join(", ") : "—"}</td>
                    <td style={cell}>{cards.length ? cards.join("; ") : "none saved yet"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p style={{ marginBottom: 4 }}>
            Default net-banking bank: <strong>{status.defaults?.netbanking_bank || "choose in the order window"}</strong>
            {status.defaults?.upi_id ? <> · UPI ID: <strong>{status.defaults.upi_id}</strong></> : null}
          </p>
          <p style={{ marginBottom: 8 }}>
            Email alerts: <strong>{status.email?.configured ? `on (to ${status.email.to})` : "not set up"}</strong>
          </p>
          <button type="button" className="placeholder-action-btn" onClick={sendTest}
            disabled={sending || !status.email?.configured}>
            {sending ? "Sending…" : "Send test email"}
          </button>
          {mailNote && <p role="status" style={{ marginTop: 8 }}>{mailNote}</p>}
        </>
      )}
    </div>
  );
}
