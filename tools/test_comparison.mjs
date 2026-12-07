// Unit test for getCrossPlatformComparison: loads the real module through Vite (handles import.meta.env).
import { pathToFileURL } from "node:url";
const root = process.argv[2];
const { createServer } = await import(pathToFileURL(`${root}/node_modules/vite/dist/node/index.js`).href);
const server = await createServer({ root, logLevel: "silent", server: { middlewareMode: true }, appType: "custom" });
const { getCrossPlatformComparison, isSameModel, extractCanonicalPhoneModel: canon, extractStorageGB } = await server.ssrLoadModule("/src/services/offersService.js");
let fail = 0;
const ok = (cond, msg) => { console.log(`${cond ? "PASS" : "FAIL"}  ${msg}`); if (!cond) fail++; };

const viewing = { name: "vivo T4 Lite 5G (4GB RAM, 64GB, Prism Blue)", price: "₹10,999", priceNum: 10999, channel: "croma", url: "https://www.croma.com/x" };
const pool = [
  viewing,
  { name: "Vivo T4 Lite 5G (Prism Blue 2026) (4GB 64GB)", price: "₹16,999", priceNum: 16999, channel: "flipkart", url: "https://www.flipkart.com/a", inStock: true },
  { name: "Vivo T4 Lite 5G (Titanium Gold 2026) (4GB 128GB)", price: "₹18,999", priceNum: 18999, channel: "flipkart", url: "https://www.flipkart.com/b", inStock: true },
  { name: "vivo T4 Lite 5G 4GB RAM, 64 GB Storage", price: "₹16,849", priceNum: 16849, channel: "amazon", url: "https://www.amazon.in/c", inStock: false },
];
const rows = getCrossPlatformComparison(viewing, pool);
const by = Object.fromEntries(rows.map(r => [r.storeId, r]));

ok(by.croma.available && by.croma.listedPriceNum === 10999, "current store uses its real price");
ok(by.flipkart.available && by.flipkart.listedPriceNum === 16999, "flipkart picks cheapest real match (16,999 not 18,999)");
ok(by.amazon.available && by.amazon.inStock === false, "amazon match keeps its real out-of-stock flag");
for (const id of ["jiomart", "reliance", "samsung", "xiaomi"]) {
  ok(!by[id].available && by[id].listedPrice === "Not found" && by[id].effectivePrice === null, `${id}: no listing -> "Not found", no invented price`);
}
ok(!("apple" in by) && !("vivo" in by) && !("oppo" in by), "hidden stores (Apple/Vivo/Oppo) are not in the comparison");
const lowest = rows.filter(r => r.isLowest);
ok(lowest.length === 1 && lowest[0].storeId === "croma", "lowest is chosen only among real listings");
ok(rows.every(r => r.available || !r.isLowest), "a 'Not found' row is never marked lowest");
ok(rows.every(r => "listedPriceFormatted" in r && "productUrl" in r && "storeIcon" in r && "bankDiscountFormatted" in r), "fields used by the product page are present");
ok(rows.every(r => r.bestBankSavings >= 0 && (!r.available || r.effectivePrice <= r.listedPriceNum)), "effective price never above listed price");

const alone = getCrossPlatformComparison(viewing, [viewing]);
ok(alone.filter(r => r.available).length === 1, "with no other data, only the current store is shown with a price");

// Variant safety
const same = (x, y) => isSameModel(canon(x), canon(y));
ok(same("Vivo T4 Lite 5G (Blue, 128GB)", "vivo T4 Lite 5G 4GB RAM, 64 GB Storage, Titanium Gold"), "same model across stores (case/colour/storage differ)");
ok(!same("Vivo T4 5G (Blue)", "Vivo T4 Lite 5G (Blue)"), "T4 != T4 Lite");
ok(!same("Apple iPhone 15 (Blue, 128 GB)", "Apple iPhone 15 Pro (Black, 128 GB)"), "iPhone 15 != iPhone 15 Pro");
ok(!same("Samsung Galaxy S24 5G", "Samsung Galaxy S24 Ultra 5G"), "S24 != S24 Ultra");
ok(same("iPhone 15 (Blue, 128 GB)", "Apple iPhone 15 (Blue, 128 GB)"), "brand prefix difference still matches");

// Storage: like-for-like only (titles from the real screenshot)
ok(extractStorageGB("vivo T4 Lite 5G (4GB RAM, 64GB, Titanium Gold)") === 64, "storage 64 from Croma title");
ok(extractStorageGB("vivo T4 Lite 5G Charger in the Box (Titanium Gold, 128 GB)") === 128, "storage 128 from Flipkart title");
ok(extractStorageGB("Vivo T4 Lite 5G, 4GB Ram, 128GB Storage, Prism Blue") === 128, "storage 128 from JioMart title");
ok(extractStorageGB("Apple iPhone 16 Pro 1TB") === 1024, "1TB -> 1024");
ok(extractStorageGB("Vivo T4 Lite 5G (Blue)") === null && extractStorageGB("8GB RAM") === null, "unknown storage -> null");
{
  const view = { name: "vivo T4 Lite 5G (4GB RAM, 64GB, Titanium Gold)", priceNum: 16999, channel: "croma", url: "https://www.croma.com/a" };
  const rows = getCrossPlatformComparison(view, [view,
    { name: "vivo T4 Lite 5G Charger in the Box (Titanium Gold, 128 GB)", priceNum: 14999, channel: "flipkart", url: "https://www.flipkart.com/x" },
    { name: "Vivo T4 Lite 5G, 4GB Ram, 128GB Storage, Prism Blue", priceNum: 19499, channel: "jiomart", url: "https://www.jiomart.com/product/x" },
    { name: "vivo T4 Lite 5G 4GB RAM, 64 GB Storage, Titanium Gold", priceNum: 16849, channel: "amazon", url: "https://www.amazon.in/dp/B0GDVBNSW9" },
  ]);
  const by = Object.fromEntries(rows.map(r => [r.storeId, r]));
  ok(!by.flipkart.available && !by.jiomart.available, "128 GB listings are NOT compared with the 64 GB phone");
  ok(by.amazon.available && by.amazon.listedPriceNum === 16849, "64 GB Amazon listing IS compared");
}

// Real data from the running backend (whatever is currently scraped on disk)
try {
  const res = await fetch("http://127.0.0.1:5077/api/products");
  const { products } = await res.json();
  const pool = products.map(p => ({ ...p, name: p.title || p.name, channel: p._source_brand, priceNum: p.price_num || p.priceNum }));
  const sample = pool.find(p => /t4 lite/i.test(p.name) && p.channel === "flipkart") || pool[0];
  const rows = getCrossPlatformComparison(sample, pool);
  console.log(`\nReal-data comparison for: ${sample.name} [${sample.channel}]`);
  for (const r of rows) console.log(`   ${r.storeId.padEnd(9)} ${String(r.listedPrice).padEnd(10)} eff ${String(r.effectivePriceFormatted).padEnd(9)} ${r.isLowest ? "LOWEST " : "       "}${r.matchedTitle ? "<- " + r.matchedTitle.slice(0, 55) : ""}`);
  ok(rows.every(r => r.available ? r.listedPriceNum > 0 : r.listedPrice === "Not found"), "real data: every price shown comes from a scraped listing");
} catch (e) { console.log("SKIP real-data check:", e.message); }

await server.close();
console.log(fail ? `\n${fail} FAILED` : "\nALL PASS");
process.exit(fail ? 1 : 0);
