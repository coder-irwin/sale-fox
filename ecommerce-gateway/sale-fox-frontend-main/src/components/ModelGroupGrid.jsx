import { useMemo } from "react";
import { relevance } from "../services/relevance";

// One card per product model (all stores, colours and storages of that model together). The backend tags every
// listing with _model_key / _model_name (product_identity.py), so grouping here is exact, not a title guess.
const inr = (n) => `₹${Math.round(n).toLocaleString("en-IN")}`;
const gb = (g) => (g >= 1024 ? `${g / 1024} TB` : `${g} GB`);

export default function ModelGroupGrid({ products, onCompare, onShowListings, query = "" }) {
  const groups = useMemo(() => {
    const map = new Map();
    for (const p of products) {
      const key = p.modelKey || `title:${(p.name || "").toLowerCase()}`;
      if (!map.has(key)) map.set(key, { key, name: p.modelName || p.name, items: [] });
      map.get(key).items.push(p);
    }
    return [...map.values()]
      .map((g) => {
        const priced = g.items.filter((p) => p.priceNum > 0).sort((a, b) => a.priceNum - b.priceNum);
        return {
          ...g,
          cheapest: priced[0] || g.items[0],
          stores: [...new Set(g.items.map((p) => p.sourceName || p.channel))],
          colours: new Set(g.items.map((p) => p.colour).filter(Boolean)).size,
          sizes: [...new Set(g.items.map((p) => p.storageGB).filter(Boolean))].sort((a, b) => a - b),
          related: g.items.every((p) => p.matchType === "related"),
          score: relevance(g.name, query),
        };
      })
      .sort((a, b) => a.related - b.related || b.score - a.score || b.stores.length - a.stores.length
        || (a.cheapest.priceNum || 0) - (b.cheapest.priceNum || 0));
  }, [products, query]);

  return (
    <div className="product-grid">
      {groups.map((g) => (
        <div key={g.key} className="mg-card" data-model-key={g.key}>
          {g.cheapest.image && <img src={g.cheapest.image} alt="" loading="lazy" />}
          <div className="mg-name">{g.name}</div>
          {g.cheapest.priceNum > 0 && (
            <div className="mg-price">
              from {inr(g.cheapest.priceNum)} <span className="mg-meta">on {g.cheapest.sourceName}</span>
            </div>
          )}
          <div className="mg-meta">
            {g.items.length} listing{g.items.length > 1 ? "s" : ""} · {g.stores.length} store{g.stores.length > 1 ? "s" : ""}
            {g.colours ? ` · ${g.colours} colour${g.colours > 1 ? "s" : ""}` : ""}
            {g.sizes.length ? ` · ${g.sizes.map(gb).join(" / ")}` : ""}
            {g.related ? " · related (not the searched product)" : ""}
          </div>
          <div className="mg-stores">{g.stores.map((s) => <span key={s}>{s}</span>)}</div>
          <button type="button" className="mg-compare" onClick={() => onCompare(g.cheapest)}>
            Compare on all stores
          </button>
          <button type="button" className="ce-linkbtn" onClick={() => onShowListings(g)}>
            See the {g.items.length} listing{g.items.length > 1 ? "s" : ""}
          </button>
        </div>
      ))}
    </div>
  );
}
