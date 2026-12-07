import React, { useState, useMemo } from "react";
import "./BankOffersAndComparisonModal.css";
import { getCrossPlatformComparison, formatINR } from "../services/offersService";
import { parsePriceNumber } from "../services/searchService";
import LiveProductDetails from "./LiveProductDetails";
import LivePriceComparison from "./LivePriceComparison";

// Wrapper: the "no product" check happens here, so the modal body below always calls its hooks in
// the same order (React rules-of-hooks). Each product also gets fresh modal state.
// The 5 ordering stores + Samsung's own store (its scraper uses real catalogue prices only since 6 Dec).
const ORDERING_STORES = new Set(["amazon", "flipkart", "jiomart", "reliance", "croma", "samsung"]);

export default function BankOffersAndComparisonModal(props) {
  if (!props.product) return null;
  return <BankOffersAndComparisonModalBody {...props} />;
}

function BankOffersAndComparisonModalBody({
  product,
  allProducts = [],
  onClose,
  onOrder,
}) {
  const [activeTab, setActiveTab] = useState("offers"); // "offers" | "comparison"

  // Offers now come only from the live product page (LiveProductDetails); the comparison uses
  // scraped listed prices.
  // Only the 5 ordering stores: their prices and offers are read from the store's own page. Brand-store
  // scrapers (e.g. Samsung: "S25 FE" at ₹12,999 on 6 Dec) can carry EMI/exchange prices, so they are left out.
  const comparisons = useMemo(
    () => getCrossPlatformComparison(product, allProducts).filter((c) => ORDERING_STORES.has(c.storeId)),
    [product, allProducts]
  );

  const basePriceNum =
    typeof product.priceNum === "number" && product.priceNum > 0
      ? product.priceNum
      : parsePriceNumber(product.price) || 0;

  const lowestAcrossAll = comparisons
    .filter((c) => c.available && c.listedPriceNum > 0)
    .reduce((best, c) => (!best || c.listedPriceNum < best.listedPriceNum ? c : best), null);
  const foundCount = comparisons.filter((c) => c.available).length;

  return (
    <div className="offers-modal-overlay" onClick={onClose}>
      <div className="offers-modal-container" onClick={(e) => e.stopPropagation()}>
        {/* Modal Header */}
        <div className="offers-modal-header">
          <div className="offers-header-left">
            <span className="offers-tag-icon">🏷️</span>
            <div>
              <h2 className="offers-modal-title">Live Offers & Price Comparison</h2>
              <p className="offers-modal-subtitle">
                Prices scraped from the stores • offers, delivery and stock read live from the product page
              </p>
            </div>
          </div>
          <button
            type="button"
            className="offers-modal-close-btn"
            onClick={onClose}
            aria-label="Close modal"
          >
            ✕
          </button>
        </div>

        {/* Product Summary Hero Card */}
        <div className="offers-product-hero">
          <div className="hero-img-wrap">
            <img
              src={product.image || "https://placehold.co/120x120?text=Phone"}
              alt={product.name}
              className="hero-product-img"
              onError={(e) => {
                e.target.src = "https://fdn2.gsmarena.com/vv/bigpic/vivo-x-fold3-pro.jpg";
              }}
            />
          </div>

          <div className="hero-details">
            <div className="hero-badges-row">
              <span
                className="hero-platform-badge"
                style={{ backgroundColor: product.badgeColor || "#0078ad" }}
              >
                {product.sourceName || product.channel || "Platform Verified"}
              </span>
              {product.brand && <span className="hero-brand-pill">{product.brand}</span>}
            </div>

            <h3 className="hero-product-title">{product.name}</h3>

            <div className="hero-price-breakdown">
              <div className="price-item final-item">
                <span className="price-label">Listed Price (scraped):</span>
                <span className="price-val bold-large">{product.price || formatINR(basePriceNum)}</span>
              </div>
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="offers-nav-tabs">
          <button
            type="button"
            className={`offers-tab-btn ${activeTab === "offers" ? "active" : ""}`}
            onClick={() => setActiveTab("offers")}
          >
            🔎 Live Offers & Details
          </button>
          <button
            type="button"
            className={`offers-tab-btn ${activeTab === "comparison" ? "active" : ""}`}
            onClick={() => setActiveTab("comparison")}
          >
            📊 Cross-Platform Price Comparison ({comparisons.length} Stores)
          </button>
        </div>

        {/* Tab 1: Bank & Wallet Offers */}
        {activeTab === "offers" && (
          <div className="offers-tab-content">
            <LiveProductDetails product={product} />
          </div>
        )}

        {/* Tab 2: Cross-Platform Price Comparison */}
        {activeTab === "comparison" && (
          <div className="comparison-tab-content">
            <div className="comparison-header-banner">
              <div className="comp-banner-left">
                <span className="trophy-comp-icon">🏆</span>
                <div>
                  <h4>
                    {lowestAcrossAll
                      ? `Lowest listed: ${lowestAcrossAll.storeName} at ${lowestAcrossAll.listedPriceFormatted}`
                      : "No comparable listings found"}
                  </h4>
                  <p>
                    {foundCount} store{foundCount === 1 ? "" : "s"} list this model. Below: each store's live offers,
                    GST invoice and the price after each offer, read from the store's own product page.
                  </p>
                </div>
              </div>
            </div>

            <LivePriceComparison comparisons={comparisons} onOrder={onOrder} />
          </div>
        )}

        {/* Modal Footer */}
        <div className="offers-modal-footer">
          <div className="footer-verified-note">
            <span className="shield-icon">🛡️</span>
            <span>Prices are scraped from the stores; offers and delivery are read live from each product page</span>
          </div>
          <div className="footer-actions">
            <a
              href={product.url || `https://www.google.com/search?q=${encodeURIComponent(product.name)}`}
              target="_blank"
              rel="noopener noreferrer"
              className="footer-go-store-btn"
            >
              Go to {product.sourceName || product.channel || "Store"} Website ↗
            </a>
            <button type="button" className="footer-close-btn" onClick={onClose}>
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
