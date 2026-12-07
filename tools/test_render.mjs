// Server-side render of key UI components with sample data; checks visible text. No browser needed.
import { pathToFileURL } from "node:url";
const root = process.argv[2];
const { createServer } = await import(pathToFileURL(`${root}/node_modules/vite/dist/node/index.js`).href);
const server = await createServer({ root, logLevel: "silent", server: { middlewareMode: true }, appType: "custom" });
const { createRequire } = await import("node:module");
const req = createRequire(`${root}/package.json`);
const React = req("react");
const { renderToStaticMarkup } = req("react-dom/server");
const Modal = (await server.ssrLoadModule("/src/components/BankOffersAndComparisonModal.jsx")).default;
const Card = (await server.ssrLoadModule("/src/components/ProductCard.jsx")).default;
const Info = (await server.ssrLoadModule("/src/components/ProductInfo.jsx")).default;
let fail = 0;
const ok = (c, m) => { console.log(`${c ? "PASS" : "FAIL"}  ${m}`); if (!c) fail++; };
const text = (el) => renderToStaticMarkup(el).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

const product = { name: "vivo T4 Lite 5G (4GB RAM, 64GB, Prism Blue)", price: "₹10,999", priceNum: 10999, channel: "croma",
                  url: "https://www.croma.com/x/p/1", sourceName: "Croma" };
const pool = [product, { name: "Vivo T4 Lite 5G (Prism Blue 2026) (4GB 64GB)", price: "₹16,999", priceNum: 16999, channel: "flipkart", url: "https://www.flipkart.com/a/p/i", inStock: true }];

ok(renderToStaticMarkup(React.createElement(Modal, { product: null })) === "", "modal renders nothing without a product");
const m = text(React.createElement(Modal, { product, allProducts: pool, onClose() {} }));
ok(m.includes("Live Offers") && m.includes("read live"), "modal offers come from the live product page");
ok(m.includes("Live details from Croma"), "modal shows the live details panel");
ok(!/Authentic scraped|Big Savings|Lowest EMI|Fast Delivery Available/.test(m), "modal has no old unverified claims");
ok(m.includes("Vivo") || m.includes("vivo"), "modal shows the product");

const card = (extra) => text(React.createElement(Card, { name: product.name, price: "₹10,999", url: product.url, channel: "croma", ...extra }));
ok(card({ rating: "" }).includes("No rating"), "card: no rating -> 'No rating'");
ok(card({ rating: "4.4/5" }).includes("4.4/5"), "card: real rating shown");
ok(!card({ rating: "" }).includes("4.3"), "card: no invented 4.3");

const info = text(React.createElement(Info, { product: { ...product, rating: "" }, allProducts: pool }));
ok(info.includes("No rating") && !info.includes("4.4/5"), "product page: no invented 4.4/5");
ok(info.includes("Not found") && info.includes("₹16,999"), "product page comparison: real Flipkart price + 'Not found' rows");
ok(!/1-2 days|by tomorrow \(Free\)/.test(info), "product page: no invented delivery promise");
ok(!/Snapdragon 6 Gen 1|6000 mAh Massive/.test(info), "product page: no invented default specs");
ok(info.includes("Live details from Croma"), "product page shows the live details panel");
const cardHtml = card({ rating: "" });
ok(!/BEST OFFER|Bank Offers Available|Eff\*/.test(cardHtml), "card: no saved-list offer claims");

await server.close();
console.log(fail ? `\n${fail} FAILED` : "\nALL PASS");
process.exit(fail ? 1 : 0);
