# Sale-Fox: High-Level Design (HLD)
**Version:** 7 Dec 2026 (replaces the 6 Dec version, now in `docs/archive/`).

**Status labels:**
- ✅ verified live
- 🧪 verified with tests / dry run
- 📋 not built

## 1. Purpose
Sale-Fox is a price-intelligence and purchasing gateway for Indian e-commerce stores, built for one operator team running on one machine. It does five things:
1. search any product on 10 stores at once;
2. show real prices plus every bank offer, with the price after each offer and whether it applies;
3. watch prices and alert on real drops;
4. buy through the stores' own checkouts with several IDs / GSTINs / payment methods, singly or in bulk, **always pausing for human approval before the final click**;
5. track every order (ID, account, GST, address, status, live tracking, cancel).

## 2. Context
```
 Operator (browser) ──► Sale-Fox dashboard (React, served by Flask on 127.0.0.1:5077)
                              │  token cookie / header
                              ▼
                      Flask API (app.py + security.py)
     ┌──────────────┬────────┴─────────┬──────────────────┬────────────────┐
  scraper registry   offers / GST       checkout engines    schedulers        SQLite
  (10 stores)        (price_breakdown)  (Selenium, per-     (price watch,     (data/salefox.sqlite3)
     │                  │                store profiles)     tracking, health)
     ▼                  ▼                   ▼
  store websites / official-store APIs   store checkouts in the operator's signed-in Chrome profiles
                                          (stop at approval / payment boundary)
```
External systems:
- the 10 store websites;
- rediffmail inboxes (OTP reading, read-only);
- SMTP (optional);
- the operator's banks / UPI apps (operator only, never automated).

## 3. Capability status (7 Dec 2026)
| Store | Search | Offers / GST | Checkout |
|---|---|---|---|
| Flipkart | ✅ | ✅ offers grid; GST via checkout probe | ✅ COD placed + cancelled; ✅ UPI / Net Banking boundary; card check |
| Amazon | ✅ | ✅ "See all offers" | ✅ COD placed + cancelled; ✅ Net Banking boundary; UPI not offered on tested order |
| Croma | ✅ | ✅ (browser profile) | 🧪 code; disabled by default |
| JioMart | ✅ | ✅ (browser profile) | 🧪 |
| Reliance Digital | ✅ via browser profile (plain HTTP is 403) | ✅ | 🧪 |
| Samsung | ✅ (no invented prices) | listed price only | 🧪 |
| Apple, vivo, OPPO, Mi | ✅ live official-store data | listed price only | 📋 (compare only) |

## 4. Key qualities
- **Honest data:** every price is live, with source / time provenance and store status codes (SUCCESS, NO_MATCH, BLOCKED_BY_STORE …). No hard-coded catalogues or invented prices.
- **Safety:**
  - human approval with a one-time nonce before the final click;
  - price-jump block;
  - nothing paid by the bot (UPI / bank / card steps stay with the person);
  - no card numbers, passwords or OTPs stored.
- **Security:** localhost bind, token + HttpOnly cookie, Host / Origin checks, CORS allowlist, rate limits, masked personal data, audit log.
- **Reliability:** SQLite with WAL and versioned migrations; bulk jobs persisted with idempotency keys, reconciliation and restart recovery.

## 5. Deployment
Single machine (operator's Mac). Docker is provided for the API / dashboard / scrapers. Checkout automation needs the operator's signed-in Chrome profiles, so it runs on the host (see DEPLOYMENT_GUIDE.md).

## 6. Related documents
- LLD.md
- ARCHITECTURE.md
- ARCHITECTURE_DECISIONS.md
- API_DOCUMENTATION.md
- DATABASE_DESIGN.md
- SECURITY_REVIEW.md
- PURCHASING_WORKFLOW.md
- BULK_PURCHASING_DESIGN.md
