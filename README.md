# Sale-Fox: e-commerce price intelligence & purchasing gateway

Sale-Fox searches **10 Indian stores at once**:
- Amazon, Flipkart, Croma, JioMart, Reliance Digital;
- Samsung, Apple, vivo, OPPO and Mi official stores.

It shows live prices with **every bank offer and the price after it**, watches prices for real drops, and places orders through the stores' own checkouts (COD / UPI / Net Banking / cards). **It always pauses for a human "Approve" before the final click, and it never pays by itself.**

> Built for a client. Client-identifying material (requirements document, names, GST numbers, order IDs, account data) is not included in this public repository. Status, limits and evidence are documented in [`docs/`](docs/) and [`evidence/`](evidence/).

## Features
| Area | What it does | Status (7 Dec 2026) |
|---|---|---|
| Search | parallel search on 10 stores, exact vs related matches, per-store status ("0 · not sold", "Blocked by site") | ✅ live |
| Compare | listed price, best price with an offer, eligibility ("only with HDFC credit card"), GST invoice check | ✅ Flipkart, Amazon, Croma, JioMart, Reliance |
| Purchase | multi-account / GSTIN checkout, OTP read from the account's mailbox, approval pause with one-time nonce, price-jump block | ✅ Flipkart + Amazon live; others built & tested |
| Bulk | many orders across profiles, persisted state machine, pause / resume / cancel, idempotent, restart-safe | ✅ (sandbox + live pause / cancel) |
| Price alerts | thresholds (target / ₹ / %), history, dedupe, dashboard + email | ✅ |
| Orders | dashboard with filters, sort, paging, masked personal data, live tracking, cancel | ✅ |
| Security | token + HttpOnly cookie, Host / Origin checks, CORS allowlist, rate limits, audit log | ✅ |

## Quick start (macOS)
```bash
cd ecommerce-gateway/sale-fox-backend-main
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
(cd ../sale-fox-frontend-main && npm ci && npm run build)
../../tools/run_app.sh            # → http://127.0.0.1:5077
```
- **Docker** (API, dashboard, search, alerts): `cd ecommerce-gateway && docker compose up -d --build`.
- **Full setup:** [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md).

## Tests
```bash
cd ecommerce-gateway/sale-fox-backend-main
AUTOMATION_CHECKOUT_DISABLED="" .venv/bin/python -m unittest discover -p "test_*.py"     # 197 tests
FRONTEND_DIR=../sale-fox-frontend-main SALEFOX_E2E=1 .venv/bin/python -m unittest test_frontend_e2e   # dashboard E2E
```
CI runs both, plus the frontend lint / build and the Docker build ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## Third-party services & cost
**No paid API, proxy, CAPTCHA solver or AI service is used.**

| Service | Used for | Cost |
|---|---|---|
| The stores' own public websites / APIs | prices, offers, checkout | free |
| rediffmail inboxes (your accounts) | reading login OTPs | free |
| SMTP (e.g. Gmail app password), optional | email alerts | free |

All libraries are open source: Flask, Selenium, requests, curl_cffi, BeautifulSoup, pandas, waitress, React, Vite.

## Repository layout
| Path | Contents |
|---|---|
| `ecommerce-gateway/sale-fox-backend-main/` | Flask API, scrapers, checkout automation, SQLite layer, tests |
| `ecommerce-gateway/sale-fox-frontend-main/` | React 19 dashboard |
| `ecommerce-gateway/Dockerfile`, `docker-compose.yml` | container build |
| `docs/` | HLD, LLD, architecture, ADRs, API, database, security, purchasing, bulk, alerts, orders, QA reports, deployment, roadmap, known issues, final delivery report |
| `evidence/` | 12 screenshots + 3 recordings (personal data masked; sandbox frames labelled) |
| `tools/` | run script, live checks, evidence capture, operator helpers |
| `MASTER_TODO.md`, `CHANGELOG.md`, `CHANGES.md` | task tracker, changelog, detailed change log |

**Not in the repo (kept on the operator's machine):**
- credentials, `accounts.json`, the API token, `mail.env`, order plans;
- runtime data / SQLite, logs and checkout screenshots (these contain personal data);
- virtualenvs and browsers.

## Documentation
Start with [docs/FINAL_DELIVERY_REPORT.md](docs/FINAL_DELIVERY_REPORT.md), then:
- [HLD](docs/HLD.md), [LLD](docs/LLD.md), [ARCHITECTURE](docs/ARCHITECTURE.md);
- [API](docs/API_DOCUMENTATION.md), [SECURITY_REVIEW](docs/SECURITY_REVIEW.md);
- [KNOWN_ISSUES](docs/KNOWN_ISSUES.md).

## License
Proprietary; all rights reserved. Not licensed for redistribution.
