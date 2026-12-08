# Regression report — 9 Dec 2026

The full backend suite was run after every fix made during the 8–9 Dec live runs; it never stayed red.

| Point | Tests | Result |
|---|---|---|
| 7 Dec (end of hardening) | 197 | OK |
| 8 Dec, GST module 2 + UPI QR hand-off | 228 → 242 | OK |
| 8 Dec, order tracking (JioMart / Croma / Reliance) | 242 | OK |
| 8 Dec, cards + net banking, approval-guard fixes | 254 | OK |
| 9 Dec, recording fixes (JioMart COD cart, totals, order IDs, Reliance Pay Now, payment watcher, polling) | 257 | OK |
| 9 Dec, dashboard cancel JioMart / Croma, retries, Amazon / Reliance waits | **259** | **OK** (12 skipped) |
| 9 Dec, dashboard E2E | 11 | OK |
| 9 Dec, GitHub CI on the published copy | – | success |

Tests changed because behaviour changed on purpose (each noted in the test): JioMart / Reliance / Croma GST accepted
(was refused); Croma cancellable (was "not supported"); Amazon thank-you page with a QR on screen is not "paid";
order-confirmation reads visible text instead of raw HTML.
