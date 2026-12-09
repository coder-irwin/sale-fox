"""Publish a SANITIZED copy of the project to GitHub. The local project is never modified.

  1. list files with git's own ignore rules (root .gitignore + every .gitignore inside ecommerce-gateway/)
  2. copy them to .publish/sale-fox/ (git-ignored mirror with its own git history)
  3. sanitize the mirror: real login IDs / phones / delivery address -> fake values in code & tests,
     masked (jk***@…, 80******45) in docs
  4. verify: no real identifier or credential left; backend test suite passes on the sanitized copy
  5. commit + push (creates the private repo on first run)

Usage:  python3 tools/publish_github.py [--repo coder-irwin/sale-fox] [--dry-run] [-m "message"]
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = ROOT / "ecommerce-gateway"
MIRROR = ROOT / ".publish" / "sale-fox"
SCAN_GIT = ROOT / ".publish" / "scan.git"
VENV_PY = GATEWAY / "sale-fox-backend-main" / ".venv" / "bin" / "python"
TEXT_EXT = {".py", ".js", ".jsx", ".mjs", ".json", ".md", ".txt", ".sh", ".bat", ".html", ".css", ".yml", ".yaml",
            ".toml", ".cfg", ".example", ".csv", ".env"}
DOC_EXT = {".md", ".txt"}
# Real names / address / extra IDs live in tools/publish_rules.local.json (git-ignored, never published).
_RULES_FILE = ROOT / "tools" / "publish_rules.local.json"
RULES = __import__("json").loads(_RULES_FILE.read_text()) if _RULES_FILE.exists() else {}
NAME_WHITELIST = set(RULES.get("name_whitelist", []))  # names that appear in creds.txt as labels, not secrets
ADDRESS = RULES.get("address", "")
FAKE_ADDRESS = "FLAT 1, DEMO ROAD, SAMPLE NAGAR, New Delhi, 110001"
EXTRA_REAL = RULES.get("extra_real", [])


public_maps_cache = {}


def run(cmd, cwd=None, check=True, env=None, capture=True):
    r = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=capture)
    if check and r.returncode != 0:
        sys.exit(f"FAILED: {' '.join(map(str, cmd))}\n{r.stdout}\n{r.stderr}")
    return r


def real_identifiers():
    src = ""
    for p in (GATEWAY / "creds.txt", GATEWAY / "sale-fox-backend-main" / "accounts.json", ROOT / "tools" / "order_plan.json"):
        if p.exists():
            src += p.read_text(errors="ignore") + "\n"
    mailbox = Path.home() / ".sale-fox" / "chrome-profiles" / "mailbox"
    if mailbox.exists():
        src += " ".join(p.name.replace("_at_", "@") for p in mailbox.iterdir())
    src += " " + " ".join(EXTRA_REAL)
    emails = sorted({e.lower() for e in re.findall(r"[a-z0-9._-]+@(?:rediffmail|gmail|yahoo|outlook)\.com", src, re.I)})
    phones = sorted(set(re.findall(r"(?<!\d)[6-9]\d{9}(?!\d)", src)))
    secrets = set()
    creds = GATEWAY / "creds.txt"
    if creds.exists():
        for line in creds.read_text(errors="ignore").splitlines():
            for tok in re.split(r"[\s,:|;]+", line):
                if (len(tok) >= 6 and "@" not in tok and not re.fullmatch(r"\d{10}", tok)
                        and tok.lower() not in {"password", "flipkart", "amazon"} and tok not in NAME_WHITELIST):
                    secrets.add(tok)
    return emails, phones, secrets


def mask_email(e):
    user, dom = e.split("@")
    return user[:2] + "***@" + dom


def mask_phone(p):
    return p[:2] + "******" + p[-2:]


def list_files():
    SCAN_GIT.parent.mkdir(parents=True, exist_ok=True)
    if not SCAN_GIT.exists():
        run(["git", "init", "-q", "--bare", str(SCAN_GIT)])
    g = ["git", f"--git-dir={SCAN_GIT}", f"--work-tree={ROOT}"]
    top = run(g + ["ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT).stdout.split("\0")
    files = [f for f in top if f and not f.endswith("/") and not f.startswith("ecommerce-gateway/")]
    inner = run(["git", "-C", str(GATEWAY), "ls-files", "--cached", "--others", "--exclude-standard", "-z"]).stdout.split("\0")
    inner = ["ecommerce-gateway/" + f for f in inner if f and (GATEWAY / f).is_file()]
    r = subprocess.run(g + ["check-ignore", "--no-index", "--stdin"], cwd=ROOT, input="\n".join(inner),
                       text=True, capture_output=True)
    ignored = set(r.stdout.splitlines())
    return sorted(f for f in set(files) | {f for f in inner if f not in ignored} if not private_screenshot(f))


# Screenshots of live store pages show names, addresses and phone numbers that text masking cannot reach
# (found 7 Dec 2026: a Reliance checkout screenshot had gone public). Never publish them.
SCREENSHOT_DIRS = ("analysis/", "logs/", "ecommerce-gateway/sale-fox-backend-main/logs/", "ecommerce-gateway/sale-fox-backend-main/screenshots/")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def private_screenshot(path):
    return path.lower().endswith(IMAGE_EXT) and path.startswith(SCREENSHOT_DIRS)


def sanitize(text, suffix, emails, phones):
    fake_email = {e: f"salefox.demo{i}@{e.split('@')[1]}" for i, e in enumerate(emails, 1)}
    fake_phone = {p: "90000000" + p[-2:] for p in phones}  # 9000000045 -> 9000000045
    if suffix in DOC_EXT:
        for e in emails:
            text = re.sub(re.escape(e), mask_email(e), text, flags=re.I)
        for p in phones:
            text = re.sub(rf"(?<!\d){p}(?!\d)", mask_phone(p), text)
        if ADDRESS:
            text = text.replace(ADDRESS, "[client delivery address]")
        if RULES.get("address_regex"):
            text = re.sub(RULES["address_regex"], "[client delivery address]", text, flags=re.I)
        return text
    for e, f in fake_email.items():
        text = re.sub(re.escape(e), f, text, flags=re.I)
        text = re.sub(re.escape(e.replace("@", "%40")), f.replace("@", "%40"), text, flags=re.I)
        text = text.replace(f'"{mask_email(e)}"', f'"{mask_email(f)}"')
    for p, f in fake_phone.items():
        text = re.sub(rf"(?<!\d){p}(?!\d)", f, text)
        text = text.replace(f'"{mask_phone(p)}"', f'"{mask_phone(f)}"')
    if ADDRESS:
        text = text.replace(ADDRESS, FAKE_ADDRESS)
    for a, b in RULES.get("address_tokens", {}).items():
        text = text.replace(a, b)
    return text


# ---- public mode: also remove client / team identity, real order IDs, GSTINs, PRD & team notes ----
PUBLIC_EXCLUDE = {"Product Requirements Document (PRD).docx", "TEAM_UPDATE.txt", "TEAM_QUESTIONS.txt"}
PUBLIC_EXCLUDE_DIRS = ("proof/",)
EXAMPLE_GSTINS = {"27AAPFU0939F1ZV", "22AAAAA0000A1Z0", "07ABCDE1234F1Z2",
                  "07AAACR5055K1Z9", "07AAACR5055K1Z5"}  # sample / public retailer GSTINs used by tests
EXAMPLE_ORDER_IDS = {"OD123456789012345678", "402-1234567-1234567", "123-1234567-1234567", "000-0000000-8675309"}
NAMES = [tuple(x) for x in RULES.get("names", [])]  # longest first


def _gst_check(first14):
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    for i, ch in enumerate(first14):
        v = chars.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return chars[(36 - total % 36) % 36]


def public_clean(text, gst_map, id_map):
    for a, b in NAMES:
        text = re.sub(a, b, text, flags=re.I)
    text = re.sub(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", lambda m: gst_map.get(m.group(0), m.group(0)), text)
    text = re.sub(r"\bOD\d{15,}\b|\b\d{3}-\d{7}-\d{7}\b", lambda m: id_map.get(m.group(0), m.group(0)), text)
    for real, fake in id_map.items():  # also inside URL-encoded strings (no word boundary)
        text = text.replace(real, fake)
    return text


def public_maps(files):
    gsts, ids = set(), set()
    for rel in files:
        try:
            t = (ROOT / rel).read_bytes().decode("utf-8", errors="surrogateescape")
        except OSError:
            continue
        gsts |= set(re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", t))
        ids |= set(re.findall(r"\bOD\d{15,}\b|\b\d{3}-\d{7}-\d{7}\b", t))
    gst_map = {}
    for i, g in enumerate(sorted(gsts - EXAMPLE_GSTINS), 1):
        first14 = g[:2] + "QQQQQ" + f"{i:04d}" + "Q" + g[12] + "Z"
        good = _gst_check(first14)
        valid = _gst_check(g[:14]) == g[14]
        gst_map[g] = first14 + (good if valid else ("A" if good != "A" else "B"))  # keep valid / invalid as in the original
    id_map = {}
    for i, o in enumerate(sorted(ids - EXAMPLE_ORDER_IDS), 1):
        id_map[o] = ("OD" + str(10 ** (len(o) - 3) + i)) if o.startswith("OD") else f"404-0000000-{i:07d}"
    return gst_map, id_map


def build_mirror(files, emails, phones, public=False):
    MIRROR.mkdir(parents=True, exist_ok=True)
    for child in MIRROR.iterdir():  # fresh copy, keep the mirror's git history
        if child.name != ".git":
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    gst_map, id_map = public_maps(files) if public else ({}, {})
    for rel in files:
        if public and (rel in PUBLIC_EXCLUDE or rel.startswith(PUBLIC_EXCLUDE_DIRS)):
            continue
        src, dst = ROOT / rel, MIRROR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        suffix = src.suffix.lower() if src.suffix else ("." + src.name.split(".")[-1] if "." in src.name else "")
        if suffix in TEXT_EXT or src.name in {"Dockerfile", ".gitignore", ".dockerignore"}:
            text = src.read_bytes().decode("utf-8", errors="surrogateescape")
            text = sanitize(text, suffix, emails, phones)
            if public:
                text = public_clean(text, gst_map, id_map)
            dst.write_bytes(text.encode("utf-8", errors="surrogateescape"))
            shutil.copymode(src, dst)
        else:
            shutil.copy2(src, dst)


def verify(emails, phones, secrets, public=False):
    problems = []
    real_tokens = emails + phones + [e.replace("@", "%40") for e in emails] + list(RULES.get("address_tokens", {}))
    if public:
        real_tokens += RULES.get("public_tokens", []) + list(public_maps_cache.get("gsts", []))
        real_tokens += [o for o in public_maps_cache.get("ids", [])]
    for f in MIRROR.rglob("*"):
        if not f.is_file() or ".git" in f.relative_to(MIRROR).parts:
            continue
        if f.suffix.lower() in {".png", ".jpg", ".mp4", ".gz", ".docx", ".ico", ".woff", ".woff2"}:
            continue
        t = f.read_bytes().decode("utf-8", errors="surrogateescape")
        low = t.lower()
        for tok in real_tokens:
            if tok.lower() in low:
                problems.append(f"{f.relative_to(MIRROR)}: real identifier {tok[:2]}***")
        for s in secrets:
            if s in t:
                problems.append(f"{f.relative_to(MIRROR)}: credential-like value {s[:2]}***")
        if f.name in {"creds.txt", "accounts.json", "api_token", "mail.env", "order_plan.json", ".env", "cards.local.json", "client_setup.json"} or ".sqlite3" in f.name:
            problems.append(f"{f.relative_to(MIRROR)}: secret/data file")
    if problems:
        sys.exit("SANITIZE CHECK FAILED:\n  " + "\n  ".join(sorted(set(problems))))
    print("sanitize check: no real identifiers, credentials or secret files in the mirror")


def syntax_check():
    """Name / ID replacement must never break code: compile every .py and lint-parse the frontend."""
    bad = []
    for f in MIRROR.rglob("*.py"):
        if ".git" in f.relative_to(MIRROR).parts:
            continue
        try:
            compile(f.read_bytes(), str(f), "exec")
        except SyntaxError as exc:
            bad.append(f"{f.relative_to(MIRROR)}:{exc.lineno}: {exc.msg}")
    front = GATEWAY / "sale-fox-frontend-main"
    r = subprocess.run(["npx", "--prefix", str(front), "oxlint", str(MIRROR / "ecommerce-gateway" / "sale-fox-frontend-main" / "src")],
                       cwd=front, text=True, capture_output=True)
    if r.returncode != 0:
        bad.append("frontend lint errors:\n" + "\n".join(l for l in (r.stdout + r.stderr).splitlines() if "error" in l.lower())[:3000])
    if bad:
        sys.exit("SYNTAX CHECK FAILED on the sanitized copy:\n  " + "\n  ".join(bad))
    print("syntax check: all Python compiles; frontend lint has no errors")


def run_tests():
    backend = MIRROR / "ecommerce-gateway" / "sale-fox-backend-main"
    env = {**os.environ, "AUTOMATION_CHECKOUT_DISABLED": ""}
    env.pop("AUTOMATION_ORDERS_LOG", None)
    before = {p for p in MIRROR.rglob("*") if ".git" not in p.relative_to(MIRROR).parts}
    r = subprocess.run([str(VENV_PY), "-m", "unittest", "discover", "-p", "test_*.py"], cwd=backend, env=env,
                       text=True, capture_output=True)
    summary = [l for l in r.stderr.splitlines() if l.startswith(("Ran ", "OK", "FAILED", "FAIL:", "ERROR:"))]
    print("tests on sanitized copy:", " | ".join(summary))
    # remove everything the tests created inside the mirror (temp DBs, caches); never publish it
    created = [p for p in MIRROR.rglob("*") if ".git" not in p.relative_to(MIRROR).parts and p not in before]
    for p in sorted(created, key=lambda x: len(x.parts), reverse=True):
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    if r.returncode != 0:
        sys.exit(r.stderr[-3000:])


def publish(repo, message, dry):
    g = ["git", "-C", str(MIRROR)]
    if not (MIRROR / ".git").exists():
        run(g + ["init", "-q", "-b", "main"])
    run(g + ["add", "-A"])
    staged = run(g + ["diff", "--cached", "--stat"]).stdout.strip()
    print(staged.splitlines()[-1] if staged else "no changes to commit")
    if dry:
        print("dry run: not committing / pushing. Mirror:", MIRROR)
        return
    if staged:
        run(g + ["commit", "-q", "-m", message])
    remotes = run(g + ["remote"]).stdout.split()
    if "origin" not in remotes:
        exists = run(["gh", "repo", "view", repo], check=False).returncode == 0
        if exists:
            run(g + ["remote", "add", "origin", f"https://github.com/{repo}.git"])
        else:
            run(["gh", "repo", "create", repo, "--private", "--source", str(MIRROR), "--remote", "origin",
                 "--description", "Sale-Fox: 10-store price intelligence & approval-gated purchasing gateway (private client project)"])
    run(["gh", "auth", "setup-git"], check=False)
    run(g + ["push", "-u", "origin", "main"])
    print("pushed:", f"https://github.com/{repo}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="coder-irwin/sale-fox")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--private-only", action="store_true", help="skip public-mode cleaning (repo is public by default now)")
    ap.add_argument("-m", "--message", default="Sale-Fox: sanitized project snapshot")
    a = ap.parse_args()
    emails, phones, secrets = real_identifiers()
    files = list_files()
    print(f"{len(files)} files selected; {len(emails)} real emails / {len(phones)} phones will be replaced or masked")
    public = not a.private_only
    if public:
        gm, im = public_maps(files)
        public_maps_cache["ids"], public_maps_cache["gsts"] = list(im), list(gm)
    build_mirror(files, emails, phones, public)
    verify(emails, phones, secrets, public)
    syntax_check()
    run_tests()
    verify(emails, phones, secrets, public)
    publish(a.repo, a.message, a.dry_run)


if __name__ == "__main__":
    main()
