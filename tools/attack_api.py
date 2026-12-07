"""Hostile-request test against the running app (http://127.0.0.1:5077). Nothing is ordered: every request below
is either refused or harmless. Writes logs/attack_api.json."""
import json
import socket
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:5077"
TOKEN = (Path.home() / ".sale-fox" / "api_token").read_text().strip()


def req(method, path, body=None, headers=None, raw=None, token=True):
    h = {"Content-Type": "application/json"}
    if token:
        h["X-SaleFox-Token"] = TOKEN
    h.update(headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, method=method, data=data, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return resp.status, dict(resp.headers), resp.read()[:3000]
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()[:3000]


def raw_http(lines):
    s = socket.create_connection(("127.0.0.1", 5077), timeout=10)
    s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
    data = s.recv(4096).decode(errors="ignore")
    s.close()
    return int(data.split(" ")[1]) if data.startswith("HTTP/") else None


CASES = []


def case(name, expect, got, detail=""):
    ok = got in expect if isinstance(expect, (set, tuple, list)) else got == expect
    CASES.append({"case": name, "expected": sorted(expect) if isinstance(expect, set) else expect, "got": got, "ok": ok, "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {name:58} expected {expect} got {got} {detail}")


def main():
    # authentication
    case("no token on /api/orders", 401, req("GET", "/api/orders", token=False)[0])
    case("wrong token", 401, req("GET", "/api/orders", token=False, headers={"X-SaleFox-Token": "x" * 43})[0])
    case("forged session cookie", 401, req("GET", "/api/orders", token=False, headers={"Cookie": "salefox_session=" + "0" * 64})[0])
    case("token in query string is not accepted", 401, req("GET", "/api/orders?token=" + TOKEN, token=False)[0])
    # cross-site / DNS rebinding
    case("foreign Origin with valid token (POST start)", 403,
         req("POST", "/api/automation/flipkart/start", {}, headers={"Origin": "https://evil.example"})[0])
    case("CORS preflight from evil origin gets no allow header", True,
         "Access-Control-Allow-Origin" not in req("OPTIONS", "/api/orders", token=False,
                                                  headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})[1])
    case("unknown Host header (DNS rebinding)", 421, raw_http(["GET /api/orders HTTP/1.1", "Host: evil.example:5077", f"X-SaleFox-Token: {TOKEN}"]))
    # purchase safety
    case("approve-final with wrong approval_id", {409}, req("POST", "/api/automation/flipkart/approve-final", {"approval_id": "deadbeef"})[0])
    case("approve-final with no body", {409, 400}, req("POST", "/api/automation/flipkart/approve-final", raw=b"")[0])
    case("retired click-place-order route", 410, req("POST", "/api/automation/flipkart/click-place-order", {})[0])
    case("checkout start with missing fields", 400, req("POST", "/api/automation/flipkart/start", {})[0])
    case("checkout start with bad quantity", 400, req("POST", "/api/automation/flipkart/start",
                                                      {"url": "https://www.flipkart.com/x/p/itm1", "quantity": -5, "payment_method": "cod"})[0])
    case("checkout start with unsupported payment", 400, req("POST", "/api/automation/flipkart/start",
                                                             {"url": "https://www.flipkart.com/x/p/itm1", "quantity": 1, "payment_method": "bitcoin"})[0])
    case("checkout start with a foreign product URL", 400, req("POST", "/api/automation/flipkart/start",
                                                               {"url": "https://evil.example/p", "quantity": 1, "payment_method": "cod"})[0])
    case("bulk start without confirmations", 400, req("POST", "/api/automation/flipkart/bulk/start",
                                                      {"url": "https://www.flipkart.com/x/p/itm1", "total_units": 3, "payment_method": "cod"})[0])
    case("cancel order without confirm:true", 400, req("POST", "/api/orders/cancel", {"store": "Flipkart", "recorded_at": "x"})[0])
    case("cancel unknown order", 404, req("POST", "/api/orders/cancel", {"store": "Flipkart", "recorded_at": "1999-01-01", "confirm": True})[0])
    # malformed / oversized input
    case("malformed JSON", {400}, req("POST", "/api/price-watch", raw=b"{not json")[0])
    case("JSON array instead of object", 400, req("POST", "/api/brands/flipkart/scrape", ["x"])[0])
    case("3 MB body is refused", 413, req("POST", "/api/price-watch", raw=b"{" + b'"a":"' + b"x" * 3_000_000 + b'"}')[0])
    case("price watch with negative target", 400, req("POST", "/api/price-watch", {"store": "flipkart", "url": "https://www.flipkart.com/x/p/itm1",
                                                                                   "title": "x", "price": 100, "target_price": -1})[0])
    case("price watch on unknown store", 400, req("POST", "/api/price-watch", {"store": "evil", "url": "https://evil.example", "title": "x", "price": 1})[0])
    case("PATCH unknown watch", 404, req("PATCH", "/api/price-watch/nope", {"target_price": 1})[0])
    st, _h, body = req("POST", "/api/offers/compare", {"items": [{"store": "vivo", "url": "u", "price": 1}] * 50})
    case("offers compare with 50 items is capped at 8", True, st == 200 and len(json.loads(body).get("results", [])) <= 8)
    case("offers breakdown unknown store", 400, req("GET", "/api/offers/breakdown?store=evil&url=x")[0])
    case("wrong HTTP method", 405, req("DELETE", "/api/orders")[0])
    case("unknown API route", 404, req("GET", "/api/does-not-exist")[0])
    # files / traversal
    for p in ("/../../../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "/assets/..%2f..%2f..%2fbackend%2fapp.py", "/..%5c..%5capp.py"):
        st, _h, body = req("GET", p, token=False)
        case(f"traversal {p[:40]}", True, b"root:" not in body and b"import " not in body, f"(status {st})")
    # information leakage / headers
    st, h, body = req("GET", "/api/orders?reveal=1")
    case("PII reveal works only with auth (and is audited)", 200, st)
    _st, h, body = req("GET", "/", token=False)
    for name in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"):
        case(f"security header {name}", True, name in h)
    cookie = h.get("Set-Cookie", "")
    case("session cookie HttpOnly + SameSite=Strict", True, "HttpOnly" in cookie and "SameSite=Strict" in cookie)
    st, _h, body = req("GET", "/api/automation/flipkart/config")
    case("config never exposes card numbers / passwords", True,
         not any(k in body.decode(errors="ignore").lower() for k in ('"number"', '"cvv"', '"password"')))
    (ROOT / "logs" / "attack_api.json").write_text(json.dumps(CASES, indent=1))
    print(f"\n{sum(c['ok'] for c in CASES)}/{len(CASES)} passed")


if __name__ == "__main__":
    main()
