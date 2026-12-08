# Open to-do: path to 100% of the PRD (7 Dec 2026, 20:45)

> **Historical document** (7 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), design: [HLD](docs/HLD.md) / [LLD](docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

Sources merged: PRD, `MASTER_TODO.md` (open rows), `docs/KNOWN_ISSUES.md`, today's live tests.

**Owner key:**
- **US**: we build / fix
- **ME**: Akaash (sign-ins, decisions)
- **CLIENT**: the client (data / accounts)

**Status:** `[ ]` open · `[~]` partly done

## P0: before the next client demo
| # | Task | Owner | Done when | Ref |
|---|---|---|---|---|
| 1 | [ ] Reload every open dashboard tab (Cmd+R) | ME | no 401s in the log | – |
| 2 | [x] ~~Confirm the 11:28 Flipkart order (Aroma NB121 earbuds ₹329, OD100000000000000014) was intended, else cancel~~ → **already Cancelled on Flipkart** (tracking 15:20) | ME | done | – |
| 3 | [ ] **ON HOLD (owner, 20:40).** Amazon F07 order: re-checked at the final step on 7 Dec, Samsung Galaxy F07 Green 64 GB, account 1, pay on delivery, [client locality] address, **order total ₹12,419** (₹12,399 + ₹20 COD fee); not placed | ME | owner says go | KI-15 |
| 4 | [x] ~~Sign in to Croma once ~~ → **not needed: Croma is already signed in** (Akaash). The "login box not found" error was a bot bug, fixed | – | done | C9, KI-20 |
| 5 | [x] ~~Croma~~ → **done 7 Dec 20:31:** account location New Delhi 110058 ([client locality] default address); live UPI run reached Croma's final step 'Generate QR Code' with the approval pause, iPhone 17 256 GB Lavender **₹95,079** (₹94,990 + ₹89 express), then stopped, cart emptied. Payment methods live in a Juspay frame behind an offers pop-up (handled). Croma has no COD. Still: switch Croma on in `AUTOMATION_CHECKOUT_DISABLED` when the owner wants it; GST field on Croma checkout is "GST Information (Optional)" | US | done | C9, B6, KI-4, KI-16, KI-20 |

## P1: PRD gaps (functional)
| # | Task | Owner | Done when | Ref |
|---|---|---|---|---|
| 6 | [ ] Provide 5 IDs each for Amazon / JioMart / Reliance + GST number per ID + delivery addresses + phone numbers | CLIENT | `accounts.json` filled | C11, KI-14 |
| 7 | [ ] Provide Client Co B GST mapping, Flipkart ID 4 PIN, Amazon Business login | CLIENT | stored locally | KI-14 |
| 8 | [ ] Sign in to each new ID once (OTP from rediffmail / phone) | ME + US | every profile reaches checkout | C11 |
| 9 | [~] GST auto-fill on JioMart ("Add GSTIN" in cart) and Reliance ("Get GST Invoice" on order review); allow GSTIN for these stores in validation | US | live run shows the GSTIN on the order page, stopped before pay | B6 |
| 10 | [ ] Amazon Business: GST invoice ordering with the client's business login | US (after 7) | checkout shows the business GSTIN | KI-14 |
| 11 | [ ] Bank offers on brand stores: read Apple's card-cashback popup; re-check Samsung / vivo / OPPO / Mi offer sections (signed in, scrolled) | US | offers shown, or "store shows none" verified by hand | B3, KI-17 |
| 12 | [ ] Ordering on Samsung / Apple / vivo / OPPO official stores: supervised live run to the final step for each | US | paused at final step on each store | KI-5, KI-6 |
| 13 | [ ] Mi store ordering (not built) | US | Mi checkout to the payment step | KI-6 |
| 14 | [~] Card payment: use cards saved on the store, stop at the card form, person enters CVV / OTP (PRD "cards via CSV" stays label + last 4 only; never typing card numbers) | US + ME | live card run reaches the bank OTP page | C7 |
| 15 | [ ] **ON HOLD (owner, 20:40).** Real bulk run: 3 × Aroma NB121 earbuds ₹329 COD on Flipkart IDs 2 / 3 / 4 (₹987), approve each, then cancel. ID 2 reached 'Place Order' ₹329 on 7 Dec | ME approves, US runs | 3 orders confirmed + cancelled; bulk log clean | PRD 3.3 |
| 16 | [ ] Tracking + cancel for JioMart / Reliance orders | US | My Orders read on both stores | F5 |
| 17 | [~] Price-drop alert channels: email (fill `tools/mail.env` SMTP) / WhatsApp or SMS (needs WhatsApp Business / SMS account) | ME (SMTP) + CLIENT (WhatsApp) + US | test alert received | E4, KI-8 |
| 18 | [ ] Deployment: decide where to host; dashboard behind login + TLS; checkout stays on the Mac with the signed-in profiles | ME decides, US builds | reachable URL with login | PRD 3.5, KI-13 |

## P2: reliability and speed
| # | Task | Owner | Done when | Ref |
|---|---|---|---|---|
| 19 | [ ] Amazon bot check: make the browser fallback robust under 10-store load (queue Amazon after the others, or keep a warm Amazon tab) | US | 10 back-to-back searches return exact Amazon matches | KI-21 |
| 20 | [ ] Offers speed: read store pages in parallel windows (now 60–95 s for 5 stores) | US | < 30 s | KI-23 |
| 21 | [ ] HTTP retry with backoff for transient store errors | US | 3 retries logged | A10 |
| 22 | [ ] Amazon titles: strip "Sponsored Ad -" and fix titles without the model name | US | grouped under the right product | KI-22 |
| 23 | [ ] JioMart signed-out offers (e.g. "10% up to ₹10K multi-bank") also read | US | offer appears in compare | KI-18 |
| 24 | [ ] Mi: read variant prices from the product page (now one "from" price) | US | per-storage prices | KI-7 |
| 25 | [ ] Flipkart "Minutes" items: pick the normal listing or set the map pin | US | no "Set Location" stops | C10, KI-3 |
| 26 | [ ] Amazon UPI: re-check on other items / accounts | US | UPI step reached or "not offered" confirmed | KI-2 |

## P3: clean-up
| # | Task | Owner | Ref |
|---|---|---|---|
| 27 | [ ] Store Health page: use the new status wording | US | KI-10 |
| 28 | [ ] 9 frontend lint warnings | US | KI-11 |
| 29 | [ ] Split `unified_automation.py` (3k lines) per store | US | G8 |
| 30 | [ ] Remove `legacy/` duplicate scrapers | US | A11 |
| 31 | [ ] Event history for the 100 imported legacy orders (optional) | US | KI-19 |

**Done today and verified:**
- 10-store search; "ai pulse 2" catalogue-dump fix;
- prices 14 / 14 match store pages;
- one card per product + compare-everywhere;
- full offers on 5 stores;
- GST on Amazon, Flipkart, JioMart, Reliance;
- checkout to the final step on Flipkart, Amazon, Reliance, JioMart;
- approval-guard and cart-cleaning fixes;
- bulk engine; alerts; orders dashboard;
- Docker; CI green.


## Added 7 Dec (evening): owner requests
| # | Task | Owner | Done when |
|---|---|---|---|
| 32 | [~] **Delhi only everywhere ([client locality]: [client delivery address], [client locality]).** Done 7 Dec: searches / compare / offers use 110058; Croma default address + location 110058; Amazon account 1 default address; JioMart account 1 current address; Flipkart IDs 2–4 already had it. **Open:** Reliance needs an email on every address and its profile has none (owner: which email?); Flipkart ID 4 [client locality] address ends in pincode 110045 (should be 110058?) | US + ME (Reliance email, ID 4 pincode) | every account's checkout shows the [client locality] address |
| 33 | [ ] **ON HOLD (owner).** Bulk readiness: same as #15 | ME approves, US runs | 3 confirmed + cancelled, bulk log clean |
| 34 | [~] **Per-store quantity limits (iPhone 17 256 GB, measured 7 Dec):** Reliance 1 per order ("Maximum quantity allowed… exceeded"), JioMart 1 (+ stays at 1), Croma 1 (no + control), Amazon ≥ 9 accepted in the cart stepper. Open: Flipkart (measure during the bulk run), Apple | US | limits table in docs (E2E report) |
| 35 | [ ] **Multi-store bulk planner:** split N units across stores × IDs (cheapest first, within each store's per-account limit), then run the bulk engine per store | US | plan + run for e.g. 10 iPhones across 3 stores |
| 36 | [ ] **iPhone / Apple bulk alternative:** business channels seen on the stores: Croma "B2B Orders", Reliance "Corporate Enquiries", Amazon Business; check Apple's business purchasing | CLIENT contacts + US compares | a quote / channel for ≥ 10 units |
| 37 | [ ] IDs for Croma / Apple / JioMart / Reliance (multi-ID rotation like Flipkart) | CLIENT | accounts.json filled |
| 38 | [x] Visible windows never on the owner's screen: background by default, visible ones on the LG monitor (`AUTOMATION_WINDOW_POSITION`), profile helper forces background | US | done |
| 39 | [ ] **Privacy:** screenshots are no longer published (removed from the repo on 7 Dec, commit f58ca89), but 2 older commits in the public history still contain them, incl. a Reliance checkout showing name, Greater Noida address and mobile. Rewrite the history (force-push) or make the repo private | ME decides, US runs | no screenshot in any public commit |
| 40 | [ ] **From the log review (7 Dec 21:00):** two Amazon bulk jobs started from the dashboard (B-a70985 20:46, B-b2bf29 20:48; AI+ Pulse 2 Black 128 GB, 5 units, COD, account 1) were interrupted by app restarts while emptying the cart; both paused, no orders. Decide: resume or delete. One AI+ Pulse 2 is still in the Amazon cart | ME | jobs resolved |
| 41 | [x] Real order placed from the dashboard 20:46: Amazon 404-0000000-0000003, AI+ Pulse 2 Black 128 GB, COD, ₹11,219, [client locality], arriving 8 Dec (recorded, order row 127) | ME | – |
| 42 | [ ] An old dashboard tab still polls /api/price-alerts every minute with an expired session (401); close it or Cmd+R | ME | no 401s |
| 43 | [ ] Cosmetic log text: the Amazon cart cleaner names removed items "1"; "launched visibly on your desktop" is logged in background mode | US | clear log lines |
| 44 | [ ] **Amazon bulk accounts:** only account 1 is set up (accounts.json); profiles 2–3 exist but are not signed in. More Amazon IDs = client logins + one OTP sign-in each (owner types password / OTP) | CLIENT + ME | 5 Amazon IDs reach checkout |
| 45 | [ ] Amazon did not create a 2nd identical COD order minutes after the first (same item, account, address). For several units use ONE order with quantity (≤ 10 for AI+ Pulse 2) or different accounts | US (docs) | bulk guide updated |
| 46 | [x] Offers & GST read in parallel + cached (11 s / 0 s) | US | done 8 Dec |
| 47 | [x] Search ranking by relevance (grouped + flat views) | US | done 8 Dec |
| 48 | [x] Checkout window: whole live page visible, run layout, professional styling | US | done 8 Dec |
| 49 | [ ] Samsung / Apple / vivo ordering: code exists, no signed-in account; OPPO / Mi: ordering not built | CLIENT IDs + US | each reaches its approval step |
| 50 | [ ] Reliance [client locality] address (needs the email for Reliance's address form) | ME | Reliance checkout shows [client locality] |

