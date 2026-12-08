// How close a product is to what was typed (8 Dec 2026: for "iPhone 15", Redmi 15 / OPPO Reno 15 were listed above
// iPhone 16 / 17 because related products were sorted by price). Higher = more relevant.
const WORD = /[a-z]+\+?|\d+/g;
export function relevance(name, query) {
  const n = (name || "").toLowerCase();
  const q = (query || "").toLowerCase();
  if (!q) return 0;
  const qWords = q.match(WORD) || [];
  const nWords = new Set(n.match(WORD) || []);
  const qText = qWords.filter((w) => !/^\d+$/.test(w));
  const qNums = qWords.filter((w) => /^\d+$/.test(w)).map(Number);
  const nNums = [...nWords].filter((w) => /^\d+$/.test(w)).map(Number);
  let score = 0;
  const textHits = qText.filter((w) => nWords.has(w) || n.includes(w)).length;
  if (qText.length) score += 60 * (textHits / qText.length); // same series / brand words ("iphone", "galaxy s")
  if (qNums.length && nNums.length) {
    const gap = Math.min(...qNums.map((a) => Math.min(...nNums.map((b) => Math.abs(a - b)))));
    score += Math.max(0, 20 - 5 * gap); // 15 -> 15 best, 16 next, 18 less
  }
  // extra words the user did not type ("pro", "note", "e") cost a little, so the plain model comes first
  const extra = [...nWords].filter((w) => !/^\d+$/.test(w) && !qWords.includes(w) && w.length > 0).length;
  return score - 2 * extra;
}
