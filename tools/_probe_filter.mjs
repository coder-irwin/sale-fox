import { pathToFileURL } from "node:url";
const root = process.argv[2];
const { createServer } = await import(pathToFileURL(`${root}/node_modules/vite/dist/node/index.js`).href);
const server = await createServer({ root, logLevel: "silent", server: { middlewareMode: true }, appType: "custom" });
const svc = await server.ssrLoadModule("/src/services/searchService.js");
const cfg = await server.ssrLoadModule("/src/services/scrapersConfig.js");
const Q = "Acer Nitro ED340CUR J0 34-inch UWQHD Curved Gaming Monitor | 3440x1440 | 120Hz | 1ms VRB | 1500R | USB-C 90W PD | AMD FreeSync Premium | HDR10 | 99% sRGB | 2X HDMI 2.1 | DP 1.4 | 2Wx2 Speakers";
const nlp = svc.parseSmartQuery(Q);
console.log("parsed:", JSON.stringify({ keyword: nlp.keyword, brand: nlp.detectedBrand, min: nlp.minPrice, max: nlp.maxPrice, rating: nlp.minRating }));
for (const id of ["amazon", "jiomart"]) {
  const scraper = cfg.SCRAPERS_CONFIG.find(s => s.id === id);
  const raw = (await (await fetch(`http://127.0.0.1:5077/api/brands/${id}/products`)).json()).products;
  const items = raw.map((it, i) => svc.transformUniversalScrapedItem(it, scraper, i));
  const kept = svc.filterProducts(items, Q, {});
  console.log(`${id}: ${items.length} scraped -> ${kept.length} kept`);
  const top = items[0];
  const words = (nlp.keyword || "").toLowerCase().split(" ").filter(Boolean);
  const target = `${top.name} ${top.brand} ${top.seller}`.toLowerCase();
  console.log("   first title:", top.name.slice(0, 100));
  console.log("   query words missing from it:", words.filter(w => { try { return !new RegExp(`\\b${w}\\b`, "i").test(target); } catch { return !target.includes(w); } }));
}
await server.close();
