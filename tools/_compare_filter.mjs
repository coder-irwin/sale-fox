import { pathToFileURL } from "node:url";
const root = process.argv[2];
const { createServer } = await import(pathToFileURL(`${root}/node_modules/vite/dist/node/index.js`).href);
const server = await createServer({ root, logLevel: "silent", server: { middlewareMode: true }, appType: "custom" });
const NEW = await server.ssrLoadModule("/src/services/searchService.js");
const OLD = await server.ssrLoadModule("/src/services/__old_search.js");
const cfg = await server.ssrLoadModule("/src/services/scrapersConfig.js");
let fail = 0;
// 1) the user's monitor search on the real scraped data
const Q = "Acer Nitro ED340CUR J0 34-inch UWQHD Curved Gaming Monitor | 3440x1440 | 120Hz | 1ms VRB | 1500R | USB-C 90W PD | AMD FreeSync Premium | HDR10 | 99% sRGB | 2X HDMI 2.1 | DP 1.4 | 2Wx2 Speakers";
for (const id of ["amazon", "jiomart"]) {
  const s = cfg.SCRAPERS_CONFIG.find(x => x.id === id);
  const items = (await (await fetch(`http://127.0.0.1:5077/api/brands/${id}/products`)).json()).products.map((it, i) => NEW.transformUniversalScrapedItem(it, s, i));
  const kept = NEW.filterProducts(items, Q, {});
  console.log(`monitor | ${id}: ${items.length} scraped -> old kept ${OLD.filterProducts(items, Q, {}).length}, new kept ${kept.length}`);
  kept.forEach(p => console.log("      kept:", p.price, "|", p.name.slice(0, 70)));
}
// 2) phone queries: old vs new must agree on a mixed product set
const names = [
  "vivo T4 Lite 5G (4GB RAM, 64GB, Titanium Gold)", "Vivo T4 5G (Emerald Blaze, 128 GB)", "Vivo T4 Lite 5G (Prism Blue 2026) (4GB 64GB)",
  "Apple iPhone 15 (Blue, 128 GB)", "Apple iPhone 15 Pro (128 GB)", "Apple iPhone 16 (Black, 128 GB)",
  "Samsung Galaxy S24 5G (Onyx Black, 128 GB)", "Samsung S24 5G AI Smartphone (Marble Gray, 8GB RAM, 256GB Storage)", "Samsung Galaxy S24 Ultra 5G",
  "Samsung Galaxy M17e 5G", "Redmi Note 13 Pro 5G (Coral Purple, 8GB, 256GB)", "OnePlus Nord CE4 Lite 5G", "Samsung Galaxy A07 4G 64 GB",
];
const items = names.map((n, i) => ({ id: "p" + i, name: n, brand: n.split(" ")[0], seller: "Store", price: "₹10,000", rating: "", inStock: true }));
for (const q of ["vivo t4 lite", "vivo t4", "iphone 15", "iphone 15 pro", "samsung galaxy s24", "galaxy s24 ultra", "m17e", "m 17 e",
                 "redmi note 13 pro", "nord ce4 lite", "samsung", "phones under 20000", "5g phone", "galaxy a07"]) {
  const o = OLD.filterProducts(items, q, {}).map(p => p.name), n = NEW.filterProducts(items, q, {}).map(p => p.name);
  const same = JSON.stringify(o) === JSON.stringify(n);
  if (!same) fail++;
  console.log(`${same ? "SAME" : "DIFF"} | ${q.padEnd(20)} -> ${n.length} kept${same ? "" : `  (old: ${JSON.stringify(o)} new: ${JSON.stringify(n)})`}`);
}
await server.close();
console.log(fail ? `\n${fail} phone queries CHANGED` : "\nphone queries: identical to before");
