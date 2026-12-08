"""List (and optionally empty) the test phones left in the bot profiles' store carts.

Usage:  .venv/bin/python ../../tools/empty_test_carts.py            # inventory only, nothing removed
        .venv/bin/python ../../tools/empty_test_carts.py --remove   # remove ONLY items matching TEST_ITEMS
Run from ecommerce-gateway/sale-fox-backend-main. Uses each profile's background Chrome (price_breakdown.profile_tab).
Anything that is not a known test item is listed and left in the cart. Flipkart account 1 is never touched (the
owner's own items; its 'Saved for later' list is theirs). Never clicks anything on payment pages: carts only.
"""
import re
import sys
import time

sys.path.insert(0, ".")
sys.path.insert(0, "automation")
import price_breakdown as pb  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402

# phones used by today's rehearsals / pause runs (8 Dec 2026)
TEST_ITEMS = re.compile(r"galaxy\s*s25|iphone\s*17|galaxy\s*f07|ai\+?\s*pulse\s*2|vivo\s*t4\s*lite", re.I)

TARGETS = [  # (store dir, engine key, account, cart url)
    ("jiomart", "jiomart", 1, "https://www.jiomart.com/cart/bag"),
    ("jiomart", "jiomart", 2, "https://www.jiomart.com/cart/bag"),
    ("croma", "croma", 1, "https://www.croma.com/cart"),
    ("croma", "croma", 2, "https://www.croma.com/cart"),
    ("reliance-digital", "reliance", 1, "https://www.reliancedigital.in/cart"),
    ("amazon", "amazon", 1, "https://www.amazon.in/gp/cart/view.html"),
    ("amazon", "amazon", 2, "https://www.amazon.in/gp/cart/view.html"),
    ("flipkart", "flipkart", 2, "https://www.flipkart.com/viewcart"),
    ("flipkart", "flipkart", 3, "https://www.flipkart.com/viewcart"),
    ("flipkart", "flipkart", 4, "https://www.flipkart.com/viewcart"),
    ("flipkart", "flipkart", 5, "https://www.flipkart.com/viewcart"),
]

# Each store: JS returning [[title, removeElement], ...] for ACTIVE cart rows only.
ROWS_JS = {
    "jiomart": """return [...document.querySelectorAll('div.cart-item__productCard')].filter(c => c.offsetParent).map(c =>
        [(c.innerText || '').split('\\n').find(l => l.trim().length > 8) || '', c.querySelector('button.cart-item__quantityBtnMinus')]);""",
    "croma": """return [...document.querySelectorAll('button.cart-del')].filter(b => b.offsetParent).map(b => {
        let n = b; while (n && (n.innerText || '').trim().length < 40) n = n.parentElement;
        return [((n && n.innerText) || '').split('\\n').find(l => /\\w{4}/.test(l)) || '', b]; });""",
    "reliance": """return [...document.querySelectorAll("div.delete-btn, [aria-label='Remove from Cart']")].filter(b => b.offsetParent).map(b => {
        let n = b; while (n && (n.innerText || '').trim().length < 40) n = n.parentElement;
        return [((n && n.innerText) || '').split('\\n').find(l => /\\w{4}/.test(l)) || '', b]; });""",
    "amazon": """const root = document.querySelector('#sc-active-cart') || document.querySelector('#activeCartViewForm');
        if (!root) return []; const seen = new Set(), out = [];
        for (const e of root.querySelectorAll('[data-asin]')) {
          const a = e.getAttribute('data-asin'); if (!a || seen.has(a) || e.closest('#sc-saved-cart')) continue;
          const del = e.querySelector("input[name^='submit.delete'], [data-feature-id='item-delete-button'] input, [data-feature-id='item-delete-button'] a");
          if (!del) continue; seen.add(a);
          const t = e.querySelector('.sc-product-title, .a-truncate-full, h4, a.sc-product-link');
          out.push([((t && t.innerText) || e.innerText || '').trim().split('\\n')[0], del]); }
        return out;""",
    "flipkart": """const saved = [...document.querySelectorAll('*')].find(e => e.childElementCount === 0 && /^saved for later\\s*\\(/i.test((e.innerText || '').trim()));
        return [...document.querySelectorAll('div, span, button')].filter(b => b.childElementCount === 0 && b.offsetParent &&
            /^remove$/i.test((b.innerText || '').trim()) && !(saved && (saved.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)))
          .map(b => { let n = b; while (n && !/Qty:\\s*\\d+/.test(n.innerText || '')) n = n.parentElement;
            const lines = ((n && n.innerText) || '').split('\\n').map(x => x.trim()).filter(Boolean);
            const i = lines.findIndex(l => /^Qty:\\s*\\d+/.test(l)); return [i >= 0 ? (lines[i + 1] || '') : '', b]; });""",
}
# The confirm button INSIDE the "Are you sure…?" pop-up only (never another row's own "Remove" link).
CONFIRM_JS = """const clicked = arguments[0];
return [...document.querySelectorAll('button, div, span, a')].find(c => c !== clicked && c.offsetParent &&
  /^(remove|yes|confirm)$/i.test((c.innerText || '').trim()) && (c.childElementCount === 0 || /yes-btn/.test(c.className)) &&
  (() => { let n = c; for (let i = 0; i < 6 && n; i++) { const t = n.innerText || '';
    if (/are you sure/i.test(t) && t.length < 400) return true; n = n.parentElement; } return false; })()) || null;"""


def rows(d, key):
    return [(str(t or "").strip(), el) for t, el in (d.execute_script(ROWS_JS[key]) or [])]


def remove_one(d, key, el):
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
    try:
        el.click()
    except Exception:
        d.execute_script("arguments[0].click();", el)
    time.sleep(2)
    if key != "jiomart":  # JioMart's '−' at quantity 1 removes without a pop-up; Amazon's Delete has none either
        confirm = d.execute_script(CONFIRM_JS, el)
        if confirm is not None:
            confirm.click()
            time.sleep(2.5)


def main(remove: bool):
    for sdir, key, acct, url in TARGETS:
        try:
            with pb._store_lock(sdir):
                d = pb.profile_tab(sdir, key, acct)
                try:
                    d.get(url)
                    time.sleep(9)
                    items = rows(d, key)
                    print(f"{key} account {acct}: {len(items)} item(s) {[t[:60] for t, _ in items]}")
                    if not remove:
                        continue
                    for _ in range(12):
                        test = [(t, el) for t, el in rows(d, key) if TEST_ITEMS.search(t)]
                        if not test:
                            break
                        print(f"   removing: {test[0][0][:70]}")
                        remove_one(d, key, test[0][1])
                        if key != "jiomart":
                            d.get(url)
                            time.sleep(6)
                    d.get(url)
                    time.sleep(7)
                    left = [t[:60] for t, _ in rows(d, key)]
                    print(f"   now: {len(left)} item(s) {left}")
                finally:
                    pb.close_profile_tab(d)
        except Exception as exc:  # report and go on with the next cart
            print(f"{key} account {acct}: could not read the cart ({str(exc).splitlines()[0][:120]})")


if __name__ == "__main__":
    main("--remove" in sys.argv)
