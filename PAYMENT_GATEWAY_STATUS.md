# Payment gateway / checkout: what exists, what's verified, what's missing (6 Dec 2026)

> **Current (9 Dec 2026):** what each payment step does per store and how far it is verified.

| Store | COD | UPI (QR in our window) | Net banking | Cards |
|---|---|---|---|---|
| Amazon | real orders ✅ | to final step (order created before payment) | bank page | card form |
| Flipkart | real orders ✅ | to final step (QR) | bank page | card form |
| JioMart | real orders ✅ (cart or payment page) | to final step (QR) | bank page | card form |
| Croma | not offered | **real payment ✅** (QR scanned) | bank page (approval before the bank tile) | card form |
| Reliance | not offered (low value) | to final step (QR after Pay Now) | bank page | after Pay Now only |

The bot never pays: UPI PIN, card OTP and bank login stay with the person. Details: [docs/STORE_INTEGRATIONS.md](docs/STORE_INTEGRATIONS.md).
The 6 Dec analysis below is kept for history.

Everything below comes from reading the code and running the tests. **No real checkout has been run on any store**: it places real orders and needs signed-in store profiles.

## How it works today
The checkout is **browser automation**, not a payment API. The backend opens a **visible Chrome window** with a saved profile per store and per ID (`~/.sale-fox/chrome-profiles/<store>/account_1..5`) and clicks through the store's own checkout: product → cart → login → address → payment. The UI streams the screen.
Human steps that stay manual: **login OTP** (typed into the app's popup), **card 3-D Secure / bank OTP**, **UPI approval** on the phone, and Flipkart's captcha if shown.

## Per store (from `automation/payment_systems/__init__.py`)

| Store | Payment methods in code | GST typed on store page | Notes |
|---|---|---|---|
| Amazon | COD, UPI, Card | ❌ (saved with the order only) | largest payment module (card add/CVV flows) |
| Flipkart | COD, UPI, Card | ❌ | most complete COD flow (captcha wait, Order ID capture) |
| Croma | Card, **EMI**, UPI, **Net Banking**, COD | ✅ | only store with Net Banking + GST entry |
| JioMart | COD, UPI, Card | ❌ | |
| Reliance Digital | COD, UPI, Card | ❌ | COD bug fixed (could click Confirm Order without COD) |
| Samsung / Vivo / Apple | in code | – | not showcase stores |

## PRD requirement → status

| PRD item | Status | Verified how |
|---|---|---|
| Multiple ready IDs | ✅ 5 profiles per store; login ID per profile in `accounts.json` (Flipkart's 5 rediffmail IDs set) | tests + API + screen |
| Multiple GST numbers | ⚠️ GST per profile + typed per order, **validated**; **typed into the store page only on Croma** | tests |
| Payment method selection | ✅ in the checkout popup (the PRD says "terminal"; it's the UI) | screen |
| UPI / COD / Card | ✅ in code for all 5 stores | code only, **no live run** |
| Net Banking | ⚠️ **Croma only** | code only |
| Cards via CSV | ✅ CSV import in the popup (session only) or `AUTOMATION_CARDS_FILE` | tests (index-mismatch bug fixed) |
| Bulk purchase (100 one-by-one / sets) | ✅ N orders, ≤10 per order, profile rotation, stops at first unconfirmed order, double confirmation | 11 tests with fake checkouts; **no live run** |
| Order tracking (Order ID, email, GST, address, platform, status) | ✅ Orders page + Excel export | tests; empty until real orders exist |
| Delivery address per order | ⚠️ **one global address** (`AUTOMATION_CUSTOMER_*` settings or the profile's saved address); no per-ID address list yet | code |
| Max quantity available | ⚠️ max **per order** shown where the store exposes it (JioMart: e.g. 5); stores don't publish total stock | live |

## What's needed to run it for real
1. Login IDs (and GST numbers, delivery address) for Amazon, Croma, JioMart, Reliance in `accounts.json` / settings.
2. **One manual OTP login per profile** (opens via "Launch Browser Profile").
3. A decision on test orders (COD + cancel is the safest).
4. Then: one live COD order per store, watched end to end, before any bulk run.

## Known gaps (suggested next work)
- GST entry on Amazon / Flipkart / JioMart / Reliance checkout pages (needs a logged-in session to build and test)
- Net Banking on stores other than Croma
- Per-ID delivery addresses
- Reliance Digital: site blocks automated access (search and checkout untested)
