import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { UNIFIED_API_BASE } from "../services/scrapersConfig";
import "./SetupPage.css";

// Phase 0: set up every store account from the dashboard (9 Dec 2026). Backend: account_setup.py, /api/setup/*.
const STORES = ["amazon", "flipkart", "jiomart", "croma", "reliance"];
const MAX_PROFILES = 10; // 11 Dec 2026: was 5 (matches MAX_ACCOUNTS in accounts.py)
const PROFILE_NUMBERS = Array.from({ length: MAX_PROFILES }, (_, i) => i + 1);
const BANKS = ["HDFC Bank", "ICICI Bank", "State Bank of India", "Axis Bank", "Kotak Mahindra Bank", "Punjab National Bank",
  "Bank of Baroda", "Yes Bank", "IDFC FIRST Bank", "IndusInd Bank"];
const STEPS = [
  { id: "accounts", label: "Store accounts" },
  { id: "cards", label: "Cards" },
  { id: "payments", label: "Payment defaults" },
  { id: "email", label: "Email alerts" },
  { id: "review", label: "Review" },
];

// Same rules as accounts.py: format + check character, so a mistyped GSTIN is caught while typing.
const GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
export function isValidGstin(value) {
  const g = String(value || "").replace(/\s+/g, "").toUpperCase();
  if (!/^[0-3][0-9][A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(g)) return false;
  let total = 0;
  for (let i = 0; i < 14; i += 1) {
    const v = GST_CHARS.indexOf(g[i]) * (i % 2 ? 2 : 1);
    total += Math.floor(v / 36) + (v % 36);
  }
  return GST_CHARS[(36 - (total % 36)) % 36] === g[14];
}
const isLogin = (v) => !v || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v) || /^(\+?91)?[6-9]\d{9}$/.test(String(v).replace(/[\s-]/g, ""));

async function api(path, options = {}) {
  const res = await fetch(`${UNIFIED_API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    signal: AbortSignal.timeout(options.timeout || 60000),
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.message || `Server returned ${res.status}`);
  return data;
}

function SigninBadge({ signin }) {
  if (signin?.watching) return <span className="badge wait">Waiting for you to sign in…</span>;
  if (signin?.signed_in) return <span className="badge ok" title={signin.checked_at ? `checked ${signin.checked_at}` : ""}>Signed in</span>;
  if (signin?.checked_at) return <span className="badge bad">Not signed in</span>;
  return <span className="badge none">Not checked</span>;
}

function storeSummary(store) {
  const profiles = store?.profiles || [];
  const signed = profiles.filter((p) => p.signin?.signed_in).length;
  return { total: profiles.length, signed, cls: profiles.length && signed === profiles.length ? "ok" : profiles.length ? "part" : "" };
}

function AccountsStep({ overview, reload, active, setActive }) {
  const store = overview.stores[active];
  const remote = overview.remote_view_url || "";
  const where = remote ? "in the remote view (button below)" : "on the second screen";
  const [rows, setRows] = useState([]);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");

  // rows follow the saved profiles (store switch or after a save); a message is cleared only on a store switch
  useEffect(() => {
    setRows((store?.profiles || []).map((p) => ({
      account: p.account, label: p.label || "", login: p.email || "", gstin: p.gst_number || "",
      business_name: p.gst_business_name || "", amazon_business: !!p.amazon_business,
    })));
  }, [active, store?.profiles?.length]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setMsg(null), [active]);

  const signinFor = (n) => (store?.profiles || []).find((p) => p.account === n)?.signin || {};
  const update = (i, key, value) => setRows((r) => r.map((row, j) => (j === i ? { ...row, [key]: value } : row)));
  const used = new Set(rows.map((r) => Number(r.account)));
  const addRow = () => {
    const next = PROFILE_NUMBERS.find((n) => !used.has(n));
    if (next) setRows((r) => [...r, { account: next, label: `${store.name} ID ${next}`, login: "", gstin: "", business_name: "", amazon_business: false }]);
  };
  const invalid = rows.some((r) => !isLogin(r.login) || (r.gstin && !isValidGstin(r.gstin)));

  const save = async () => {
    setBusy("save");
    setMsg(null);
    try {
      const res = await api(`/setup/profiles/${active}`, { method: "PUT", body: JSON.stringify({ profiles: rows }) });
      setMsg({ kind: res.warnings?.length ? "warn" : "ok", text: res.warnings?.length ? `Saved. ${res.warnings.join(" ")}` : `Saved ${res.saved} profile(s) for ${store.name}.` });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy("");
    }
  };
  const signin = async (account, page = "") => {
    setBusy(`signin-${account}`);
    setMsg(null);
    try {
      await api("/setup/signin", { method: "POST", body: JSON.stringify({ store: active, account, page }) });
      setMsg({ kind: "ok", text: page === "cards"
        ? `${store.name} profile ${account}: the saved-cards page is open ${where}.`
        : `${store.name} profile ${account} is open ${where}. Sign in there; this page turns green by itself.` });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy("");
    }
  };
  const check = async (account) => {
    setBusy(`check-${account}`);
    try {
      const res = await api("/setup/signin/check", { method: "POST", body: JSON.stringify({ store: active, account }), timeout: 90000 });
      setMsg({ kind: res.signed_in ? "ok" : "warn", text: res.signed_in ? `${store.name} profile ${account} is signed in.` : `${store.name} profile ${account} is not signed in: press Sign in.` });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy("");
    }
  };
  const saved = (store?.profiles || []).map((p) => p.account);

  return (
    <div className="setup-card">
      <h3>Store accounts</h3>
      <p>Add each account you will order from (up to {MAX_PROFILES} per store), then sign in once. The store window opens {where};
        you type the password or OTP there and the session is kept for every later order.</p>
      {remote && (
        <p><a className="btn" href={remote} target="_blank" rel="noopener noreferrer">Open remote view ↗</a>{" "}
          <small>Keep it open while signing in: the store's login page appears there.</small></p>
      )}
      <div className="store-tabs" role="tablist">
        {STORES.map((key) => {
          const s = storeSummary(overview.stores[key]);
          return (
            <button key={key} type="button" role="tab" aria-selected={active === key}
              className={`store-tab ${active === key ? "active" : ""}`} onClick={() => setActive(key)}>
              <strong><span className={`dot ${s.cls}`} />{overview.stores[key].name}</strong>
              <small>{s.total ? `${s.signed}/${s.total} signed in` : "not set up"}</small>
            </button>
          );
        })}
      </div>

      <div className="guide">
        <div><b>Sign-in</b>{store.guide.login}</div>
        <div><b>GST invoice</b>{store.guide.gst}</div>
        <div><b>Cards</b>{store.guide.cards}</div>
        <div><b>Cash on delivery</b>{store.guide.cod}</div>
        {store.guide.tips?.length ? <div><b>Tips</b>{store.guide.tips.join(" ")}</div> : null}
      </div>

      <div className="profile-row head">
        <span>Profile</span><span>Name</span><span>Login ({store.guide.login_id})</span><span>GSTIN (optional)</span><span>Business name</span><span />
      </div>
      {rows.map((r, i) => {
        const isSaved = saved.includes(Number(r.account));
        return (
          <div className="profile-row" key={`${active}-${i}`}>
            <select aria-label="Profile number" value={r.account} onChange={(e) => update(i, "account", Number(e.target.value))}>
              {PROFILE_NUMBERS.map((n) => <option key={n} value={n} disabled={n !== r.account && used.has(n)}>{n}</option>)}
            </select>
            <input aria-label="Name" value={r.label} onChange={(e) => update(i, "label", e.target.value)} />
            <input aria-label="Login ID" className={isLogin(r.login) ? "" : "bad"} value={r.login}
              placeholder={store.guide.login_id === "mobile" ? "10-digit mobile" : "email or mobile"} onChange={(e) => update(i, "login", e.target.value.trim())} />
            <input aria-label="GSTIN" className={!r.gstin || isValidGstin(r.gstin) ? "" : "bad"} value={r.gstin}
              placeholder="15 characters" onChange={(e) => update(i, "gstin", e.target.value.toUpperCase().replace(/\s+/g, ""))} />
            <input aria-label="Business name" value={r.business_name} placeholder="as registered for the GSTIN"
              onChange={(e) => update(i, "business_name", e.target.value)} />
            <div className="profile-actions">
              {isSaved ? (
                <>
                  <SigninBadge signin={signinFor(Number(r.account))} />
                  <button type="button" className="btn small primary" disabled={!!busy} onClick={() => signin(Number(r.account))}>
                    {busy === `signin-${r.account}` ? "Opening…" : "Sign in"}
                  </button>
                  <button type="button" className="btn small" disabled={!!busy} onClick={() => check(Number(r.account))}>
                    {busy === `check-${r.account}` ? "Checking…" : "Check"}
                  </button>
                </>
              ) : <span className="badge none">Save first</span>}
              <button type="button" className="btn link" title="Remove this profile" onClick={() => setRows((x) => x.filter((_, j) => j !== i))}>Remove</button>
            </div>
            {active === "amazon" && (
              <div className="profile-extra">
                <label><input type="checkbox" checked={r.amazon_business} onChange={(e) => update(i, "amazon_business", e.target.checked)} /> Amazon Business account (GST invoices)</label>
              </div>
            )}
          </div>
        );
      })}
      {!rows.length && <p className="setup-msg warn">No {store.name} accounts yet. Add the first one.</p>}
      {msg && <div className={`setup-msg ${msg.kind}`} role="status">{msg.text}</div>}
      <div className="setup-bar">
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn" onClick={addRow} disabled={rows.length >= MAX_PROFILES}>+ Add account</button>
          {store.guide.cards_url && saved.length ? (
            <button type="button" className="btn" disabled={!!busy} onClick={() => signin(saved[0], "cards")}>
              Open {store.name} saved cards (profile {saved[0]})
            </button>
          ) : null}
        </div>
        <button type="button" className="btn primary" onClick={save} disabled={busy === "save" || invalid}>
          {busy === "save" ? "Saving…" : `Save ${store.name} accounts`}
        </button>
      </div>
    </div>
  );
}

function CardsStep({ overview, reload }) {
  const [cards, setCards] = useState(() => overview.cards.map((c) => ({ ...c })));
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const profiles = (store) => (overview.stores[store]?.profiles || []).map((p) => p.account);
  const update = (i, patch) => setCards((cs) => cs.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  const toggle = (i, store, account) => {
    const current = cards[i].saved_on?.[store] || [];
    const next = current.includes(account) ? current.filter((a) => a !== account) : [...current, account].sort();
    const saved = { ...(cards[i].saved_on || {}) };
    if (next.length) saved[store] = next; else delete saved[store];
    update(i, { saved_on: saved });
  };
  const save = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const body = cards.map(({ label, last4, bank, network, emi, saved_on }) => ({ label, last4, bank, network, emi, saved_on }));
      const res = await api("/setup/cards", { method: "PUT", body: JSON.stringify({ cards: body }) });
      setMsg({ kind: "ok", text: `Saved ${res.saved} card(s).` });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  };
  const bad = cards.some((c) => !/^\d{4}$/.test(c.last4 || ""));

  return (
    <div className="setup-card">
      <h3>Cards</h3>
      <p>Only a name and the <strong>last 4 digits</strong> are kept here, never the card number, expiry, CVV or PIN. Save the card
        once on each store account (see the store's tip on the previous step); at checkout the app picks it by its last 4
        digits and you type the CVV / OTP in the store window.</p>
      <div className="card-list">
        {cards.map((c, i) => (
          <div className="card-item" key={i}>
            <header>
              <span className="card-chip">•••• {c.last4 || "____"}</span>
              <button type="button" className="btn link" onClick={() => setCards((cs) => cs.filter((_, j) => j !== i))}>Remove</button>
            </header>
            <div className="setup-grid">
              <div className="setup-field"><label>Name</label><input value={c.label || ""} onChange={(e) => update(i, { label: e.target.value })} placeholder="e.g. Company HDFC credit" /></div>
              <div className="setup-field"><label>Last 4 digits</label>
                <input className={/^\d{4}$/.test(c.last4 || "") ? "" : "bad"} inputMode="numeric" maxLength={4} value={c.last4 || ""}
                  onChange={(e) => update(i, { last4: e.target.value.replace(/\D/g, "").slice(0, 4) })} /></div>
              <div className="setup-field"><label>Bank</label>
                <select value={c.bank || ""} onChange={(e) => update(i, { bank: e.target.value })}>
                  <option value="">—</option>{[...new Set([...BANKS, c.bank].filter(Boolean))].map((b) => <option key={b}>{b}</option>)}
                </select></div>
              <div className="setup-field"><label>Network</label>
                <select value={c.network || "Card"} onChange={(e) => update(i, { network: e.target.value })}>
                  {["Card", "Visa", "Mastercard", "RuPay", "Amex", "Diners"].map((n) => <option key={n}>{n}</option>)}
                </select></div>
            </div>
            <label style={{ fontSize: 13 }}><input type="checkbox" checked={!!c.emi} onChange={(e) => update(i, { emi: e.target.checked })} /> Allows EMI</label>
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>Saved on (tick the store accounts where this card is saved)</div>
              <div className="saved-matrix">
                {STORES.map((s) => (
                  <div key={s} style={{ display: "contents" }}>
                    <span>{overview.stores[s].name}</span>
                    {profiles(s).length ? profiles(s).map((a) => (
                      <label key={a}><input type="checkbox" checked={(c.saved_on?.[s] || []).includes(a)} onChange={() => toggle(i, s, a)} /> profile {a}</label>
                    )) : <span className="muted">no accounts yet</span>}
                    {Array.from({ length: Math.max(0, 5 - Math.max(1, profiles(s).length)) }).map((_, k) => <span key={`f${k}`} />)}
                  </div>
                ))}
              </div>
            </div>
            {c.full_details && <small style={{ color: "#64748b" }}>Full details for this card are in the owner's local cards file (kept).</small>}
          </div>
        ))}
      </div>
      {msg && <div className={`setup-msg ${msg.kind}`} role="status">{msg.text}</div>}
      <div className="setup-bar">
        <button type="button" className="btn" onClick={() => setCards((cs) => [...cs, { label: "", last4: "", bank: "", network: "Card", emi: false, saved_on: {} }])}>+ Add card</button>
        <button type="button" className="btn primary" onClick={save} disabled={busy || bad}>{busy ? "Saving…" : "Save cards"}</button>
      </div>
    </div>
  );
}

function PaymentsStep({ overview, reload }) {
  const [bank, setBank] = useState(overview.defaults?.netbanking_bank || "");
  const [upi, setUpi] = useState(overview.defaults?.upi_id || "");
  const [msg, setMsg] = useState(null);
  const upiOk = !upi || /^[\w.-]{2,64}@[A-Za-z]\w{1,32}$/.test(upi);
  const save = async () => {
    setMsg(null);
    try {
      await api("/setup/defaults", { method: "PUT", body: JSON.stringify({ netbanking_bank: bank, upi_id: upi }) });
      setMsg({ kind: "ok", text: "Saved. New orders start with these choices (still changeable per order)." });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    }
  };
  return (
    <div className="setup-card">
      <h3>Payment defaults</h3>
      <p>Prefilled in every order window. UPI without an ID shows the store's QR code to scan; net banking opens your bank's
        page on the second screen, where you log in yourself.</p>
      <div className="setup-grid">
        <div className="setup-field"><label>Net-banking bank</label>
          <select value={bank} onChange={(e) => setBank(e.target.value)}>
            <option value="">Choose…</option>{[...new Set([...BANKS, bank].filter(Boolean))].map((b) => <option key={b}>{b}</option>)}
          </select></div>
        <div className="setup-field"><label>UPI ID (optional)</label>
          <input className={upiOk ? "" : "bad"} value={upi} onChange={(e) => setUpi(e.target.value.trim())} placeholder="name@bank — or leave empty for QR" />
          <small>Leave empty to pay by scanning the QR.</small></div>
      </div>
      {msg && <div className={`setup-msg ${msg.kind}`} role="status">{msg.text}</div>}
      <div className="setup-bar"><span /><button type="button" className="btn primary" disabled={!upiOk} onClick={save}>Save payment defaults</button></div>
    </div>
  );
}

function EmailStep({ overview, reload }) {
  const e0 = overview.email || {};
  const [form, setForm] = useState({ notify_to: e0.notify_to || "", smtp_host: e0.smtp_host || "smtp.gmail.com",
    smtp_port: e0.smtp_port || "587", smtp_user: e0.smtp_user || "", smtp_app_password: "" });
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const save = async () => {
    setBusy("save");
    setMsg(null);
    try {
      await api("/setup/email", { method: "PUT", body: JSON.stringify(form) });
      setForm((f) => ({ ...f, smtp_app_password: "" }));
      setMsg({ kind: "ok", text: "Saved. Send a test email to check it." });
      reload();
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy("");
    }
  };
  const test = async () => {
    setBusy("test");
    try {
      const res = await api("/notifications/test", { method: "POST" });
      setMsg({ kind: res.sent ? "ok" : "error", text: res.message });
    } catch (err) {
      setMsg({ kind: "error", text: err.message });
    } finally {
      setBusy("");
    }
  };
  return (
    <div className="setup-card">
      <h3>Email alerts</h3>
      <p>Order placed / failed / shipped / delivered / cancelled and price drops. For Gmail use an <strong>app password</strong>
        (Google Account → Security → App passwords), not your normal password.</p>
      <div className="setup-grid">
        <div className="setup-field"><label>Send alerts to</label><input value={form.notify_to} onChange={set("notify_to")} placeholder="ops@company.com" /></div>
        <div className="setup-field"><label>SMTP server</label><input value={form.smtp_host} onChange={set("smtp_host")} /></div>
        <div className="setup-field"><label>Port</label><input value={form.smtp_port} onChange={set("smtp_port")} inputMode="numeric" /></div>
        <div className="setup-field"><label>Sending account</label><input value={form.smtp_user} onChange={set("smtp_user")} placeholder="sender@gmail.com" /></div>
        <div className="setup-field"><label>App password</label>
          <input type="password" autoComplete="new-password" value={form.smtp_app_password} onChange={set("smtp_app_password")}
            placeholder={e0.has_password ? "saved — type to replace" : "16 letters"} /></div>
      </div>
      {msg && <div className={`setup-msg ${msg.kind}`} role="status">{msg.text}</div>}
      <div className="setup-bar">
        <button type="button" className="btn" onClick={test} disabled={!!busy || !overview.email?.configured}>{busy === "test" ? "Sending…" : "Send test email"}</button>
        <button type="button" className="btn primary" onClick={save} disabled={!!busy}>{busy === "save" ? "Saving…" : "Save email settings"}</button>
      </div>
    </div>
  );
}

function ReviewStep({ overview, goTo, onDone }) {
  const p = overview.progress || {};
  const items = [
    { ok: p.accounts === STORES.length, text: `Accounts on ${p.accounts || 0} of ${STORES.length} stores`, step: "accounts" },
    { ok: p.profiles > 0 && p.signed_in === p.profiles, text: `${p.signed_in || 0} of ${p.profiles || 0} accounts signed in`, step: "accounts" },
    { ok: p.cards > 0, text: p.cards ? `${p.cards} card(s) added` : "No cards yet (optional: UPI and COD work without)", step: "cards" },
    { ok: !!p.defaults, text: p.defaults ? `Net banking: ${overview.defaults.netbanking_bank}` : "No default net-banking bank (optional)", step: "payments" },
    { ok: !!p.email, text: p.email ? "Email alerts on" : "Email alerts off (optional)", step: "email" },
  ];
  return (
    <div className="setup-card">
      <h3>Review</h3>
      <p>Green means ready. Everything can be changed later from this page.</p>
      <ul className="review-list">
        {items.filter((it) => overview.role !== "client" || it.step === "accounts").map((it) => (
          <li key={it.text}>
            <span className={`tick ${it.ok ? "ok" : ""}`}>{it.ok ? "✓" : "•"}</span>
            <span style={{ flex: 1 }}>{it.text}</span>
            {!it.ok && <button type="button" className="btn small" onClick={() => goTo(it.step)}>Fix</button>}
          </li>
        ))}
      </ul>
      <div className="setup-bar"><span /><button type="button" className="btn primary" onClick={onDone}>Start ordering</button></div>
    </div>
  );
}

export default function SetupPage({ onDone }) {
  const [overview, setOverview] = useState(null);
  const [error, setError] = useState("");
  const [step, setStep] = useState("accounts");
  const [activeStore, setActiveStore] = useState("amazon");
  const timer = useRef(null);

  const load = useCallback(async () => {
    try {
      setOverview(await api("/setup/overview"));
      setError("");
    } catch (err) {
      setError(err.message);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  // While a sign-in window is open, refresh so the badge turns green by itself.
  const watching = useMemo(() => overview && STORES.some((s) => overview.stores[s].profiles.some((p) => p.signin?.watching)), [overview]);
  useEffect(() => {
    if (!watching) return undefined;
    timer.current = setInterval(load, 4000);
    return () => clearInterval(timer.current);
  }, [watching, load]);

  const visibleSteps = STEPS.filter((s) => overview?.role !== "client" || ["accounts", "review"].includes(s.id));
  const p = overview?.progress || {};
  const done = {
    accounts: p.profiles > 0 && p.signed_in === p.profiles,
    cards: p.cards > 0,
    payments: !!p.defaults,
    email: !!p.email,
  };
  const pct = Math.round((Object.values(done).filter(Boolean).length / 4) * 100);

  return (
    <main className="main-content setup-page" data-testid="setup-page">
      <div className="setup-hero">
        <div>
          <h2>Set up your store accounts</h2>
          <p>Step 0 before ordering: add your Amazon, Flipkart, JioMart, Croma and Reliance Digital accounts, sign in once
            to each, and choose how you pay. Passwords, OTPs, CVVs and PINs are always typed by you in the store's own
            window — the app never stores or types them.</p>
        </div>
        <div className="setup-progress" aria-label={`Setup ${pct}% complete`}>
          <div className="setup-progress-bar"><span style={{ width: `${pct}%` }} /></div>
          <small>{pct}% complete{p.profiles ? ` · ${p.signed_in}/${p.profiles} accounts signed in` : ""}</small>
        </div>
      </div>
      <nav className="setup-steps">
        {visibleSteps.map((s, i) => (
          <button key={s.id} type="button" className={`setup-step ${step === s.id ? "active" : ""} ${done[s.id] ? "done" : ""}`} onClick={() => setStep(s.id)}>
            <span className="num">{done[s.id] ? "✓" : i + 1}</span>{s.label}
          </button>
        ))}
      </nav>
      {error && <div className="setup-msg error" role="alert">{error}</div>}
      {!overview && !error && <p>Loading…</p>}
      {overview && step === "accounts" && <AccountsStep overview={overview} reload={load} active={activeStore} setActive={setActiveStore} />}
      {overview && step === "cards" && <CardsStep overview={overview} reload={load} />}
      {overview && step === "payments" && <PaymentsStep overview={overview} reload={load} />}
      {overview && step === "email" && <EmailStep overview={overview} reload={load} />}
      {overview && step === "review" && <ReviewStep overview={overview} goTo={setStep} onDone={onDone} />}
      {overview?.role === "client" && step === "review" && (
        <p className="setup-msg warn">Cards, payment defaults and email alerts are managed by the admin.</p>
      )}
      {overview && step !== "review" && (
        <div className="setup-bar">
          <button type="button" className="btn" disabled={step === visibleSteps[0].id}
            onClick={() => setStep(visibleSteps[visibleSteps.findIndex((s) => s.id === step) - 1].id)}>← Back</button>
          <button type="button" className="btn primary" onClick={() => setStep(visibleSteps[visibleSteps.findIndex((s) => s.id === step) + 1].id)}>Next →</button>
        </div>
      )}
    </main>
  );
}
