# Bug report (found and fixed during the 6–7 Dec 2026 hardening)

| # | Severity | Bug | Found by | Fix | Status |
|---|---|---|---|---|---|
| 1 | Critical | API open to any website (CORS `*`, no auth) | audit | security.py (token, cookie, Host / Origin, CORS allowlist) | Fixed |
| 2 | Critical | Apple / vivo / OPPO / Mi showed hard-coded or missing prices (iPhone 16 ₹79,900 vs ₹89,900) | live acceptance | live official-store scrapers | Fixed |
| 3 | High | Samsung scraper invented prices for unpriced models ("S25 FE ₹12,999") | live comparison | skip unpriced; lower of promo / price | Fixed |
| 4 | High | UPI reported "payment active / success" even when nothing was clicked | code review | boundary flow; status only after the approved click | Fixed |
| 5 | High | Flipkart "payment options on screen" detected on the order summary (page source / URL) | live card check | visible text + `/payments` only | Fixed |
| 6 | High | `creds.txt` not git-ignored | audit | repo-root .gitignore | Fixed |
| 7 | High | Replayable `/approve-final`; `/click-place-order` bypass | security review | one-time approval_id; route retired | Fixed |
| 8 | Medium | Real card number / CVV / password kept by `/import-cards` | security review | label + last 4 only | Fixed |
| 9 | Medium | Store-cancelled orders stayed "Confirmed" | live order | tracking promotes to "Cancelled by store / seller" | Fixed |
| 10 | Medium | Flipkart cancel missed the late-rendered Cancel link | live cancel | waits up to 20 s | Fixed |
| 11 | Medium | "Reno16" never matched a search for "reno 16" (backend + frontend) | live acceptance | same word / number split for titles | Fixed |
| 12 | Medium | Flipkart "Minutes" (Set Location) surfaced as "no card option" | live card check | explicit stop with reason | Fixed (store limit remains) |
| 13 | Medium | Legacy order import ran into a custom test DB (copied real order rows into a temp file) | E2E | import only into the app's own DB | Fixed |
| 14 | Medium | Duplicate legacy order CSV in `~/.sale-fox` | audit | write removed, file archived | Fixed |
| 15 | Low | Store Health said "page layout may have changed" when a store just lacks the item | audit | status model (NO_MATCH vs PARSE_ERROR) | Fixed (registry); Store Health text still older wording, see open #2 |
| 16 | Low | Amazon cancel picked the search-category dropdown; checkbox not ticked | live cancel (6 Dec) | reason select by option value; JS tick | Fixed |
| 18 | Medium | Login mode served the dashboard page without login (API was protected) | Docker validation | pages redirect to /login | Fixed |
| 19 | Low | Bulk form said "1 real orders"; card header overlapped text | evidence review | singular/plural + spacing | Fixed |
| 17 | Low | Price-jump not checked (₹899 listed → ₹1,198 checkout) | live run | price_jump block + warning | Fixed |

## Open
| # | Severity | Issue | Plan |
|---|---|---|---|
| 1 | Low | 9 lint warnings (unused variables, setState in effect, missing hook deps) | clean up; no user-visible bug found |
| 2 | Low | Store Health page reasons use the older wording | reuse the registry status model |
| 3 | Info | Mi returns one "from" price per model (variants on the product page) | read variant prices from the product page |
| 4 | Info | Amazon showed no UPI option for the tested account / order | re-check on other items / accounts |
