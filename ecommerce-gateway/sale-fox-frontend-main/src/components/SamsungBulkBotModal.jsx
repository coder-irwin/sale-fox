import React, { useState, useEffect, useRef } from "react";
import "./SamsungBulkBotModal.css";

const CARD_METHODS = ["cards", "card", "credit_debit", "emi"];
const DEFAULT_ACCOUNTS = [
  { id: 1, name: "Profile 1", profile: "account_1", desc: "Local browser profile" },
  { id: 2, name: "Profile 2", profile: "account_2", desc: "Local browser profile" },
  { id: 3, name: "Profile 3", profile: "account_3", desc: "Local browser profile" },
  { id: 4, name: "Profile 4", profile: "account_4", desc: "Local browser profile" },
  { id: 5, name: "Profile 5", profile: "account_5", desc: "Local browser profile" },
];

const MAX_BULK_QUANTITY = 10;

// Store limits and warnings seen in live runs (7–8 Dec 2026). Shown at the top of the order window for single and bulk
// orders, so nobody learns them the hard way. Each line is something the bot actually hit on that store.
const STORE_NOTES = {
  amazon: [
    "Up to 10 units of a phone in ONE order. One Cash on Delivery order per profile in a bulk: a repeat COD order of the same item on the same account is dropped by Amazon or switched to the saved card (9 Dec 2026), so the app refuses that plan; use Units per order instead.",
    "COD can be off for larger quantities of an item (seen at 4 units of a cable); the window then says 'try fewer units per order'.",
    "Profiles set up: 1 (Akaash) and 2 (the client Singh).",
    "Pay on Delivery adds a ₹20 fee; the approval step shows Amazon's final Order Total.",
    "UPI without a UPI ID: Amazon's 'Scan and Pay with UPI' QR is shown large here after you approve 'Pay with UPI'.",
    "Cards / Net Banking: after you approve, the bank's page (login or card OTP) opens in a window on your second screen; nothing is typed for you, and the order is confirmed here once the payment succeeds.",
  ],
  flipkart: [
    "5 profiles set up (1 = Akaash, 2–5 = client IDs).",
    "Flipkart switches payment methods off per order: UPI is 'Unavailable' above about ₹1 lakh and COD is off for some phones or large orders; the bot stops and says which.",
    "Search stock is not location-aware: a colour can turn out 'Out of stock / Not deliverable' for 110058 or for one account; the bot stops before ordering.",
    "Several units in one order go through the cart: other cart items are moved to 'Save for later' first.",
    "UPI: approve 'Show QR code' and Flipkart's QR appears large here; the bot watches the store page and marks the order Confirmed when it is paid (in bulk the next order then starts by itself).",
    "Cards / Net Banking: after you approve, the bank's page (login or card OTP) opens in a window on your second screen; nothing is typed for you, and the order is confirmed here once the payment succeeds.",
  ],
  jiomart: [
    "Per-customer limits: e.g. iPhone 17 is 1 per account ('Max limit reached'); use another product or account.",
    "Units per order are set with the cart's + / − and checked on the cart before payment; JioMart caps some items per order (e.g. 3 of a cable) and the bot stops and says so.",
    "Profiles set up: 1 (Akaash) and 2 (the client Singh).",
    "GST invoice: the bot adds the GSTIN in the cart; JioMart checks it against the GST register (business name + Active) before payment. JioMart keeps it on the cart, so an order without GST removes it.",
    "UPI: approve the QR step and the store's QR appears large here; the bot watches the store page and marks the order Confirmed when it is paid (in bulk the next order then starts by itself).",
    "Cards / Net Banking: after you approve, the bank's page (login or card OTP) opens in a window on your second screen; nothing is typed for you, and the order is confirmed here once the payment succeeds.",
  ],
  reliance: [
    "Only profile 1 is set up (profile 2 is blocked by Reliance's OTP limit for now).",
    "1 iPhone per order.",
    "GST invoice: Reliance's own GST check answered 'Something went wrong' for every GSTIN on 8 Dec, and it offers no GST invoice on iPhone 17. With a GSTIN the bot stops before payment in both cases (nothing is ordered); order without GST or on another store.",
    "UPI: approve the QR step and the store's QR appears large here; the bot watches the store page and marks the order Confirmed when it is paid (in bulk the next order then starts by itself).",
    "Cards and Net Banking are chosen on the payment page that opens after 'Pay Now' (which needs your approval).",
    "Cards / Net Banking: after you approve, the bank's page (login or card OTP) opens in a window on your second screen; nothing is typed for you, and the order is confirmed here once the payment succeeds.",
  ],
  croma: [
    "No Cash on Delivery on Croma (UPI / cards / EMI / net banking).",
    "1 unit per order: Croma's cart has no quantity control (9 Dec 2026). For bulk use Units per order 1 and more profiles / orders.",
    "1 iPhone per order. Stock is checked for the delivery location (New Delhi 110058).",
    "Profiles set up: 1 (Akaash) and 2 (the client Singh).",
    "GST invoice: the GSTIN goes in Croma's 'GST Number' box on the shipping step. Croma does not check it, so only GSTINs that pass our format + check-digit test are accepted.",
    "UPI: approve the QR step and the store's QR appears large here; the bot watches the store page and marks the order Confirmed when it is paid (in bulk the next order then starts by itself).",
    "Net Banking: choosing the bank opens the bank's page at once (Croma then records the order as 'Payment Pending'), so the bot asks for approval before that click.",
    "Cards / Net Banking: after you approve, the bank's page (login or card OTP) opens in a window on your second screen; nothing is typed for you, and the order is confirmed here once the payment succeeds.",
  ],
};

const CARD_GRADIENTS = [
  "linear-gradient(135deg, #1e3c72 0%, #2a5298 100%)",
  "linear-gradient(135deg, #eb3349 0%, #f45c43 100%)",
  "linear-gradient(135deg, #134e5e 0%, #71b280 100%)",
];

const STORES = {
  amazon: { name: "Amazon", logo: "AMAZON", defaultUrl: "https://www.amazon.in/" },
  apple: { name: "Apple", logo: "Apple", defaultUrl: "https://www.apple.com/in/" },
  croma: { name: "Croma", logo: "CROMA", defaultUrl: "https://www.croma.com/" },
  flipkart: { name: "Flipkart", logo: "FLIPKART", defaultUrl: "https://www.flipkart.com/" },
  jiomart: { name: "JioMart", logo: "JIOMART", defaultUrl: "https://www.jiomart.com/" },
  reliance: { name: "Reliance Digital", logo: "RELIANCE", defaultUrl: "https://www.reliancedigital.in/" },
  samsung: { name: "Samsung", logo: "SAMSUNG", defaultUrl: "https://www.samsung.com/in/" },
  vivo: { name: "Vivo", logo: "VIVO", defaultUrl: "https://shop.vivo.com/in/" },
};

const STORE_ALIASES = {
  "amazon": "amazon",
  "apple": "apple",
  "croma": "croma",
  "flipkart": "flipkart",
  "jio mart": "jiomart",
  "jiomart": "jiomart",
  "reliance": "reliance",
  "reliance digital": "reliance",
  "samsung": "samsung",
  "vivo": "vivo",
};

export default function SamsungBulkBotModal({ product, onClose }) {
  const productUrl = product?.url || product?.link || "";
  const explicitStore = [product?.channel, product?.scraper, product?.store]
    .map((value) => String(value || "").trim().toLowerCase())
    .map((value) => STORE_ALIASES[value])
    .find(Boolean);
  const urlHost = (() => {
    try {
      return new URL(productUrl).hostname.toLowerCase();
    } catch {
      return "";
    }
  })();
  const urlStore = Object.keys(STORES).find((key) => {
    const host = new URL(STORES[key].defaultUrl).hostname;
    return urlHost === host || urlHost.endsWith(`.${host}`);
  });
  const brandKey = explicitStore || urlStore || "";
  const store = STORES[brandKey];
  const brandName = store?.name || "Unsupported Store";
  const brandLogo = store?.logo || "STORE";
  const defaultUrl = store?.defaultUrl || "";
  const apiBase = brandKey ? `/api/automation/${brandKey}` : "";

  const isApple = brandKey === "apple";
  const isCroma = brandKey === "croma";

  const [selectedAccount, setSelectedAccount] = useState(1);
  const [selectedCardIndex, setSelectedCardIndex] = useState(0);
  const [quantity, setQuantity] = useState(1);
  const [confirmAutoPlace, setConfirmAutoPlace] = useState(false);
  const [botStatus, setBotStatus] = useState("idle");
  const [currentStep, setCurrentStep] = useState(0);
  const [logs, setLogs] = useState([]);
  const [browserLaunching, setBrowserLaunching] = useState(false);
  const [cards, setCards] = useState([]);
  const [availablePaymentMethods, setAvailablePaymentMethods] = useState([]);
  const [configurationError, setConfigurationError] = useState("");
  const [screenTab, setScreenTab] = useState("screen"); // "screen" | "terminal"
  const [liveScreenshot, setLiveScreenshot] = useState(null);
  const [liveUrl, setLiveUrl] = useState(defaultUrl);
  const [notification, setNotification] = useState(null);
  // Set while the bot is paused before Place Order / Pay (backend review_guard).
  const [finalPending, setFinalPending] = useState(null);
  const [upi, setUpi] = useState(null); // store UPI QR + payment watch (paid / failed / expired), from /status
  const [clock, setClock] = useState(() => Date.now());
  const [approving, setApproving] = useState(false);

  // Croma Payment & OTP state
  const [paymentMethod, setPaymentMethod] = useState("cod");
  const [upiId, setUpiId] = useState("");
  const [bankName, setBankName] = useState("");
  const [gstNumber, setGstNumber] = useState("");
  const [gstBusinessName, setGstBusinessName] = useState("");
  const [gstRegistry, setGstRegistry] = useState([]);
  const [autoPicked, setAutoPicked] = useState("");
  // Login ID + default GST per profile, from backend accounts.json
  const [profileAccounts, setProfileAccounts] = useState([]);
  const [otpCode, setOtpCode] = useState("");
  const [otpSubmitting, setOtpSubmitting] = useState(false);
  const [otpRequired, setOtpRequired] = useState(false);

  const csvInputRef = useRef(null);

  const pipelineSteps = [
    { id: 1, name: "Browser Profile", desc: `Open the local ${brandName} profile` },
    { id: 2, name: "Product & Cart", desc: "Navigate to the selected product and store checkout" },
    { id: 3, name: "Account Verification", desc: "Use the signed-in profile or enter a verification code" },
    { id: 4, name: "Delivery & Payment", desc: "Use saved details and the selected payment method" },
    { id: 5, name: "Review", desc: "Review the checkout result in the visible browser" },
  ];

  const logsEndRef = useRef(null);
  const pollTimerRef = useRef(null);

  // Auto-scroll logs terminal
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  useEffect(() => {
    if (upi?.state !== "waiting") return undefined;
    const t = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(t);
  }, [upi?.state]);

  const startPolling = () => {
    if (pollTimerRef.current) clearInterval(pollTimerRef.current);
    // eslint-disable-next-line prefer-const
    let pollId;
    pollId = setInterval(async () => {
      try {
        const statusRes = await fetch(`${apiBase}/status`);
        if (!statusRes.ok) return;
        const data = await statusRes.json();
        if (data.logs && data.logs.length > 0) {
          setLogs(data.logs);
        }
        if (data.screenshot) {
          setLiveScreenshot(data.screenshot);
        }
        if (data.current_url) {
          setLiveUrl(data.current_url);
        }
        if (data.current_step !== undefined && data.current_step > 0) {
          setCurrentStep(data.current_step);
        }
        if (data.otp_required !== undefined) {
          setOtpRequired(Boolean(data.otp_required));
        }
        setFinalPending(data.final_pending || null);
        setUpi(data.upi || null);
        if (data.status) {
          setBotStatus(data.status);
          if (data.status === "awaiting_otp") {
            setOtpRequired(true);
          } else if (data.status === "awaiting_upi_qr") {
            setOtpRequired(false);
            // Keep polling active to stream live UPI QR code
          } else if (data.status === "completed" || data.status === "error" || data.status === "cancelled") {
            setOtpRequired(false);
            // Keep streaming for 20 more seconds so live mirror doesn't freeze abruptly. Stop only THIS poll: on
            // 9 Dec 2026 a new run started within 25 s and this timer killed its polling (approval bar never shown).
            setTimeout(() => {
              clearInterval(pollId);
              if (pollTimerRef.current === pollId) pollTimerRef.current = null;
            }, 25000);
          }
        }
        if (data.notification) {
          setNotification(data.notification);
        }
      } catch {
        // ignore transient poll errors
      }
    }, 350);
    pollTimerRef.current = pollId;
  };

  // Load automation cards config from backend & check initial status
  useEffect(() => {
    if (!apiBase) {
      setConfigurationError("Automated checkout is not available for this store.");
      return;
    }

    let active = true;
    const loadConfiguration = async () => {
      try {
        const response = await fetch(`${apiBase}/config`);
        const config = await response.json();
        if (!response.ok) throw new Error(config.error || `Server returned ${response.status}`);
        if (!active) return;
        const methods = config.payment_methods || [];
        setAvailablePaymentMethods(methods);
        setProfileAccounts(Array.isArray(config.accounts) ? config.accounts : []);
        setGstRegistry(Array.isArray(config.gst_registry) ? config.gst_registry : []);
        // client setup defaults (tools/apply_setup.py); only fill what the person has not chosen yet
        if (config.defaults?.netbanking_bank) setBankName((b) => b || config.defaults.netbanking_bank);
        if (config.defaults?.upi_id) setUpiId((u) => u || config.defaults.upi_id);
        // Fewer clicks: a phone on Flipkart goes to the Client Co GST account (ID 2) with the Client Co GSTIN
        // pre-selected (verified 6 Dec: GST invoice applied on phones there). Earbuds etc. stay on account 1
        // without GST (Flipkart offers no GST invoice on them). Everything stays editable.
        const registry = Array.isArray(config.gst_registry) ? config.gst_registry : [];
        const title = `${product?.name || product?.title || ""}`.toLowerCase();
        const isPhone = /\b(phone|mobile|smartphone|iphone|galaxy|redmi|realme|oneplus|vivo|oppo|pixel|moto|poco|iqoo|nothing phone)\b/.test(title)
          && !/\b(earbuds?|airdopes|buds|headphones?|earphones?|case|cover|charger|cable|watch|tablet|tab|protector)\b/.test(title);
        const accounts = Array.isArray(config.accounts) ? config.accounts : [];
        const autoGstProfile = registry.find((g) => g.gstin === "07QQQQQ0002Q1ZZ");
        if (brandKey === "flipkart" && isPhone && autoGstProfile && accounts.some((a) => Number(a.account) === 2)) {
          setSelectedAccount(2);
          setGstNumber(autoGstProfile.gstin);
          setGstBusinessName(autoGstProfile.name);
          setAutoPicked(`Phone on Flipkart: auto-picked ID 2 (Client Co) with GST ${autoGstProfile.gstin}. Change below if needed.`);
        }
        setPaymentMethod((current) => methods.includes(current) ? current : (methods.includes("cod") ? "cod" : methods[0] || ""));
        setCards((config.cards || []).map((card, index) => ({
          ...card,
          id: `configured-${index}`,
          color: CARD_GRADIENTS[index % CARD_GRADIENTS.length],
        })));
        setConfigurationError("");

        const statusResponse = await fetch(`${apiBase}/status`);
        const status = await statusResponse.json();
        if (!statusResponse.ok) throw new Error(status.error || `Server returned ${statusResponse.status}`);
        if (!active) return;
        if (status.screenshot) setLiveScreenshot(status.screenshot);
        if (status.current_url) setLiveUrl(status.current_url);
        if (status.logs?.length) setLogs(status.logs);
        setUpi(status.upi || null);
        if (["starting", "running", "awaiting_otp", "awaiting_upi_qr", "awaiting_bank", "awaiting_confirmation"].includes(status.status)) {
          setBotStatus(status.status);
          startPolling();
        }
      } catch (error) {
        if (active) setConfigurationError(`Could not load automation settings: ${error.message}`);
      }
    };
    loadConfiguration();
    return () => {
      active = false;
    };
  }, [apiBase]);

  // Cleanup polling interval on unmount
  useEffect(() => {
    return () => {
      if (pollTimerRef.current) {
        clearInterval(pollTimerRef.current);
      }
    };
  }, []);

  // Initial greeting log
  useEffect(() => {
    const timestamp = new Date().toLocaleTimeString();
    setLogs([
      `[${timestamp}] [SYSTEM] ${brandName} Automation Bot initialized.`,
      `[${timestamp}] [SYSTEM] Connected to /api/automation/${brandKey}.`,
      `[${timestamp}] [INFO] Target Device: ${product?.name || brandName + " Smartphone"}.`,
      `[${timestamp}] [INFO] Active Account: Account ${selectedAccount} (profile: account_${selectedAccount}).`,
      `[${timestamp}] [INFO] Ready to open the store flow in a visible Chrome browser.`,
    ]);
  }, [product, selectedAccount, brandName, brandKey]);

  // Calculate pricing
  const unitPriceNum = (() => {
    if (typeof product?.price === "number") return product.price;
    const cleaned = String(product?.price || "").replace(/[^0-9.]/g, "");
    return parseFloat(cleaned) || 0;
  })();
  const estimatedTotalPrice = unitPriceNum * quantity;

  // Add a log entry helper
  const addLog = (msg, level = "INFO") => {
    const ts = new Date().toLocaleTimeString();
    setLogs((prev) => [...prev, `[${ts}] [${level}] ${msg}`]);
  };

  // Launch Live Chrome Window via Backend
  const handleLaunchBrowser = async () => {
    if (!apiBase) return;
    setBrowserLaunching(true);
    addLog(`Opening the local ${brandName} browser profile ${selectedAccount}...`, "ACTION");
    try {
      const res = await fetch(`${apiBase}/launch-browser`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ account: selectedAccount }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Server returned ${res.status}`);
      addLog(`Browser profile ${selectedAccount} is starting.`, "SUCCESS");
      startPolling();
    } catch (error) {
      addLog(`Could not launch browser: ${error.message}`, "ERROR");
    } finally {
      setBrowserLaunching(false);
    }
  };

  // Handle CSV Virtual Cards Import
  const handleCsvImport = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = async (event) => {
      try {
        const text = event.target.result;
        const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
        if (lines.length < 2) {
          alert("CSV must contain a header row and at least 1 card row.");
          return;
        }

        const rawHeaders = lines[0].split(",").map((h) => h.trim().toLowerCase().replace(/['"]/g, ""));
        const findCol = (aliases) => rawHeaders.findIndex((h) => aliases.some((a) => h.includes(a)));

        const numIdx = findCol(["number", "card_number", "pan", "cardnum", "card"]);
        const nameIdx = findCol(["name", "holder", "cardholder"]);
        const expIdx = findCol(["exp", "expiry", "expire", "valid"]);
        const cvvIdx = findCol(["cvv", "cvc", "security", "code"]);
        const passIdx = findCol(["password", "pass", "pin", "virtual_password", "pwd"]);
        const brandIdx = findCol(["brand", "type", "network"]);
        const labelIdx = findCol(["label", "bank", "title", "alias"]);
        if (numIdx < 0 || expIdx < 0 || cvvIdx < 0) {
          alert("CSV must include card number, expiry, and CVV columns.");
          return;
        }

        const gradients = [
          "linear-gradient(135deg, #0f2027 0%, #203a43 50%, #2c5364 100%)",
          "linear-gradient(135deg, #11998e 0%, #38ef7d 100%)",
          "linear-gradient(135deg, #8a2387 0%, #e94057 50%, #f27121 100%)",
          "linear-gradient(135deg, #4b6cb7 0%, #182848 100%)",
          "linear-gradient(135deg, #fc4a1a 0%, #f7b733 100%)"
        ];

        const parsedCards = [];
        for (let i = 1; i < lines.length; i++) {
          const row = lines[i].split(",").map((c) => c.trim().replace(/^["']|["']$/g, ""));
          if (row.length === 0 || !row[0]) continue;

          let rawNum = numIdx >= 0 ? row[numIdx] : row[0];
          rawNum = rawNum.replace(/\D/g, "");
          if (rawNum.length < 12) continue;

          const cardLast4 = rawNum.slice(-4);
          const cardName = (nameIdx >= 0 && row[nameIdx]) ? row[nameIdx] : "";
          const cardExp = row[expIdx] || "";
          const cardCvv = row[cvvIdx] || "";
          if (!cardExp || !cardCvv) continue;
          const cardPass = (passIdx >= 0 && row[passIdx]) ? row[passIdx] : "";
          let cardBrand = (brandIdx >= 0 && row[brandIdx]) ? row[brandIdx] : "";
          if (!cardBrand) {
            if (rawNum.startsWith("4")) cardBrand = "Visa";
            else if (rawNum.startsWith("5")) cardBrand = "Mastercard";
            else if (rawNum.startsWith("3")) cardBrand = "Amex";
            else if (rawNum.startsWith("6")) cardBrand = "RuPay";
            else cardBrand = "Virtual Card";
          }
          const cardLabel = (labelIdx >= 0 && row[labelIdx]) ? row[labelIdx] : `Virtual Card ${i}`;

          parsedCards.push({
            id: `virtual_${Date.now()}_${i}`,
            label: cardLabel,
            number: rawNum.replace(/(\d{4})(?=\d)/g, "$1 "),
            last4: cardLast4,
            name: cardName,
            expiry: cardExp,
            cvv: cardCvv,
            password: cardPass,
            brand: cardBrand,
            isVirtual: true,
            color: gradients[(i - 1) % gradients.length]
          });
        }

        if (parsedCards.length === 0) {
          alert("Could not find valid card numbers in the uploaded CSV.");
          return;
        }

        const response = await fetch(`${apiBase}/import-cards`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cards: parsedCards }),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || `Server returned ${response.status}`);
        // The backend REPLACES its card list with this import, so the UI must show exactly the same
        // list in the same order; otherwise card_index would point at a different card on the server.
        setCards(parsedCards);
        setSelectedCardIndex(0);
        addLog(`Imported ${parsedCards.length} payment card(s) into the local session.`, "SUCCESS");
      } catch (err) {
        alert("Failed to parse CSV: " + err.message);
      }
    };
    reader.readAsText(file);
    if (csvInputRef.current) csvInputRef.current.value = "";
  };

  // Submit OTP handler
  const handleSubmitOtp = async () => {
    if (!otpCode || otpCode.trim().length === 0) {
      alert("Please enter the verification OTP");
      return;
    }
    setOtpSubmitting(true);
    addLog(`Submitting the verification code to ${brandName}...`, "ACTION");
    try {
      const res = await fetch(`${apiBase}/submit-otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ otp: otpCode.trim() }),
      });
      const data = await res.json();
      if (res.ok) {
        addLog("Verification code accepted by the local backend.", "SUCCESS");
        setOtpCode("");
        setOtpRequired(false);
      } else {
        throw new Error(data.error || `Server returned ${res.status}`);
      }
    } catch (err) {
      addLog(`Failed to send OTP: ${err.message}`, "ERROR");
    } finally {
      setOtpSubmitting(false);
    }
  };

  // Start the selected store's checkout flow.
  const handleStartBot = async () => {
    if (!apiBase || !availablePaymentMethods.includes(paymentMethod)) return;
    if (["starting", "running", "awaiting_otp", "awaiting_upi_qr", "awaiting_bank", "awaiting_confirmation"].includes(botStatus)) return;
    if (quantity > 1 && !confirmAutoPlace) {
      setConfigurationError("Confirm automated final order submission before starting bulk checkout.");
      return;
    }
    if (CARD_METHODS.includes(paymentMethod) && !cards.length) {
      setConfigurationError("Import a card or configure AUTOMATION_CARDS_FILE before selecting card payment.");
      return;
    }
    if (paymentMethod === "netbanking" && !bankName.trim()) {
      setConfigurationError("Choose the bank for Net Banking.");
      return;
    }
    setConfigurationError("");
    setCurrentStep(1);
    setNotification(null);

    addLog(`[START] Starting the ${brandName} checkout flow...`, "START");

    try {
      const res = await fetch(`${apiBase}/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          account: selectedAccount,
          product_name: product?.name || `${brandName} Smartphone`,
          product_url: productUrl,
          expected_price: unitPriceNum || undefined,
          quantity,
          confirm_auto_place: confirmAutoPlace,
          card_index: selectedCardIndex,
          // Dummy test card: "card check" only (the bot opens the store's card form and stops; nothing typed)
          card_form_check: CARD_METHODS.includes(paymentMethod) && Boolean(cards[selectedCardIndex]?.test),
          payment_method: paymentMethod,
          upi_id: paymentMethod === "upi" ? upiId.trim() : "",
          bank_name: paymentMethod === "netbanking" ? bankName.trim() : "",
          gst_number: gstNumber,
          gst_business_name: gstBusinessName,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || `Server returned ${res.status}`);
      }
      setBotStatus("starting");
      startPolling();

    } catch (err) {
      setBotStatus("error");
      addLog(`Failed to start automation bot: ${err.message}`, "ERROR");
    }
  };

  // ---------------- Bulk purchase: many separate orders, one after another (PRD 3.3) ----------------
  const [bulkTotal, setBulkTotal] = useState("");
  const [bulkPerOrder, setBulkPerOrder] = useState(1);
  // the smart plan fills Units per order / profiles until the person changes them by hand
  const [bulkTouched, setBulkTouched] = useState({ perOrder: false, accounts: false });
  const [bulkAccounts, setBulkAccounts] = useState([1]);
  const [bulkCheck, setBulkCheck] = useState(null);
  const [bulkConfirm, setBulkConfirm] = useState(false);
  // Rehearsal: every order runs to its final step on its profile and is stopped there; nothing is ordered.
  const [bulkRehearsal, setBulkRehearsal] = useState(false);
  const [bulkConfirmText, setBulkConfirmText] = useState("");
  const [bulkBatch, setBulkBatch] = useState(null);
  const [bulkError, setBulkError] = useState("");

  const bulkTotalNum = parseInt(bulkTotal, 10) || 0;
  const bulkPerOrderNum = Math.min(MAX_BULK_QUANTITY, Math.max(1, parseInt(bulkPerOrder, 10) || 1));
  const bulkOrderCount = bulkTotalNum > 0 ? Math.ceil(bulkTotalNum / bulkPerOrderNum) : 0;
  const bulkRunning = bulkBatch?.status === "running";
  // the server lists profiles 1–10 for every store; only those with a login ID are set up (others say "Profile N")
  const configuredProfiles = new Set((profileAccounts || []).filter((a) => a.email).map((a) => Number(a.account)));
  const configuredKey = [...configuredProfiles].sort().join(",");
  // 10 Dec 2026: every set-up profile is ticked by default (was profile 1 only)
  useEffect(() => {
    if (!bulkTouched.accounts && configuredKey) setBulkAccounts(configuredKey.split(",").map(Number));
  }, [configuredKey, bulkTouched.accounts]);
  // The same store rules as the backend (store_rules.py via /bulk/check), checked while the person types.
  useEffect(() => {
    if (!apiBase || bulkTotalNum < 1) {
      setBulkCheck(null);
      return undefined;
    }
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`${apiBase}/bulk/check`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ payment_method: paymentMethod, total_units: bulkTotalNum, units_per_order: bulkPerOrderNum,
            accounts: bulkAccounts, expected_price: unitPriceNum || undefined, rehearsal: bulkRehearsal,
            product_url: productUrl || undefined, product_name: product?.name || undefined }),
        });
        const data = await res.json();
        if (!active || !res.ok) return;
        setBulkCheck(data);
        const smart = data.smart;
        if (smart && smart.units_per_order > 0 && !bulkTouched.perOrder && smart.units_per_order !== bulkPerOrderNum) setBulkPerOrder(smart.units_per_order);
      } catch {
        /* the check is advisory; the backend refuses the same things on Start */
      }
    }, 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [apiBase, paymentMethod, bulkTotalNum, bulkPerOrderNum, bulkAccounts, unitPriceNum, bulkRehearsal, bulkTouched.perOrder]);
  const bulkErrors = bulkCheck?.errors || [];
  const bulkWarnings = bulkCheck?.warnings || [];
  const smartPlan = bulkCheck?.smart || null;
  const smartDiffers = smartPlan && smartPlan.units_per_order > 0 && (smartPlan.units_per_order !== bulkPerOrderNum
    || smartPlan.profiles.join(",") !== [...bulkAccounts].sort().join(","));
  const applySmartPlan = () => {
    if (!smartPlan) return;
    setBulkPerOrder(smartPlan.units_per_order);
    setBulkAccounts(smartPlan.profiles);
    setBulkTouched({ perOrder: false, accounts: false });
  };

  useEffect(() => {
    if (!apiBase) return undefined;
    let active = true;
    const poll = async () => {
      try {
        const res = await fetch(`${apiBase}/bulk/status`);
        const data = await res.json();
        if (active && res.ok && data.status !== "idle") setBulkBatch(data);
        // 9 Dec 2026: the single-run poll stops 25 s after an order finishes, so order 2's approval bar never
        // appeared during a bulk run. While a batch is running / paused, keep the live status poll alive.
        if (active && res.ok && ["running", "paused"].includes(data.status) && !pollTimerRef.current) startPolling();
      } catch {
        /* status is best-effort; errors show on the next action */
      }
    };
    poll();
    if (!bulkRunning) return () => { active = false; };
    const timer = setInterval(poll, 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [apiBase, bulkRunning]);

  const toggleBulkAccount = (id) =>
    setBulkAccounts((prev) =>
      prev.includes(id) ? (prev.length > 1 ? prev.filter((a) => a !== id) : prev) : [...prev, id].sort()
    );

  const handleBulkStart = async () => {
    setBulkError("");
    try {
      const res = await fetch(`${apiBase}/bulk/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          product_name: product?.name || `${brandName} Smartphone`,
          product_url: productUrl,
          expected_price: unitPriceNum || undefined,
          payment_method: paymentMethod,
          upi_id: paymentMethod === "upi" ? upiId.trim() : "",
          bank_name: paymentMethod === "netbanking" ? bankName.trim() : "",
          card_index: selectedCardIndex,
          // Dummy test card: "card check" only (the bot opens the store's card form and stops; nothing typed)
          card_form_check: CARD_METHODS.includes(paymentMethod) && Boolean(cards[selectedCardIndex]?.test),
          gst_number: gstNumber,
          gst_business_name: gstBusinessName,
          total_units: bulkTotalNum,
          units_per_order: bulkPerOrderNum,
          accounts: bulkAccounts,
          confirm_bulk: bulkRehearsal || bulkConfirm,
          confirm_total_units: bulkRehearsal ? String(bulkTotalNum) : bulkConfirmText.trim(),
          rehearsal: bulkRehearsal,
          pause_seconds: 5,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Server returned ${res.status}`);
      setBulkBatch(data);
      addLog(`[BULK] ${data.id}: ${data.total_units} units as ${data.orders_planned} orders started.`, "START");
      startPolling();
    } catch (err) {
      setBulkError(err.message);
    }
  };

  const handleBulkStop = async () => {
    try {
      const res = await fetch(`${apiBase}/bulk/stop`, { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Server returned ${res.status}`);
      setBulkBatch(data);
      addLog("[BULK] Stop requested. The current order is cancelled; no further orders will start.", "SYSTEM");
    } catch (err) {
      setBulkError(err.message);
    }
  };

  const bulkControl = async (action, body) => {
    try {
      const res = await fetch(`${apiBase}/bulk/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {}),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Server returned ${res.status}`);
      addLog(`[BULK] ${action}: ${data.status || data.message || "ok"}`, "SYSTEM");
      const st = await fetch(`${apiBase}/bulk/status`).then((r) => r.json()).catch(() => null);
      if (st && st.status !== "idle") setBulkBatch(st);
    } catch (err) {
      setBulkError(err.message);
    }
  };

  // The bot is paused at the final step; the user has checked the live view and approves this order.
  const isQrStep = Boolean(finalPending) && paymentMethod === "upi" &&
    /qr|pay now|place your order and pay|pay with upi/i.test(finalPending?.label || "");

  const isBankStep = Boolean(finalPending) && ["netbanking", "cards", "emi"].includes(paymentMethod);

  const handleApproveFinal = async () => {
    setApproving(true);
    try {
      const res = await fetch(`${apiBase}/approve-final`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // one-time id of the pause on screen: a stale or replayed approval is refused by the server
        body: JSON.stringify({ approval_id: finalPending?.approval_id }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `Server returned ${res.status}`);
      addLog(`Approved: ${data.label}${data.total ? ` (total ${data.total})` : ""}. Placing the order…`, "SYSTEM");
      setFinalPending(null);
    } catch (error) {
      addLog(`Could not approve: ${error.message}`, "ERROR");
    } finally {
      setApproving(false);
    }
  };

  const handleResetBot = async () => {
    try {
      const response = await fetch(`${apiBase}/stop`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `Server returned ${response.status}`);
      setBotStatus("cancelled");
      addLog("Stop requested. Check the browser to confirm its current state.", "SYSTEM");
    } catch (error) {
      addLog(`Could not stop automation: ${error.message}`, "ERROR");
    }
  };

  return (
    <div className="samsung-bulk-modal-overlay" onClick={onClose}>
      <div
        className={`samsung-bulk-modal-container${["starting", "running", "awaiting_otp", "awaiting_confirmation", "awaiting_upi_qr", "awaiting_bank"].includes(botStatus) || bulkRunning ? " is-running" : ""}`}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="samsung-bulk-header">
          <div className="samsung-bulk-header-left">
            <span
              className="samsung-logo-badge"
              style={
                isApple
                  ? { background: "#0071e3", boxShadow: "0 0 15px rgba(0, 113, 227, 0.5)" }
                  : brandKey === "croma"
                  ? { background: "#00b259", boxShadow: "0 0 15px rgba(0, 178, 89, 0.5)" }
                  : brandKey === "flipkart"
                  ? { background: "#2874f0", color: "#fff", boxShadow: "0 0 15px rgba(40, 116, 240, 0.5)" }
                  : brandKey === "amazon"
                  ? { background: "#ff9900", color: "#111", boxShadow: "0 0 15px rgba(255, 153, 0, 0.5)" }
                  : brandKey === "vivo"
                  ? { background: "#415fff", color: "#fff", boxShadow: "0 0 15px rgba(65, 95, 255, 0.5)" }
                  : brandKey === "reliance"
                  ? { background: "#e11b22", boxShadow: "0 0 15px rgba(225, 27, 34, 0.5)" }
                  : brandKey === "jiomart"
                  ? { background: "#008ecc", boxShadow: "0 0 15px rgba(0, 142, 204, 0.5)" }
                  : brandKey === "oppo"
                  ? { background: "#008b47", boxShadow: "0 0 15px rgba(0, 139, 71, 0.5)" }
                  : {}
              }
            >
              {brandLogo}
            </span>
            <div className="header-titles">
              <h2>{brandName} Checkout Automation</h2>
              <p>Store checkout automation • Connected to <code>{apiBase || "unavailable"}</code></p>
            </div>
          </div>
          <div className="samsung-bulk-header-right">
            <span className={`bot-status-pill status-${botStatus}`}>
              {botStatus === "idle" && "Bot Idle"}
              {botStatus === "starting" && "Starting"}
              {botStatus === "running" && "Bot Running"}
              {botStatus === "awaiting_otp" && "Verification Required"}
              {botStatus === "awaiting_confirmation" && (finalPending ? "Waiting for your approval" : "Store / bank action required")}
              {botStatus === "awaiting_upi_qr" && "Waiting for UPI payment"}
              {botStatus === "awaiting_bank" && "Waiting for bank payment"}
              {botStatus === "completed" && "Completed"}
              {botStatus === "cancelled" && "Purchase Cancelled (Alert Sent)"}
              {botStatus === "error" && (notification?.status === "COD not available" ? "COD not available" : "Error")}
            </span>
            <button type="button" className="bulk-modal-close-btn" onClick={onClose} aria-label="Close">
              ✕
            </button>
          </div>
        </div>

        {/* Modal Body */}
        <div className="samsung-bulk-body">
          {/* Left Column: Device & Order Specs */}
          <div className="bulk-col bulk-col-product">
            <div className="bulk-section-card">
              <h3 className="section-title">Product</h3>
              <div className="bulk-product-preview">
                <img src={product?.image} alt={product?.name} className="bulk-product-img" />
                <div className="bulk-product-meta">
                  <h4>{product?.name}</h4>
                  <p className="bulk-product-price">Unit Price: <strong>{product?.price}</strong></p>
                  <p className="bulk-product-seller">Store: {product?.seller || `${brandName} Official Store`}</p>
                </div>
              </div>

              <p className="section-hint">
                Bulk checkout is supported for up to {MAX_BULK_QUANTITY} units. The final estimated total may differ from the store's total.
              </p>

              {/* Order Calculation */}
              <div className="bulk-pricing-summary">
                <div className="pricing-row">
                  <span>Unit Price:</span>
                  <span>₹{Math.round(unitPriceNum).toLocaleString("en-IN")}</span>
                </div>
                <div className="pricing-row">
                  <span>Quantity:</span>
                  <input
                    aria-label="Order quantity"
                    type="number"
                    min="1"
                    max={MAX_BULK_QUANTITY}
                    step="1"
                    value={quantity}
                    onChange={(event) => {
                      const nextQuantity = Math.min(
                        MAX_BULK_QUANTITY,
                        Math.max(1, Math.floor(Number(event.target.value) || 1)),
                      );
                      setQuantity(nextQuantity);
                      setConfirmAutoPlace(false);
                    }}
                  />
                </div>
                <div className="pricing-row total-row">
                  <span>Total Estimated:</span>
                  <span className="total-val">₹{Math.round(estimatedTotalPrice).toLocaleString("en-IN")}</span>
                </div>
              </div>

              {/* Delivery Address Card */}
              <div className="bulk-address-card">
                <div className="address-header">
                  <span>Shipping Details</span>
                </div>
                <p className="address-lines">
                  Shipping information is read from the local browser profile or environment settings. Personal details are not returned by the API.
                </p>
                {autoPicked && <p className="auto-picked-note">{autoPicked}</p>}
                <div style={{ marginTop: "8px", display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <label htmlFor="checkout-gst-pick">GST invoice:</label>
                  <select
                    id="checkout-gst-pick"
                    value={gstRegistry.some((g) => g.gstin === gstNumber) ? gstNumber : gstNumber ? "custom" : ""}
                    onChange={(e) => {
                      const picked = gstRegistry.find((g) => g.gstin === e.target.value);
                      if (picked) {
                        setGstNumber(picked.gstin);
                        setGstBusinessName(picked.name);
                      } else if (e.target.value === "") {
                        setGstNumber("");
                        setGstBusinessName("");
                      } else {
                        setGstNumber(" ");
                      }
                    }}
                  >
                    <option value="">No GST invoice</option>
                    {gstRegistry.map((g) => (
                      <option key={g.gstin} value={g.gstin}>{g.name} · {g.gstin}</option>
                    ))}
                    <option value="custom">Other GSTIN…</option>
                  </select>
                </div>
                {gstNumber && (
                  <div style={{ marginTop: "6px", display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <input
                      id="croma-gst-number"
                      type="text"
                      value={gstNumber.trim()}
                      onChange={(e) => setGstNumber(e.target.value.toUpperCase())}
                      placeholder="15-character GSTIN"
                      maxLength={15}
                    />
                    <input
                      id="checkout-gst-business"
                      type="text"
                      value={gstBusinessName}
                      onChange={(e) => setGstBusinessName(e.target.value)}
                      placeholder="Legal business name"
                      maxLength={120}
                    />
                  </div>
                )}
                <p className="address-lines" style={{ fontSize: "11px", marginTop: "4px" }}>
                  {isCroma
                    ? "Entered on the Croma checkout page."
                    : brandName === "Flipkart"
                      ? "Applied with 'Use GST Invoice' on Flipkart's order summary; the run stops before payment if Flipkart does not show the GSTIN."
                      : brandName === "Amazon"
                        ? "Amazon needs an Amazon Business account with this GSTIN saved; the run stops before payment if it is not on the order."
                        : "GST invoices are not automated for this store."}{" "}
                  The GSTIN's state (07 = Delhi) should match the delivery address.
                </p>
              </div>
            </div>
          </div>

          {/* Middle Column: Multi-Account & Payment Rotation */}
          <div className="bulk-col bulk-col-config">
            {(STORE_NOTES[brandKey] || []).length > 0 && (
              <div className="bulk-section-card store-notes-card" role="note" aria-label="Store limits and warnings">
                <h3 className="section-title">{brandName} limits & warnings</h3>
                <ul className="store-notes-list">
                  {STORE_NOTES[brandKey].map((note) => <li key={note}>{note}</li>)}
                </ul>
              </div>
            )}
            {/* Account Selector */}
            <div className="bulk-section-card">
              <h3 className="section-title">
                Browser Profile
                <span className="section-badge">Local</span>
              </h3>
              <p className="section-hint">Choose one of the local browser profiles configured for this store:</p>
              <div className="accounts-grid">
                {DEFAULT_ACCOUNTS.map((acc) => {
                  const configured = profileAccounts.find((p) => p.account === acc.id) || {};
                  return (
                    <button
                      key={acc.id}
                      type="button"
                      className={`account-card ${selectedAccount === acc.id ? "active" : ""}`}
                      onClick={() => {
                        setSelectedAccount(acc.id);
                        addLog(
                          `Switched active profile to Account ${acc.id} (${acc.profile})` +
                            (configured.email ? ` - login ID ${configured.email}.` : " - no login ID set.")
                        );
                      }}
                    >
                      <span className="account-avatar"></span>
                      <div className="account-details">
                        <span className="account-name">{configured.label || acc.name}</span>
                        <span className="account-desc">
                          {configured.email || "No ID set (uses browser session)"}
                          {configured.gst_number ? ` • GST ${configured.gst_number}` : ""}
                        </span>
                      </div>
                      {selectedAccount === acc.id && <span className="account-check">✓</span>}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Payment Method Selector */}
            <div className="bulk-section-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3 className="section-title" style={{ margin: 0 }}>
                  Payment Method
                  <span className="section-badge" style={{ background: "#00b259" }}>{availablePaymentMethods.length} Available</span>
                </h3>
              </div>
              <p className="section-hint" style={{ marginTop: "4px" }}>Select payment option for {brandName} checkout:</p>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: "8px", marginTop: "10px" }}>
                {[
                  { id: "cards", label: "Credit / Debit Cards", icon: "", desc: "Use a locally configured card" },
                  { id: "emi", label: "EMI on Cards", icon: "", desc: "Use the configured card with EMI" },
                  { id: "upi", label: "UPI", icon: "", desc: "Your UPI ID (optional); you approve in your UPI app" },
                  { id: "cod", label: "Cash on Delivery", icon: "", desc: "Choose COD if the store offers it" },
                  { id: "netbanking", label: "Net Banking", icon: "", desc: "Pick your bank; you log in at the bank" },
                ].filter((option) => availablePaymentMethods.includes(option.id)).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    style={{
                      background: paymentMethod === opt.id ? "rgba(0, 178, 89, 0.22)" : "rgba(255, 255, 255, 0.04)",
                      border: paymentMethod === opt.id ? "1.5px solid #00b259" : "1px solid rgba(255, 255, 255, 0.1)",
                      borderRadius: "8px",
                      padding: "8px 10px",
                      textAlign: "left",
                      cursor: "pointer",
                      display: "flex",
                      flexDirection: "column",
                      gap: "2px",
                      transition: "all 0.15s ease"
                    }}
                    onClick={() => {
                      setPaymentMethod(opt.id);
                      addLog(`Selected payment method: ${opt.label}`);
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                      <span>{opt.icon}</span>
                      <strong style={{ color: "#fff", fontSize: "11px" }}>{opt.label}</strong>
                    </div>
                    <span style={{ fontSize: "9.5px", color: "#94a3b8" }}>{opt.desc}</span>
                  </button>
                ))}
              </div>

              {paymentMethod === "upi" && (
                <div style={{ marginTop: "8px", padding: "8px 10px", background: "rgba(0,0,0,0.25)", borderRadius: "6px", display: "flex", alignItems: "center", gap: "8px" }}>
                  <span style={{ fontSize: "11px", color: "#cbd5e1" }}>UPI ID:</span>
                  <input
                    type="text"
                    value={upiId}
                    onChange={(e) => setUpiId(e.target.value)}
                    placeholder="name@bank (optional)"
                    style={{ flex: 1, background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.15)", borderRadius: "4px", padding: "4px 8px", color: "#fff", fontSize: "11px" }}
                  />
                </div>
              )}

              {(paymentMethod === "upi" || paymentMethod === "netbanking") && (
                <p className="card-check-note">
                  The bot stops at the store's "Pay" button for your approval. After you approve, you finish the
                  payment yourself ({paymentMethod === "upi" ? "UPI PIN in your UPI app" : "login on your bank's page"}); the bot never sees it.
                </p>
              )}
              {paymentMethod === "netbanking" && (
                <div style={{ marginTop: "8px", display: "flex", alignItems: "center", gap: "8px" }}>
                  <span style={{ fontSize: "11px", color: "#cbd5e1" }}>Bank:</span>
                  <select value={bankName} onChange={(e) => setBankName(e.target.value)}
                    style={{ flex: 1, background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.15)", borderRadius: "4px", padding: "4px 8px", color: "#fff", fontSize: "11px" }}>
                    <option value="">Choose your bank…</option>
                    {[...new Set(["HDFC Bank", "ICICI Bank", "State Bank of India", "Axis Bank", "Kotak Mahindra Bank", "Punjab National Bank", "Bank of Baroda", "Yes Bank", "IDFC FIRST Bank", "IndusInd Bank", ...(bankName ? [bankName] : [])])].map((b) => <option key={b} value={b}>{b}</option>)}
                  </select>
                </div>
              )}

              {paymentMethod === "cod" && (
                <div style={{ marginTop: "8px", padding: "8px 12px", background: "rgba(16, 185, 129, 0.12)", border: "1px solid rgba(16, 185, 129, 0.3)", borderRadius: "6px", display: "flex", alignItems: "center", gap: "8px" }}>
                  <span style={{ fontSize: "16px" }}></span>
                  <span style={{ fontSize: "11px", color: "#a7f3d0" }}>
                    <strong>COD selected:</strong> The store may place an order automatically. Review the item, address, and payment details in the visible browser.
                  </span>
                </div>
              )}
            </div>

            {["cards", "card", "credit_debit", "emi"].includes(paymentMethod) && (
            <>
            {/* Rotating Cards Selector with Import CSV */}
            <div className="bulk-section-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 8 }}>
                <h3 className="section-title" style={{ margin: 0, lineHeight: 1.3 }}>
                  Payment Card Rotation
                  <span className="section-badge">{cards.length} Cards</span>
                </h3>
                {/* Hidden File Input for CSV */}
                <input
                  type="file"
                  ref={csvInputRef}
                  accept=".csv"
                  style={{ display: "none" }}
                  onChange={handleCsvImport}
                />
                <button
                  type="button"
                  style={{
                    background: "linear-gradient(135deg, #00b259 0%, #008b47 100%)",
                    color: "#fff",
                    border: "none",
                    borderRadius: "6px",
                    padding: "5px 10px",
                    fontSize: "11px",
                    fontWeight: "600",
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    gap: "5px",
                    boxShadow: "0 2px 8px rgba(0, 178, 89, 0.3)"
                  }}
                  onClick={() => csvInputRef.current?.click()}
                  title="Upload CSV to auto-read virtual cards & passwords"
                >
                  Import CSV
                </button>
              </div>

              {cards[selectedCardIndex]?.test && (
                <p className="card-check-note">
                  Dummy test card → <b>card check</b>: the bot chooses card payment, opens the store's card form
                  and stops there. No card number is typed and nothing is ordered.
                </p>
              )}
              <div className="cards-slider">
                {cards.length ? cards.map((card, idx) => (
                    <div
                      key={card.id || idx}
                      className={`virtual-card ${selectedCardIndex === idx ? "active-card" : ""}`}
                      style={{ background: card.color || CARD_GRADIENTS[0] }}
                      onClick={() => {
                        setSelectedCardIndex(idx);
                        addLog(`Selected ${card.label} (${card.brand} ending ${card.last4}).`);
                      }}
                    >
                      <div className="card-top">
                        <span className="card-chip"></span>
                        <span className="card-brand">{card.brand}</span>
                      </div>
                      <div className="card-number">•••• •••• •••• {card.last4}</div>
                      <div className="card-bottom">
                        <span className="card-lbl">Stored locally for this session</span>
                      </div>
                    </div>
                  )) : (
                    <p className="section-hint">
                      No card is configured. Import a local CSV or set AUTOMATION_CARDS_FILE on the backend.
                    </p>
                  )}
              </div>
            </div>
            </>
            )}

            {quantity > 1 && (
            <div className="bulk-section-card">
              <h3 className="section-title">Several units in one order</h3>
              {quantity > 1 && (
                <label style={{ display: "flex", gap: "8px", alignItems: "flex-start", marginTop: "10px", color: "#fbbf24", fontSize: "12px" }}>
                  <input
                    type="checkbox"
                    checked={confirmAutoPlace}
                    onChange={(event) => {
                      setConfirmAutoPlace(event.target.checked);
                      setConfigurationError("");
                    }}
                  />
                  <span>I authorize automated final order submission for this bulk quantity.</span>
                </label>
              )}
            </div>
            )}

            {/* Bulk purchase: many separate orders */}
            <div className="bulk-section-card">
              <h3 className="section-title">
                Bulk purchase (many orders)
                <span className="section-badge">{bulkRehearsal ? "Rehearsal" : "Real orders"}</span>
              </h3>
              <p className="section-hint">
                Buys the total as separate orders, one after another, using the payment method and GST above.
                Each order stops for your approval and the batch stops at the first order that is not confirmed.
                With UPI / net banking the batch goes on by itself once the store shows the payment as done.
              </p>
              <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center", fontSize: "13px" }}>
                <label>
                  Total units{" "}
                  <input type="number" min="1" max="500" value={bulkTotal} disabled={bulkRunning}
                    onChange={(e) => setBulkTotal(e.target.value)} style={{ width: "80px" }} aria-label="Total units" />
                </label>
                <label>
                  Units per order{" "}
                  <input type="number" min="1" max={MAX_BULK_QUANTITY} value={bulkPerOrder} disabled={bulkRunning}
                    onChange={(e) => { setBulkPerOrder(e.target.value); setBulkTouched((t) => ({ ...t, perOrder: true })); }}
                    style={{ width: "60px" }} aria-label="Units per order" />
                </label>
              </div>
              <div style={{ marginTop: "8px", fontSize: "12px" }}>
                Profiles to rotate:{" "}
                {DEFAULT_ACCOUNTS.filter((acc) => !configuredProfiles.size || configuredProfiles.has(acc.id) || bulkAccounts.includes(acc.id)).map((acc) => (
                  <label key={acc.id} style={{ marginRight: "8px" }}>
                    <input type="checkbox" checked={bulkAccounts.includes(acc.id)} disabled={bulkRunning}
                      onChange={() => { toggleBulkAccount(acc.id); setBulkTouched((t) => ({ ...t, accounts: true })); }} /> {acc.id}
                  </label>
                ))}
              </div>
              {bulkTotalNum > 0 && (
                <p className="section-hint" style={{ marginTop: "6px" }}>
                  Plan: <strong>{bulkOrderCount} {bulkOrderCount === 1 ? "order" : "orders"}</strong> ({bulkPerOrderNum} per order
                  {bulkTotalNum % bulkPerOrderNum ? `, last one ${bulkTotalNum % bulkPerOrderNum}` : ""}), rotating
                  profiles {bulkAccounts.join(", ")}. Estimated ₹{(unitPriceNum * bulkTotalNum).toLocaleString("en-IN")}.
                </p>
              )}
              {smartPlan && (
                <div className="smart-plan" data-testid="smart-plan">
                  <div><strong>Smart plan:</strong> {smartPlan.orders} {smartPlan.orders === 1 ? "order" : "orders"} ·{" "}
                    {smartPlan.plan.map((o) => `${o.quantity} on profile ${o.account}`).join(", ")}
                    {smartPlan.shortfall ? <> · <strong>{smartPlan.shortfall} not covered</strong></> : null}
                  </div>
                  {smartPlan.why.map((w) => <div key={w} className="smart-why">{w}</div>)}
                  {smartDiffers && !bulkRunning && (
                    <button type="button" className="smart-apply" onClick={applySmartPlan}>Use smart plan</button>
                  )}
                </div>
              )}
              {bulkErrors.map((w) => (
                <p key={w} role="alert" className="bulk-msg bulk-msg-error">✕ {w}</p>
              ))}
              {bulkWarnings.map((w) => (
                <p key={w} role="status" className="bulk-msg bulk-msg-warn">⚠ {w}</p>
              ))}
              <label style={{ display: "flex", gap: "8px", alignItems: "flex-start", marginTop: "8px", color: "#93c5fd", fontSize: "12px" }}>
                <input type="checkbox" checked={bulkRehearsal} disabled={bulkRunning}
                  onChange={(e) => setBulkRehearsal(e.target.checked)} aria-label="Rehearsal" />
                <span>Rehearsal: run every order to its final step on its profile, then stop it there. Nothing is ordered.</span>
              </label>
              <label style={{ display: "flex", gap: "8px", alignItems: "flex-start", marginTop: "8px", color: "#fbbf24", fontSize: "12px" }}>
                <input type="checkbox" checked={bulkConfirm} disabled={bulkRunning}
                  onChange={(e) => setBulkConfirm(e.target.checked)} />
                <span>I confirm {bulkOrderCount || "these"} real {bulkOrderCount === 1 ? "order" : "orders"} will be placed automatically.</span>
              </label>
              <label style={{ display: "block", marginTop: "6px", fontSize: "12px" }}>
                Type the total units ({bulkTotalNum || "?"}) to confirm:{" "}
                <input type="text" value={bulkConfirmText} disabled={bulkRunning}
                  onChange={(e) => setBulkConfirmText(e.target.value)} style={{ width: "70px" }} aria-label="Confirm total units" />
              </label>
              <div style={{ display: "flex", gap: "8px", marginTop: "10px" }}>
                <button type="button" className="bulk-btn" onClick={handleBulkStart}
                  disabled={!apiBase || bulkRunning || bulkTotalNum < 1 || bulkErrors.length > 0 || (!bulkRehearsal && (!bulkConfirm || bulkConfirmText.trim() !== String(bulkTotalNum)))}>
                  {bulkRehearsal ? "Start rehearsal" : "Start bulk purchase"}
                </button>
                <button type="button" className="bulk-btn" onClick={() => bulkControl("pause")}
                  disabled={!bulkBatch || bulkBatch.status !== "running"}>
                  Pause
                </button>
                <button type="button" className="bulk-btn" onClick={() => bulkControl("resume", { job_id: bulkBatch?.id })}
                  disabled={!bulkBatch || !["paused", "failed", "stopped"].includes(bulkBatch.status)}>
                  Resume
                </button>
                <button type="button" className="bulk-btn" onClick={handleBulkStop}
                  disabled={!bulkBatch || !["running", "paused"].includes(bulkBatch.status)}>
                  Cancel bulk
                </button>
              </div>
              {bulkError && <p style={{ color: "#f87171", fontSize: "12px", marginTop: "6px" }}>{bulkError}</p>}
              {bulkBatch && bulkBatch.status !== "idle" && (
                <div style={{ marginTop: "10px", fontSize: "12px" }}>
                  <strong>{bulkBatch.id}</strong>: {bulkBatch.status.toUpperCase()}, {bulkBatch.orders_done}/{bulkBatch.orders_planned} orders,{" "}
                  {bulkBatch.units_done}/{bulkBatch.total_units} units. {bulkBatch.message}
                  {(bulkBatch.items || []).length > 0 && (
                    <table className="bulk-units">
                      <thead><tr><th>#</th><th>Profile</th><th>Qty</th><th>State</th><th>Detail</th><th></th></tr></thead>
                      <tbody>
                        {bulkBatch.items.map((u) => (
                          <tr key={u.idx} className={`unit-${u.status.toLowerCase()}`}>
                            <td>{u.idx}</td><td>{u.account}</td><td>{u.quantity}</td>
                            <td><strong>{u.status.replace("_", " ")}</strong>{u.attempts > 1 ? ` (try ${u.attempts})` : ""}</td>
                            <td>{u.order_id || (u.detail || "").slice(0, 70)}</td>
                            <td>
                              {u.status === "REQUIRES_REVIEW" && (
                                <>
                                  <button type="button" className="bulk-btn small" title="I checked My Orders: this order exists"
                                    onClick={() => bulkControl("review", { job_id: bulkBatch.id, index: u.idx, resolution: "confirmed" })}>Placed</button>
                                  <button type="button" className="bulk-btn small" title="I checked My Orders: no order was placed"
                                    onClick={() => bulkControl("review", { job_id: bulkBatch.id, index: u.idx, resolution: "not_placed" })}>Not placed</button>
                                </>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                  {!(bulkBatch.items || []).length && (bulkBatch.results || []).length > 0 && (
                    <ol style={{ margin: "6px 0 0 16px", padding: 0 }}>
                      {bulkBatch.results.map((r) => (
                        <li key={r.index}>
                          Order {r.index}: profile {r.account}, qty {r.quantity}, <strong>{r.status}</strong>
                          {r.detail ? `: ${r.detail}` : ""}
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Right Column: Execution Stepper & Terminal Console */}
          <div className="bulk-col bulk-col-terminal">
            {/* Pipeline Stepper */}
            <div className="bulk-section-card">
              <h3 className="section-title">Checkout steps</h3>
              <div className="pipeline-steps">
                {pipelineSteps.map((st) => {
                  let stepState = "pending";
                  if (currentStep > st.id || botStatus === "completed") stepState = "done";
                  else if (currentStep === st.id) stepState = "active";

                  return (
                    <div key={st.id} className={`pipeline-step step-${stepState}`}>
                      <div className="step-circle">
                        {stepState === "done" ? "✓" : st.id}
                      </div>
                      <div className="step-info">
                        <span className="step-title">{st.name}</span>
                        <span className="step-desc">{st.desc}</span>
                      </div>
                      {stepState === "active" && <span className="step-pulse" />}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Payment Gateway Alert / UPI QR Code / COD Confirmation Banner */}
            {notification && (botStatus === "completed" || botStatus === "cancelled" || botStatus === "awaiting_upi_qr" || botStatus === "awaiting_bank" || botStatus === "awaiting_confirmation") && (() => {
              const statusUpper = (notification.status || "").toUpperCase();
              const reasonUpper = (notification.reason || "").toUpperCase();
              const isCodConfirmed = Boolean(
                statusUpper.includes("COD") ||
                statusUpper.includes("CASH ON DELIVERY")
              );
              const isUpiActive = Boolean(
                !isCodConfirmed &&
                (statusUpper.includes("UPI") || reasonUpper.includes("UPI")) &&
                !statusUpper.includes("CART") &&
                !statusUpper.includes("EMPTY") &&
                !statusUpper.includes("DECLINED")
              );
              const isSuccessBanner = isCodConfirmed || isUpiActive;

              return (
                <div style={{
                  background: isSuccessBanner
                    ? "linear-gradient(90deg, rgba(16, 185, 129, 0.25), rgba(6, 182, 212, 0.2))"
                    : "linear-gradient(90deg, rgba(239, 68, 68, 0.25), rgba(245, 158, 11, 0.2))",
                  border: isSuccessBanner
                    ? "1px solid rgba(16, 185, 129, 0.6)"
                    : "1px solid rgba(239, 68, 68, 0.6)",
                  borderRadius: "10px",
                  padding: "14px 18px",
                  marginBottom: "14px",
                  display: "flex",
                  alignItems: "flex-start",
                  gap: "14px",
                  boxShadow: isSuccessBanner
                    ? "0 4px 20px rgba(16, 185, 129, 0.25)"
                    : "0 4px 20px rgba(239, 68, 68, 0.25)"
                }}>
                  <span style={{ fontSize: "30px", marginTop: "2px" }}>
                    {isCodConfirmed ? "" : isUpiActive ? "" : "⚠"}
                  </span>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <strong style={{
                        color: isSuccessBanner ? "#34d399" : "#f87171",
                        fontSize: "14px",
                        letterSpacing: "0.5px"
                      }}>
                        {notification.status ? notification.status.toUpperCase() : "ALERT"}
                      </strong>
                      <span style={{
                        background: isSuccessBanner ? "#10b981" : "#ef4444",
                        color: "#fff",
                        fontSize: "10px",
                        padding: "2px 8px",
                        borderRadius: "4px",
                        fontWeight: "700"
                      }}>
                        {isCodConfirmed ? "COD CONFIRMED" : isUpiActive ? "UPI FLOW ACTIVE" : "ACTION REQUIRED"}
                      </span>
                    </div>

                    {isCodConfirmed ? (
                      <>
                        <p style={{ margin: "6px 0 0", color: "#f1f5f9", fontSize: "13px", lineHeight: "1.5" }}>
                          <strong>Cash on Delivery:</strong> {notification.reason || "Review the order status in the store browser."}
                        </p>
                      </>
                    ) : isUpiActive ? (
                      <>
                        <p style={{ margin: "6px 0 0", color: "#f1f5f9", fontSize: "13px", lineHeight: "1.5" }}>
                          <strong>UPI flow active:</strong> Continue and verify the payment in the visible store browser.
                        </p>
                        <div style={{ marginTop: "8px", display: "flex", gap: "10px", alignItems: "center" }}>
                          <a
                            href={`${apiBase}/live-view`}
                            target="_blank"
                            rel="noreferrer"
                            style={{
                              display: "inline-flex",
                              alignItems: "center",
                              gap: "6px",
                              background: "#10b981",
                              color: "#fff",
                              padding: "6px 14px",
                              borderRadius: "6px",
                              fontSize: "12px",
                              fontWeight: "700",
                              textDecoration: "none"
                            }}
                          >
                            ↗ Open Live View
                          </a>
                          <span style={{ fontSize: "11px", color: "#94a3b8" }}>
                            Or scan from the Live view below
                          </span>
                        </div>
                      </>
                    ) : (
                      <>
                        <p style={{ margin: "6px 0 0", color: "#f1f5f9", fontSize: "13px", lineHeight: "1.5" }}>
                          <strong>Reason:</strong> {notification.reason || "Action required on payment portal."}
                        </p>
                        <div style={{ marginTop: "6px", padding: "6px 10px", background: "rgba(0,0,0,0.35)", borderRadius: "6px", fontSize: "11px", color: "#94a3b8" }}>
                          <strong>Notice:</strong> Check the live view to complete or verify your checkout.
                        </div>
                      </>
                    )}
                  </div>
                </div>
              );
            })()}

            {/* Live Streaming Terminal & Desktop Screen Mirror */}
            <div className="bulk-section-card terminal-card">
              <div className="terminal-header">
                <div className="screen-view-tabs">
                  <button
                    type="button"
                    className={`screen-tab-btn ${screenTab === "screen" ? "active" : ""}`}
                    onClick={() => setScreenTab("screen")}
                  >
                    Live view
                  </button>
                  <button
                    type="button"
                    className={`screen-tab-btn ${screenTab === "terminal" ? "active" : ""}`}
                    onClick={() => setScreenTab("terminal")}
                  >
                    Activity log
                  </button>
                </div>
                <span className={`terminal-badge ${screenTab === "screen" ? "badge-screen" : ""}`}>
                  {screenTab === "screen" ? "Live" : "LIVE STREAM"}
                </span>
              </div>

              {botStatus === "error" && notification?.status === "COD not available" && (
                <div className="final-approval-panel" role="status" style={{ background: "#fffbeb", borderColor: "#f59e0b", color: "#78350f" }}>
                  <div>
                    <strong>Cash on Delivery is not available on {brandName} for this item right now.</strong>
                    <p>{notification.reason} The store only offers online payment (UPI / cards / netbanking) here.</p>
                  </div>
                </div>
              )}

              {upi && <UpiPayPanel upi={upi} clock={clock} brandName={brandName} />}

              {finalPending && (
                <div className="final-approval-panel" role="alert">
                  <div>
                    <strong>Final step reached. Nothing has been submitted yet.</strong>
                    <p>
                      The bot stopped before <b>“{finalPending.label}”</b>
                      {finalPending.total ? <> · page shows total <b>{finalPending.total}</b></> : null}.
                      Check the product, address, quantity and payment in the live view below.
                      {isQrStep && " Approving opens the store's UPI QR here; the order is placed only when you pay it."}
                      {isBankStep && " Approving opens the bank / card payment page in the window on your second screen; log in or enter the OTP there. The order is placed only when that payment succeeds."}
                    </p>
                    {finalPending.price_warning && (
                      <p className="final-price-warning">⚠ {finalPending.price_warning}</p>
                    )}
                  </div>
                  <div className="final-approval-actions">
                    <button type="button" className="final-approve-btn" onClick={handleApproveFinal} disabled={approving}>
                      {approving ? "Approving…" : (isQrStep ? "Approve & show UPI QR" : isBankStep ? "Approve & open the payment page" : "Approve and place order")}
                    </button>
                    <button type="button" className="final-cancel-btn" onClick={handleResetBot} disabled={approving}>
                      Stop, do not order
                    </button>
                  </div>
                </div>
              )}

              {screenTab === "screen" ? (
                <div className="desktop-screen-viewport">
                  <div className="screen-browser-bar">
                    <div className="screen-url-bar">
                      <span className="lock-icon"></span>
                      <span className="url-text">{liveUrl || "https://www.samsung.com/in/"}</span>
                    </div>
                    <span className="browser-profile-tag">account_{selectedAccount}</span>
                    <a
                      href={`${apiBase}/live-view`}
                      target="_blank"
                      rel="noreferrer"
                      className="btn-popout-screen"
                      title="Open full live Chrome screen stream in a separate tab or window"
                    >
                      ↗ Open in new tab
                    </a>
                  </div>
                  <div className="screen-display-area">
                    {liveScreenshot ? (
                      <div className="screen-img-wrapper">
                        <img src={liveScreenshot} alt="Live Chrome Desktop Screen" className="screen-live-img" />
                        <span className="screen-live-tag">Live</span>
                      </div>
                    ) : (
                      <div className="screen-idle-placeholder">
                        <div className="placeholder-icon"></div>
                        <h4>Live view will appear here</h4>
                        <p>Active Profile: <code>account_{selectedAccount}</code></p>
                        <p className="placeholder-sub">
                          Click <strong>"Start Checkout Flow"</strong> or <strong>"Launch Browser Profile"</strong> to stream Chrome live here.
                        </p>
                        <div className="os-hint-box">
                          The store page is shown here while the run is active.
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="terminal-output">
                  {logs.map((log, index) => (
                    <div key={index} className={`terminal-line ${log.includes("SUCCESS") ? "line-success" : log.includes("START") ? "line-start" : log.includes("ACTION") ? "line-action" : log.includes("HANDOFF") ? "line-handoff" : ""}`}>
                      {log}
                    </div>
                  ))}
                  <div ref={logsEndRef} />
                </div>
              )}
            </div>

            {/* Controls */}
            <div className="bulk-actions-footer">
              <button
                type="button"
                className="btn-launch-browser"
                onClick={handleLaunchBrowser}
                disabled={!apiBase || browserLaunching || ["starting", "running", "awaiting_otp", "awaiting_upi_qr", "awaiting_bank", "awaiting_confirmation"].includes(botStatus)}
              >
                {browserLaunching ? "Launching..." : "Launch Browser Profile"}
              </button>
              {["running", "awaiting_otp", "awaiting_upi_qr", "awaiting_bank", "awaiting_confirmation"].includes(botStatus) ? (
                <button
                  type="button"
                  className="btn-stop-bot"
                  onClick={handleResetBot}
                >
                  Stop Automation
                </button>
              ) : (
                <button
                  type="button"
                  className="btn-start-bot"
                  onClick={handleStartBot}
                  disabled={!apiBase || !availablePaymentMethods.includes(paymentMethod) || (quantity > 1 && !confirmAutoPlace)}
                >
                  ▶ Start Checkout Flow
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Floating Interactive OTP Pop-Out Window */}
        {(botStatus === "awaiting_otp" || otpRequired) && (
          <div
            style={{
              position: "absolute",
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
              background: "rgba(5, 10, 20, 0.88)",
              backdropFilter: "blur(8px)",
              zIndex: 9999,
              display: "flex",
              justifyContent: "center",
              alignItems: "center",
              animation: "fadeIn 0.25s ease-out",
            }}
          >
            <div
              style={{
                width: "480px",
                maxWidth: "92%",
                background: "linear-gradient(145deg, #111827 0%, #1f2937 100%)",
                border: "2px solid #00b259",
                borderRadius: "16px",
                padding: "26px",
                boxShadow: "0 20px 50px rgba(0, 178, 89, 0.35)",
                textAlign: "center",
                color: "#fff",
              }}
            >
              <div style={{ fontSize: "42px", marginBottom: "8px" }}></div>
              <h3 style={{ margin: "0 0 6px", fontSize: "20px", fontWeight: "700", color: "#f9fafb" }}>
                {brandName} Login OTP Verification
              </h3>
              <p style={{ margin: "0 0 16px", fontSize: "13px", color: "#9ca3af", lineHeight: "1.5" }}>
                Enter the verification code sent to the account signed in to the visible browser.
              </p>

              {/* Digital OTP Input Box */}
              <div style={{ margin: "18px 0" }}>
                <input
                  type="text"
                  maxLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleSubmitOtp();
                  }}
                  autoFocus
                  placeholder="• • • • • •"
                  style={{
                    width: "220px",
                    padding: "12px",
                    fontSize: "24px",
                    fontWeight: "700",
                    letterSpacing: "8px",
                    textAlign: "center",
                    background: "#030712",
                    border: "2px solid #10b981",
                    borderRadius: "10px",
                    color: "#34d399",
                    outline: "none",
                    boxShadow: "0 0 15px rgba(16, 185, 129, 0.3)",
                  }}
                />
              </div>

              {/* Action Buttons */}
              <div style={{ display: "flex", flexDirection: "column", gap: "10px", marginTop: "20px" }}>
                <button
                  type="button"
                  disabled={otpSubmitting || !otpCode}
                  onClick={handleSubmitOtp}
                  style={{
                    background: "linear-gradient(135deg, #10b981 0%, #059669 100%)",
                    color: "#fff",
                    border: "none",
                    padding: "12px",
                    borderRadius: "8px",
                    fontSize: "14px",
                    fontWeight: "700",
                    cursor: otpSubmitting || !otpCode ? "not-allowed" : "pointer",
                    boxShadow: "0 4px 15px rgba(16, 185, 129, 0.4)",
                    transition: "transform 0.1s ease",
                  }}
                >
                  {otpSubmitting ? `Submitting OTP to ${brandName}...` : "✓ Submit OTP & Continue Checkout"}
                </button>

                <div style={{ display: "flex", gap: "10px" }}>
                  <button
                    type="button"
                    onClick={() => {
                      window.open(`${apiBase}/live-view`, `${brandName}OTPStream`, "width=540,height=700,resizable=yes,scrollbars=yes");
                    }}
                    style={{
                      flex: 1,
                      background: "rgba(255, 255, 255, 0.08)",
                      border: "1px solid rgba(255, 255, 255, 0.18)",
                      color: "#e2e8f0",
                      padding: "8px",
                      borderRadius: "6px",
                      fontSize: "12px",
                      cursor: "pointer",
                    }}
                  >
                    ↗ Open in new tab Floating Window
                  </button>
                  <button
                    type="button"
                    onClick={() => setOtpRequired(false)}
                    style={{
                      background: "transparent",
                      border: "none",
                      color: "#9ca3af",
                      padding: "8px",
                      fontSize: "12px",
                      cursor: "pointer",
                      textDecoration: "underline",
                    }}
                  >
                    Dismiss
                  </button>
                </div>
              </div>

              <div style={{ marginTop: "14px", fontSize: "11px", color: "#6b7280" }}>
                <strong>Tip:</strong> You can also open the live view in a new tab and enter the OTP there there or right here in this floating window.
              </div>
            </div>
          </div>
        )}
        {configurationError && (
          <div className="bulk-config-error" role="alert">
            {configurationError}
          </div>
        )}
      </div>
    </div>
  );
}



function UpiPayPanel({ upi, clock, brandName }) {
  const left = upi.deadline ? Math.max(0, Math.round(upi.deadline - clock / 1000)) : null;
  const mmss = left === null ? "" : `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
  if (upi.state === "paid") {
    return (
      <div className="upi-pay-panel is-paid" role="status">
        <strong>Payment received · order placed on {brandName}</strong>
        <p>{upi.order_id ? <>Order ID <b>{upi.order_id}</b> · </> : null}Paid {upi.kind === "bank" ? "at the bank" : "by UPI"}; {brandName} confirmed the order. It is on the Orders page.</p>
      </div>
    );
  }
  if (upi.state === "failed" || upi.state === "expired") {
    return (
      <div className="upi-pay-panel is-failed" role="alert">
        <strong>Payment not completed · no order was placed</strong>
        <p>{upi.detail}</p>
      </div>
    );
  }
  if (upi.state !== "waiting") return null;
  if (upi.kind === "bank") {
    return (
      <div className="upi-pay-panel is-waiting is-bank" role="status" aria-live="polite">
        <div className="upi-pay-text">
          <strong>Finish the payment at your bank{upi.amount ? <> · {upi.amount}</> : null}</strong>
          <p>The bank's page is open in the {brandName} window on your second screen. Log in (net banking) or enter the
            card OTP there; nothing is typed for you.</p>
          <p className="upi-wait"><span className="upi-dot" /> Waiting for the payment… the order is confirmed here as soon as {brandName} shows it.</p>
          <p className="upi-timer">{mmss ? <>Watching for {mmss} more</> : null}</p>
        </div>
      </div>
    );
  }
  return (
    <div className="upi-pay-panel is-waiting" role="status" aria-live="polite">
      <div className="upi-qr-box">
        {upi.qr ? <img src={upi.qr} alt={`${brandName} UPI QR code`} /> : <div className="upi-qr-loading">Opening the store's QR…</div>}
      </div>
      <div className="upi-pay-text">
        <strong>Pay by UPI{upi.amount ? <> · {upi.amount}</> : null}</strong>
        <p>Scan this QR with any UPI app (Google Pay, PhonePe, Paytm, BHIM) and approve the payment there.
          It is {brandName}'s own QR, read live from the store page.</p>
        <p className="upi-wait"><span className="upi-dot" /> Waiting for the payment… the order is confirmed here as soon as {brandName} shows it.</p>
        <p className="upi-timer">{upi.expiry ? <>Store QR timer: {upi.expiry} · </> : null}{mmss ? <>Watching for {mmss} more</> : null}</p>
      </div>
    </div>
  );
}
