import React, { useState } from "react";
import "./BigSearchBar.css";
import { ALL_STORES_LABEL, SCRAPERS_CONFIG } from "../services/scrapersConfig";

export default function BigSearchBar({
  searchQuery = "",
  onSearchChange,
  onSearchSubmit,
  scraperStatuses = {},
  isScrapingLive = false,
  selectedPlatform = ALL_STORES_LABEL,
  onSelectPlatform,
  storeCounts = {},
}) {
  const [localInput, setLocalInput] = useState(searchQuery);

  const handleSubmit = (e) => {
    e.preventDefault();
    const query = localInput.trim();
    if (onSearchChange) onSearchChange(query);
    if (onSearchSubmit) onSearchSubmit(query);
  };

  const handleChipClick = (query) => {
    setLocalInput(query);
    if (onSearchChange) onSearchChange(query);
    if (onSearchSubmit) onSearchSubmit(query);
  };

  const handlePlatformClick = (platformName) => {
    if (onSelectPlatform) {
      onSelectPlatform(platformName);
    }
  };

  const completedCount = Object.values(scraperStatuses).filter(
    (s) => s.status === "completed" || s.status === "ready"
  ).length;

  const totalScrapers = SCRAPERS_CONFIG.length;
  const progressPct = totalScrapers > 0 ? Math.round((completedCount / totalScrapers) * 100) : 0;

  // Filter pills: "All N Stores" + every active store (hidden stores are left out automatically).
  const STORE_ICONS = { jiomart: "🔵", reliance: "🔴", flipkart: "🛍️", amazon: "🟠", croma: "🟢" };
  const keyStores = [
    { name: ALL_STORES_LABEL, icon: "🌟", count: storeCounts.all },
    ...SCRAPERS_CONFIG.map((s) => ({ name: s.name, icon: STORE_ICONS[s.id] || "📱", count: storeCounts[s.id] })),
  ];

  return (
    <div className="big-hero-search-container">
      <div className="big-hero-badge">
        <span className="live-dot-pulse" />
        <span>Live Multi-Store Price Comparison Engine ({totalScrapers} Stores)</span>
      </div>

      <h1 className="big-hero-title">
        Compare Live Prices Across <span className="highlight-text">{totalScrapers} E-Commerce Stores</span>
      </h1>
      <p className="big-hero-subtitle">
        Type any product (e.g. <strong>"iPhone 15"</strong>, <strong>"HP Victus laptop"</strong>, <strong>"Sony Bravia 55 inch TV"</strong>) to search all {totalScrapers} supported stores.
      </p>

      {/* Main Search Form */}
      <form className="big-search-box-form" onSubmit={handleSubmit}>
        <div className="big-search-input-wrap">
          <svg
            className="big-search-icon"
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>

          <input
            type="text"
            className="big-search-input-field"
            placeholder={`Search any product across ${totalScrapers} stores...`}
            value={localInput}
            onChange={(e) => {
              setLocalInput(e.target.value);
              if (onSearchChange) onSearchChange(e.target.value);
            }}
          />

          {localInput && (
            <button
              type="button"
              className="big-search-clear-btn"
              onClick={() => {
                setLocalInput("");
                if (onSearchChange) onSearchChange("");
              }}
              title="Clear search"
            >
              ✕
            </button>
          )}

          <button
            type="submit"
            className={`big-search-submit-btn ${isScrapingLive ? "loading" : ""}`}
            disabled={isScrapingLive}
          >
            {isScrapingLive ? (
              <>
                <span className="spinner-icon" />
                <span>Scraping {totalScrapers} Stores...</span>
              </>
            ) : (
              <>
                <span>Search {ALL_STORES_LABEL}</span>
                <span className="arrow-icon">→</span>
              </>
            )}
          </button>
        </div>
      </form>

      {/* Quick Search Suggestions */}
      <div className="quick-suggestions-row">
        <span className="suggestion-label">Trending Searches:</span>
        {["ai pulse 2", "iPhone 15", "Galaxy S24 Ultra", "iPhone 16 Pro", "Samsung S23 5G", "Croma iPhone 17"].map(
          (item) => (
            <button
              key={item}
              type="button"
              className="quick-chip-btn"
              onClick={() => handleChipClick(item)}
            >
              {item}
            </button>
          )
        )}
      </div>

      {/* Instant Store Switcher Row */}
      <div className="instant-store-tabs">
        <span className="store-tabs-label">Filter Store:</span>
        {keyStores.map((st) => {
          const isSelected =
            (selectedPlatform || "").toLowerCase() === st.name.toLowerCase() ||
            (st.name.includes("All") && (selectedPlatform || "").toLowerCase().includes("all"));
          return (
            <button
              key={st.name}
              type="button"
              className={`store-tab-pill ${isSelected ? "active" : ""}`}
              onClick={() => handlePlatformClick(st.name)}
            >
              <span>{st.icon}</span>
              <span>{st.name}</span>
              {st.count !== undefined && <span className="tab-count">({st.count})</span>}
            </button>
          );
        })}
      </div>

      {/* Live Parallel Scraper Monitor Board */}
      <div className="live-scrapers-monitor-board">
        <div className="monitor-header">
          <div className="monitor-title">
            <span className="signal-icon">⚡</span>
            <span>Parallel Scraper Live Engine ({completedCount}/{totalScrapers} Responded)</span>
          </div>
          {isScrapingLive && (
            <div className="monitor-progress-bar-wrap">
              <div
                className="monitor-progress-fill"
                style={{ width: `${Math.max(10, progressPct)}%` }}
              />
            </div>
          )}
        </div>

        <div className="scrapers-chips-grid">
          {SCRAPERS_CONFIG.map((scraper) => {
            const st = scraperStatuses[scraper.id] || {};
            const statusKey = st.status || "idle";
            const count = st.count || 0;
            const isSelected = (selectedPlatform || "").toLowerCase() === scraper.name.toLowerCase();

            let badgeClass = "badge-idle";
            let label = scraper.name;
            let icon = "⚪";

            if (statusKey === "searching" || statusKey === "scraping") {
              badgeClass = "badge-scraping";
              label = `${scraper.name} Scanning...`;
              icon = "🟡";
            } else if (statusKey === "completed") {
              badgeClass = count > 0 ? "badge-success" : "badge-empty";
              const shortWhy = {
                NO_MATCH: "not sold",
                BLOCKED_BY_STORE: "blocked by site",
                STORE_NOT_REACHABLE: "not reachable",
                RATE_LIMITED: "rate limited",
                PARSE_ERROR: "page changed",
                TEMPORARY_ERROR: "temporary error",
              }[st.resultStatus];
              label = count > 0 ? `${scraper.name} (${count})` : `${scraper.name} (0${shortWhy ? ` · ${shortWhy}` : ""})`;
              icon = count > 0 ? "🟢" : "⚪";
            } else if (statusKey === "offline" || statusKey === "error") {
              // Say what actually happened instead of always "Offline".
              const reason = String(st.error || st.message || "");
              const kind = /blocked|403|access denied/i.test(reason)
                ? "Blocked by site"
                : /already running/i.test(reason)
                  ? "Busy, try again"
                  : statusKey === "offline" ? "Offline" : "Error";
              badgeClass = "badge-offline";
              label = `${scraper.name} (${kind})`;
              icon = "🔴";
            }

            return (
              <button
                key={scraper.id}
                type="button"
                className={`scraper-chip ${badgeClass} ${isSelected ? "selected-chip" : ""}`}
                onClick={() => handlePlatformClick(scraper.name)}
                title={st.error ? `${scraper.name}: ${st.error}` : st.reason && !count ? `${scraper.name}: ${st.reason}` : `Click to filter only ${scraper.name} products`}
                style={{ "--brand-accent": scraper.color }}
              >
                <span className="scraper-chip-icon">{icon}</span>
                <span className="scraper-chip-name">{label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

