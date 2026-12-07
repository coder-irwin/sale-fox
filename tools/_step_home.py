shot("01_home")
items = page.evaluate("""() => [...document.querySelectorAll('button, input, select, a.sidebar-item, [role=button]')]
  .filter(e => e.offsetParent !== null)
  .map(e => `${e.tagName.toLowerCase()} | ${(e.innerText || e.value || e.placeholder || e.getAttribute('aria-label') || '').trim().slice(0,60)} | ${e.className}`.slice(0,140))""")
print("\n".join(items[:80]))
