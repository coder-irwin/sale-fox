# Security policy

## Reporting
Report vulnerabilities **privately** to the repository owner (GitHub: `coder-irwin`). Do not open a public issue. Please include steps to reproduce and the affected version or commit.

## Scope and design
Sale-Fox is a single-operator, local application (binds 127.0.0.1). Key controls are described in [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md):
- API token (`~/.sale-fox/api_token`, 0600) + HttpOnly SameSite=Strict session cookie; optional `/login` mode;
- Host allowlist (DNS rebinding), Origin check, CORS allowlist, rate limits on sensitive routes;
- final purchase approval requires a one-time `approval_id`; the bot never completes a payment;
- no storage of passwords, OTPs, card numbers or CVVs; personal data masked in API summaries, with reveals audited;
- Docker: non-root, read-only root filesystem, all capabilities dropped.

## Handling secrets
- `creds.txt`, `.env`, `accounts.json`, `tools/mail.env`, card CSVs, databases and logs are git-ignored.
- Rotate the API token: `python security.py rotate`.
- If a secret is ever committed, rotate it first, then remove it from history.
