import re
page.goto("file://" + __import__("os").path.abspath("proof/PRD.html"))
# Highlight: yellow = generic "product(s)" wording; orange = phone mentions. Count both.
counts = page.evaluate(r"""() => {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
  let product = 0, phone = 0;
  for (const n of nodes) {
    const html = n.nodeValue
      .replace(/&/g,'&amp;').replace(/</g,'&lt;')
      .replace(/\b(products?)\b/gi, m => (product++, `<mark style="background:#fde047">${m}</mark>`))
      .replace(/\b(phones?|mobiles?|smartphones?)\b/gi, m => (phone++, `<mark style="background:#fb923c">${m}</mark>`));
    if (html !== n.nodeValue) { const s = document.createElement('span'); s.innerHTML = html; n.replaceWith(s); }
  }
  return {product, phone};
}""")
print("highlighted -> 'product(s)':", counts["product"], "| 'phone/mobile/smartphone':", counts["phone"])
page.set_viewport_size({"width": 1100, "height": 900})
page.screenshot(path="proof/PRD_highlighted_full.png", full_page=True)
