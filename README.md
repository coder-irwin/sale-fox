# Sale-Fox: e-commerce price intelligence & purchasing gateway

Sale-Fox searches **10 Indian stores at once**:
- Amazon, Flipkart, Croma, JioMart, Reliance Digital;
- Samsung, Apple, vivo, OPPO and Mi official stores.

It shows live prices with **every bank offer and the price after it**, watches prices for real drops, and places orders through the stores' own checkouts (COD / UPI / Net Banking / cards). **It always pauses for a human "Approve" before the final click, and it never pays by itself.**

> Built for a client. Client-identifying material (requirements document, names, GST numbers, order IDs, account data) is not included in this public repository. Status, limits and evidence are documented in [`docs/`](docs/) and [`evidence/`](evidence/).

## Features
| Area | What it does | Status (9 Dec 2026) |
|---|---|---|
| Search | parallel search on 10 stores, one card per product, most relevant first, per-store status | ✅ live |
| Compare | same model on every store, all colours / storage, lowest price, bank offers with conditions, GST invoice per store | ✅ live |
| Ordering (5 stores) | Amazon, Flipkart, JioMart, Croma, Reliance: cart checks, address, GST, approval pause with the store's total | ✅ real COD orders on Amazon / Flipkart / JioMart; all 5 run live to the final step |
| Payments | COD; UPI (store's QR shown in the app, payment watched); net banking (bank page for the person); cards (OTP stays with the person) | ✅ all 5 to the pay step; real UPI payment on Croma |
| Bulk | units per order, rotating profiles, pause / resume / cancel, rehearsal mode, idempotent, restart-safe | ✅ real on Amazon / Flipkart / JioMart, rehearsal on Croma / Reliance |
| Orders | filters, masked personal data, event history, live tracking, cancel from the dashboard (Flipkart, Amazon, JioMart, Croma) | ✅ |
| Price alerts / store health | thresholds, history, alerts; scheduled store checks | ✅ |
| Security | token + HttpOnly cookie, Host / Origin checks, CORS allowlist, rate limits, audit log | ✅ |

Completion (see [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)): worst case ~60%, realistic ~80%, best case ~95%.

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
AUTOMATION_CHECKOUT_DISABLED="" .venv/bin/python -m unittest discover -p "test_*.py"     # 259 tests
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
- [PROJECT_STATUS](docs/PROJECT_STATUS.md): what is proven, what is not, completion range.
- Design: [HLD](docs/HLD.md), [LLD](docs/LLD.md), [DESIGN](docs/DESIGN.md) (UI flows + safety), [DATABASE_DESIGN](docs/DATABASE_DESIGN.md).
- Integration: [API_DOCUMENTATION](docs/API_DOCUMENTATION.md) (endpoint table generated from the code),
  [STORE_INTEGRATIONS](docs/STORE_INTEGRATIONS.md) (checkout / payment / GST / tracking / cancel per store).
- Development: [DEVELOPMENT_GUIDE](docs/DEVELOPMENT_GUIDE.md) (run, test, rehearse, record, publish, add a store),
  [DEPLOYMENT_GUIDE](docs/DEPLOYMENT_GUIDE.md), [SECURITY_REVIEW](docs/SECURITY_REVIEW.md).
- [KNOWN_ISSUES](docs/KNOWN_ISSUES.md), [CHANGELOG](CHANGELOG.md). Older reports: [docs/README.md](docs/README.md).

## License
Proprietary; all rights reserved. Not licensed for redistribution.
