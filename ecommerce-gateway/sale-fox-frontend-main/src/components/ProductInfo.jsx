import React, { useState } from "react";
import "./ProductInfo.css";
import { getCrossPlatformComparison, formatINR } from "../services/offersService";
import { parsePriceNumber } from "../services/searchService";
import LiveProductDetails from "./LiveProductDetails";

export default function ProductInfo({
  product,
  allProducts = [],
  onBack,
  onOpenBankOffers: _onOpenBankOffers, // offers now shown inline by LiveProductDetails
  onOpenAutomation,
}) {
  const [selectedImage, setSelectedImage] = useState(product?.image);

  if (!product) {
    return (
      <main className="main-content product-page-view">
        <div className="product-page-empty">
          <p>No product selected.</p>
          <button type="button" className="pdp-back-btn" onClick={onBack}>
            ← Back to Products
          </button>
        </div>
      </main>
    );
  }

  const comparisons = getCrossPlatformComparison(product, allProducts);

  const priceNum =
    typeof product.priceNum === "number" && product.priceNum > 0
      ? product.priceNum
      : parsePriceNumber(product.price) || 0;

  const galleryImages = [
    product.image,
    product.image,
    product.image,
  ].filter(Boolean);

  // Only specs the store returned (a made-up default list used to be shown when there were none).
  const specsList = Array.isArray(product.specs) ? product.specs : [];

  const brandName = product.brand || product.sourceName || "Smartphone";

  return (
    <main className="main-content product-page-view">
      {/* Breadcrumb Navigation */}
      <nav className="pdp-breadcrumb-nav" aria-label="Breadcrumb">
        <button type="button" className="breadcrumb-back-btn" onClick={onBack}>
          <span className="back-arrow">←</span>
          <span>Back to Products</span>
        </button>
        <span className="breadcrumb-separator">/</span>
        <span className="breadcrumb-item">Mobiles</span>
        <span className="breadcrumb-separator">/</span>
        <span className="breadcrumb-item">{brandName}</span>
        <span className="breadcrumb-separator">/</span>
        <span className="breadcrumb-active" title={product.name}>
          {product.name}
        </span>
      </nav>

      {/* Main PDP Layout */}
      <div className="pdp-layout-grid">
        {/* Left Column: Image Gallery */}
        <div className="pdp-gallery-column">
          <div className="pdp-main-image-card">
            <span
              className="pdp-platform-badge"
              style={{ backgroundColor: product.badgeColor || "#0078ad" }}
            >
              {product.sourceName || product.channel || "Verified Store"}
            </span>
            <img
              src={selectedImage || product.image}
              alt={product.name}
              className="pdp-main-image"
              onError={(e) => {
                e.target.src = "https://fdn2.gsmarena.com/vv/bigpic/vivo-x-fold3-pro.jpg";
              }}
            />
          </div>

          <div className="pdp-thumbnails-strip">
            {galleryImages.map((imgUrl, idx) => (
              <button
                key={idx}
                type="button"
                className={`pdp-thumb-btn ${selectedImage === imgUrl ? "active" : ""}`}
                onClick={() => setSelectedImage(imgUrl)}
              >
                <img src={imgUrl} alt={`Thumbnail ${idx + 1}`} />
              </button>
            ))}
          </div>

          {/* Quick Actions under Gallery */}
          <div className="pdp-action-buttons-wrap">
            {product.url && product.url !== "#" ? (
              <a
                href={product.url}
                target="_blank"
                rel="noopener noreferrer"
                className="pdp-buy-store-btn"
              >
                <span>Buy on {product.sourceName || product.channel || "Store"}</span>
                <span className="external-icon">↗</span>
              </a>
            ) : (
              <a
                href={`https://www.google.com/search?q=${encodeURIComponent(product.name)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="pdp-buy-store-btn"
              >
                <span>Buy Online ↗</span>
              </a>
            )}
            {onOpenAutomation && (
              <button
                type="button"
                className="pdp-buy-store-btn"
                onClick={() => onOpenAutomation(product)}
              >
                Start store checkout
              </button>
            )}

          </div>
        </div>

        {/* Right Column: Product Details & Offers */}
        <div className="pdp-details-column">
          <div className="pdp-header-meta">
            <span className="pdp-brand-tag">{brandName}</span>
            <span className="pdp-seller-pill">Sold by: <strong>{product.seller || "Official Store"}</strong></span>
            {product.inStock !== false && <span className="pdp-stock-tag in-stock">✓ In Stock</span>}
          </div>

          <h1 className="pdp-product-title">{product.name}</h1>

          {/* Ratings & Reviews */}
          <div className="pdp-ratings-bar">
            <span className="pdp-star-rating">
              {product.rating ? (
                <>
                  <span className="star">★</span> {product.rating}
                </>
              ) : (
                "No rating"
              )}
            </span>
            {product.rating && <span className="pdp-rating-count">Store rating</span>}
            <span className="pdp-assured-badge">
              ✓ {product.badge || "Verified Delivery"}
            </span>
          </div>

          {/* Price & Savings Box */}
          <div className="pdp-price-box">
            <div className="pdp-price-primary-row">
              <span className="pdp-current-price">{product.price || formatINR(priceNum)}</span>
              {product.originalPrice && (
                <span className="pdp-original-mrp">{product.originalPrice}</span>
              )}
              {product.discount && (
                <span className="pdp-discount-badge">{product.discount}</span>
              )}
            </div>

          </div>

          {/* Live details from the store's own product page: offers, delivery date, max quantity,
              colour, seller, stock, specs. (Replaced the saved offer list and a fake PIN checker that
              answered "Available ... in 1-2 days!" for any PIN.) */}
          <LiveProductDetails product={product} />

          {/* Live 5-Platform Price Comparison Table */}
          <div className="pdp-comparison-section">
            <div className="pdp-section-heading-row">
              <h3 className="pdp-section-heading">
                <span className="section-icon">📊</span>
                <span>Live Price Comparison (5 Allowed Stores)</span>
              </h3>
              <span className="pdp-section-sub">Compare where to buy for cheapest price</span>
            </div>

            <div className="pdp-comparison-table-wrap">
              <table className="pdp-comparison-table">
                <thead>
                  <tr>
                    <th>Store</th>
                    <th>Listed Price</th>
                    <th>Bank Discount</th>
                    <th>Effective Price</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {comparisons.map((c) => (
                    <tr key={c.storeId} className={c.isLowest ? "pdp-lowest-row" : ""}>
                      <td className="pdp-store-cell">
                        <span className="store-emoji">{c.storeIcon}</span>
                        <strong>{c.storeName}</strong>
                        {c.isCurrentStore && <span className="pdp-curr-tag">Viewing</span>}
                      </td>
                      <td className="pdp-listed-cell">{c.listedPriceFormatted}</td>
                      <td className="pdp-discount-cell">
                        <span className="disc-green">{c.bankDiscountFormatted}</span>
                      </td>
                      <td className="pdp-effective-cell">
                        <strong className="eff-price-txt">{c.effectivePriceFormatted}</strong>
                        {c.isLowest && <span className="lowest-pill">Lowest 🏆</span>}
                      </td>
                      <td className="pdp-action-cell">
                        <a
                          href={c.productUrl || "#"}
                          target="_blank"
                          rel="noopener noreferrer"
                          className={`pdp-store-link-btn ${c.isLowest ? "lowest-btn" : ""}`}
                        >
                          {c.available ? "Visit Store ↗" : "Search ↗"}
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Technical Specifications */}
          <div className="pdp-specs-section">
            <h3 className="pdp-section-heading">
              <span className="section-icon">⚙️</span>
              <span>Key Features & Specifications</span>
            </h3>

            <div className="pdp-specs-grid">
              {specsList.length === 0 && (
                <div className="pdp-spec-item">
                  <span className="spec-text">Not provided in the search results; see the live details above.</span>
                </div>
              )}
              {specsList.map((spec, i) => (
                <div key={i} className="pdp-spec-item">
                  <span className="spec-bullet">✓</span>
                  <span className="spec-text">{spec}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}

