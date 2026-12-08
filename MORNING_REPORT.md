# Morning report: 6 Dec 2026

> **Historical document** (6 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), design: [HLD](docs/HLD.md) / [LLD](docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

All work is local (no GitHub / cloud). **No real order was placed; no checkout was run.** Details per step: `CHANGES.md` (Steps 16-19). App: http://127.0.0.1:5077 (`./tools/run_app.sh`).

## What you asked for → what's done (verified)

| You asked | Result | How it was verified |
|---|---|---|
| Search must fetch the real, original product, not random ones | ✅ Server-side relevance gate (same rules as the UI) + accessory guard. Monitor search: Amazon kept **1 of 80**, Flipkart 2 (both ED340CUR J0), nothing unrelated in pills/grid | parity test on 27 queries; live; screen |
| Work for other products, not only phones | ✅ Flipkart, JioMart, Croma, Amazon: laptops, TVs, earbuds, monitors. **Phone results unchanged** (same titles/prices/links on the same pages) | per-store old-vs-new comparison; live; real-HTML tests |
| Parameters: name, model, specs, colour, price, bank & other offers, delivery, max quantity | ✅ where the store shows them, read live from the product page; "Not available from <store>" otherwise (table below) | 10 tests on saved real pages; live; screen |
| Nothing synthetic | ✅ Removed: typed-in bank offers, fake PIN "1-2 days" checker, fake default specs, random Flipkart seller names, default ratings (Flipkart 4.3, Croma 4.2), "Amazon Verified Seller", JioMart "Express Delivery" claim | tests + screen |
| Cron to detect website/DOM changes | ✅ **Store Health**: real test search + product-page read on each store every 6 h; ok / degraded / failing + alert on worsening | 7 tests; live (4 OK, Reliance failing); screen |
| Payment gateway knowledge | ✅ `PAYMENT_GATEWAY_STATUS.md` (what exists per store, what's verified, gaps) | from code + tests |
| Proof of PRD scope | ✅ `proof/PRD_highlighted_full.png`: "product" ×21, "phone" ×3 (examples only) | rendered from the .docx |

### Live details per store (real today)
| | Amazon | Flipkart | JioMart | Croma |
|---|---|---|---|---|
| Delivery date | ✅ | ✅ | ❌ | ❌ |
| Bank offers | ✅ (3-4) | ✅ (~12, with validity) | ❌ | ❌ |
| Max qty / order | ❌ not on page | ❌ not on page | ✅ | ❌ |
| Colour / seller / specs | ✅ | ✅ | ✅ | ❌ (JS page) |

## Checks run at the end
- Backend: **101 tests, 100 pass** (Xiaomi test needs data that doesn't exist)
- Frontend: build OK; comparison + render tests pass; lint issues **20 → 9** (all remaining were in the original code)
- Live, through the app: 6 searches × 5 stores (phones, laptop, TV, earbuds, monitor); Reliance 403 on all
- Screen: monitor search (no random products), live offers popup, Amazon product page, Store Health

## Bugs found and fixed along the way (would have hit the demo)
- Flipkart **random seller names** on every card (picked from a hard-coded list)
- Product page **fake PIN checker** ("available in 1-2 days" for any PIN) and **fake specs** (Snapdragon/6000 mAh shown even for iPhones)
- JioMart **"Case for boAt 141"** returned as the boAt Airdopes 141 → accessory guard
- Flipkart title fallback that would have let laptops into phone searches (caught by a real-HTML test before release)

## Not done / honest limits
- Reliance blocked (403); Croma live details need its JavaScript page; delivery dates are for the store's default location
- No live checkout; GST entry + Net Banking Croma-only; one global delivery address
- Bank-offer "effective price" no longer shown in comparisons (only live offers on the product page)

## My suggestions (brainstorm)
1. **Before any bulk run:** do 1 live COD order per store with a test ID, watched end to end, then cancel. This is the biggest unknown left.
2. **PIN-based delivery:** send the user's PIN code to Amazon/Flipkart/JioMart so delivery dates and stock are for the real address.
3. **Croma live details:** use a real browser (like the checkout already does) to read offers/delivery after the page's JavaScript runs.
4. **Price history:** store every scraped price (not only watched ones) → charts, "lowest in 30 days", better alerts.
5. **Best total cost:** once live offers are fetched for each store's listing, compute the real effective price per store (only from live offers).
6. **Per-ID addresses and GST** in `accounts.json`, and GST entry on Amazon/Flipkart business checkout.
7. **Deployment:** a small server (or office machine) running the backend + schedulers, with HTTPS and a login, because checkout controls real money.
8. **Reliance:** ask the original developer how it worked before; otherwise read it through a logged-in browser like checkout does.

Team message: `TEAM_UPDATE.txt` (plain text, ready to paste).
