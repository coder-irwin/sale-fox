# Architecture decision records

## ADR-001: Run locally on the operator's machine (not cloud)
- **Status:** accepted (6 Dec 2026).
- **Context:**
  - Checkouts need the operator's signed-in store sessions (Chrome profiles) and their OTP mailboxes.
  - The owner asked for everything to stay local.
- **Decision:** bind to 127.0.0.1; one machine; Docker only for the read-only parts.
- **Consequences:** no multi-user access; remote access needs a login + TLS proxy (`SALEFOX_REQUIRE_LOGIN=1`).

## ADR-002: Human approval before every final purchase click
- **Status:** accepted.
- **Context:** real money and real orders; store pages change; prices can jump at checkout.
- **Decision:**
  - `review_guard` pauses at the final button;
  - approval needs a one-time `approval_id`;
  - a jump of +15% and +₹150 blocks auto-approve;
  - the bot never completes a payment (UPI / bank / card stay with the person).
- **Consequences:** bulk runs need a person present (or COD auto-approve explicitly enabled per batch).

## ADR-003: Live data only; no hard-coded catalogues
- **Status:** accepted (Phase 3).
- **Context:** the Apple / vivo / OPPO "catalogues" showed wrong prices (e.g. iPhone 16 ₹79,900 vs ₹89,900 live).
- **Decision:** read official-store data live; show a status (NO_MATCH, BLOCKED…) instead of a guess; provenance on every product.
- **Consequences:** a store can show "0 · not sold" or "blocked"; this is preferred over invented data.

## ADR-004: SQLite with versioned migrations
- **Status:** accepted (Phase 9).
- **Context:** orders / bulk state were in CSV and JSON files, with no transactions or recovery.
- **Decision:** SQLite (WAL, foreign keys), `schema_version` migrations, one-time legacy import (kept files), backup command.
- **Consequences:** single-writer is fine for one operator; moving to Postgres later only needs `db.py`.

## ADR-005: Token + same-site cookie instead of user accounts
- **Status:** accepted (Phase 2).
- **Context:** one operator; the API was open to any website (CORS `*`).
- **Decision:** random token (0600), HttpOnly SameSite=Strict cookie for the dashboard, header for tools; Host / Origin checks; optional `/login`.
- **Consequences:** no per-user roles; rotating the token logs everyone out.

## ADR-006: Bulk = many single orders with persisted state
- **Status:** accepted (Phase 6).
- **Context:** stores cap quantity per order; a crash mid-batch must not double-order.
- **Decision:**
  - each unit / order is a `bulk_items` row with an idempotency key;
  - reconcile against the order log before running;
  - an unknown outcome after approval → REQUIRES_REVIEW (never retried);
  - after a restart, a running job → paused.
- **Consequences:** slower than parallel ordering, but safe.

## ADR-007: OTP from the account's own mailbox profile
- **Status:** accepted.
- **Decision:** read the code in a dedicated Chrome profile per mailbox; accept only codes received after the request; never store codes.
- **Consequences:** the mailbox must be signed in once by the operator; codes aren't shared across accounts.

## ADR-008: Selenium (not Playwright) for checkout
- **Status:** accepted (inherited, kept).
- **Context:** the existing engines and Chrome profiles were built on Selenium + DevTools ports; Playwright is only listed in requirements.
- **Decision:** keep Selenium; use the same driver for the E2E tests (no new dependency).
