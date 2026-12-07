# Contributing

1. **Branch** from `main` (`feature/<short-name>`); keep changes focused.
2. **Never commit secrets or personal data:**
   - no `creds.txt`, `.env`, `accounts.json`, tokens, card numbers, real emails / phones / addresses;
   - tests use `example.com` / `salefox.demoN@rediffmail.com` / `9000000045`-style fake values.
3. **Tests:** add or adjust tests with every change, then run the full suite and the dashboard E2E (see README). Don't weaken or delete a test to make it pass; if behaviour changes on purpose, say so in the PR and in `CHANGELOG.md`.
4. **Live store checks** (`SALEFOX_LIVE_TESTS=1`, `tools/live_check.py`) are read-only. **Never place a real order from a test or script.** Real orders need the owner's explicit approval per order.
5. **Data honesty:**
   - no hard-coded prices or catalogues, no invented values;
   - when a store fails, report a status (`BLOCKED_BY_STORE`, `NO_MATCH`…) instead of guessing.
6. **Frontend:** `npm run lint` must pass without new warnings; `npm run build` must succeed.
7. **Docs:** update the matching file in `docs/` and add a `docs/DEVELOPMENT_LOG.md` entry.
8. **Pull requests:** describe what changed, how it was verified (commands + results), and any risk.
