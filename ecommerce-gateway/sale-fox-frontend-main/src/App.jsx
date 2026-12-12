import { useState, useMemo, useEffect } from "react";
import "./App.css";
import Navbar from "./components/Navbar";
import ProductCard from "./components/ProductCard";
import Sidebar from "./components/Sidebar";
import WishlistPage from "./components/WishlistPage";
import OrdersPage from "./components/OrdersPage";
import StoreHealthPage from "./components/StoreHealthPage";
import { listPriceAlerts } from "./services/priceWatchService";
import SetupStatusCard from "./components/SetupStatusCard";
import SetupPage from "./components/SetupPage";
import AdminPage from "./components/AdminPage";
import { UNIFIED_API_BASE } from "./services/scrapersConfig";
import ScraperDropdown from "./components/ScraperDropdown";
import SortDropdown from "./components/SortDropdown";
import BankOffersAndComparisonModal from "./components/BankOffersAndComparisonModal";
import SamsungBulkBotModal from "./components/SamsungBulkBotModal";
import CompareEverywhere from "./components/CompareEverywhere";
import ModelGroupGrid from "./components/ModelGroupGrid";
import { relevance } from "./services/relevance";
import BigSearchBar from "./components/BigSearchBar";
import ProductInfo from "./components/ProductInfo";
import { ALL_STORES_LABEL, SCRAPERS_CONFIG, isHiddenChannel } from "./services/scrapersConfig.js";
import {
  parseSmartQuery,
  filterProducts,
  getSearchHistory,
  saveSearchQuery,
  deleteHistoryItem,
  clearAllHistory,
  parsePriceNumber,
  parseRatingNumber,
  fetchUnifiedCatalog,
  searchAcrossConfiguredScrapers,
  checkAllScrapersHealth,
} from "./services/searchService.js";

const INITIAL_FILTERS = {
  minPrice: "",
  maxPrice: "",
  minRating: "",
  inStockOnly: false,
  primeOnly: false,
  brand: "",
  sortBy: "relevance",
};

function getAutomationStoreId(value) {
  const store = String(value || "").trim().toLowerCase();
  if (store === "reliance digital") return "reliance";
  if (store === "jio mart") return "jiomart";
  return store;
}

function App() {
  const [activeTab, setActiveTab] = useState("All Products");
  // Signed-in user (admin / client), 11 Dec 2026
  const [me, setMe] = useState(null);
  useEffect(() => {
    fetch(`${UNIFIED_API_BASE}/me`, { signal: AbortSignal.timeout(10000) })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setMe(d))
      .catch(() => {});
  }, []);
  // Phase 0: a new install without any store account opens Account Setup first (9 Dec 2026).
  useEffect(() => {
    fetch(`${UNIFIED_API_BASE}/setup/overview`, { signal: AbortSignal.timeout(10000) })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        // once per browser, so a person who wants to look around first is not sent back every time
        if (d && d.progress && d.progress.profiles === 0 && !localStorage.getItem("salefox_setup_prompted")) {
          localStorage.setItem("salefox_setup_prompted", "1");
          setActiveTab("Setup");
        }
      })
      .catch(() => {});
  }, []);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  // Search & Filter State
  const [searchQuery, setSearchQuery] = useState("");
  const [executedQuery, setExecutedQuery] = useState("");
  const [searchHistory, setSearchHistory] = useState(() => getSearchHistory());
  const [isFilterOpen, setIsFilterOpen] = useState(false);
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [activeCategory, setActiveCategory] = useState("All products");

  // Multi-Scraper Platform Selection (Default to all unified API stores)
  const [selectedPlatform, setSelectedPlatform] = useState(ALL_STORES_LABEL);

  // Global Unified Products Pool (saved API products + live scraped results)
  const [allProductsPool, setAllProductsPool] = useState([]);
  const [liveSearchResults, setLiveSearchResults] = useState([]);
  const [isScrapingLive, setIsScrapingLive] = useState(false);
  const [scraperStatuses, setScraperStatuses] = useState({});
  const [scraperError, setScraperError] = useState("");
  // Progress for the live-scraper banner. It was used but never defined, so the banner blanked the app (8 Dec 2026).
  // Taken from the real per-store status updates: the chosen store's own progress, else the average of all stores.
  const scraperProgress = (() => {
    const entries = Object.entries(scraperStatuses || {});
    const wanted = String(selectedPlatform || "").toLowerCase();
    const own = entries.find(([id, st]) => id === getAutomationStoreId(selectedPlatform)
      || String(st?.name || "").toLowerCase() === wanted);
    if (own) return { message: own[1]?.message || "", progress: Number(own[1]?.progress) || 0 };
    const values = entries.map(([, st]) => Number(st?.progress) || 0);
    return { message: "", progress: values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length) : 0 };
  })();
  const [selectedOffersProduct, setSelectedOffersProduct] = useState(null);
  const [activeProductPage, setActiveProductPage] = useState(null);
  const [bulkBotProduct, setBulkBotProduct] = useState(null);
  const [compareProduct, setCompareProduct] = useState(null); // one click: same model on all stores
  const [groupByModel, setGroupByModel] = useState(true); // one card per product model (default)
  const [listingFilterKey, setListingFilterKey] = useState(null); // "See the N listings" of one model
  const [paymentAutomationStores, setPaymentAutomationStores] = useState(() => new Set());
  // Newest unread price-drop alert (polled from the backend checker)
  const [priceDropBanner, setPriceDropBanner] = useState(null);
  const [sessionExpired, setSessionExpired] = useState(false);

  useEffect(() => {
    let active = true;
    let timer = null;
    const poll = () =>
      listPriceAlerts()
        .then((data) => {
          if (!active) return;
          setSessionExpired(false);
          const unread = (data.alerts || []).filter((a) => !a.read);
          setPriceDropBanner(unread.length ? { count: unread.length, latest: unread[0] } : null);
        })
        .catch((err) => {
          // 9 Dec 2026: an old tab without a valid session polled this every minute (401). Stop and say so.
          if (active && err?.status === 401) {
            setSessionExpired(true);
            clearInterval(timer);
          }
        });
    poll();
    timer = setInterval(poll, 60000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [activeTab]); // re-poll on page change so "Mark all as read" clears the banner at once

  // Load saved unified catalogs and check all supported stores on mount.
  useEffect(() => {
    let isMounted = true;
    fetchUnifiedCatalog()
      .then((products) => {
        // Saved products from hidden stores (Apple/Oppo/Vivo catalogs) are not shown.
        const visible = products.filter((p) => !isHiddenChannel(p.channel));
        if (isMounted && visible.length > 0) setAllProductsPool(visible);
      })
      .catch((error) => {
        if (isMounted) {
          setScraperError(`Could not load saved products: ${error.message}`);
        }
      });

    checkAllScrapersHealth().then((healthMap) => {
      if (!isMounted) return;
      const initialStatus = {};
      SCRAPERS_CONFIG.forEach((s) => {
        initialStatus[s.id] = {
          name: s.name,
          color: s.color,
          status: healthMap[s.id] ? "completed" : "idle",
          count: 0,
          message: healthMap[s.id] ? `${s.name} Online` : `${s.name} Standby`,
        };
      });
      setScraperStatuses(initialStatus);
    });
    fetch("/api/payment-systems")
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || `Server returned ${response.status}`);
        return data.stores || [];
      })
      .then((stores) => {
        if (isMounted) setPaymentAutomationStores(new Set(stores.map((store) => store.id)));
      })
      .catch((error) => {
        if (isMounted) setScraperError(`Could not load payment capabilities: ${error.message}`);
      });
    return () => {
      isMounted = false;
    };
  }, []);

  const toggleSidebar = () => {
    setIsSidebarOpen((prev) => !prev);
  };

  const closeSidebar = () => {
    setIsSidebarOpen(false);
  };

  // Approach 1: Frontend Parallel Fan-Out (Promise.allSettled) with Progressive Streaming
  const handleSearchSubmit = async (queryToRun) => {
    const q = (queryToRun !== undefined ? queryToRun : searchQuery).trim();
    if (!q) {
      setExecutedQuery("");
      return;
    }

    setExecutedQuery(q);
    setSearchQuery(q);
    setActiveTab("All Products");
    setScraperError("");
    setLiveSearchResults([]);
    setActiveProductPage(null);

    // Save to localStorage history
    const updatedHistory = saveSearchQuery(q, filters);
    setSearchHistory(updatedHistory);

    setIsScrapingLive(true);

    try {
      await searchAcrossConfiguredScrapers(
        q,
        filters,
        // Individual scraper status updates (connecting, scraping, completed, offline)
        (scraperId, statusData) => {
          setScraperStatuses((prev) => ({
            ...prev,
            [scraperId]: { ...prev[scraperId], ...statusData },
          }));
        },
        // Progressive streaming: As soon as scraper returns, batch is rendered immediately!
        (newBatch) => {
          setLiveSearchResults((prev) => {
            const map = new Map();
            prev.forEach((item) => map.set(item.id, item));
            newBatch.forEach((item) => map.set(item.id, item));
            return Array.from(map.values());
          });

          setAllProductsPool((prev) => {
            const map = new Map();
            prev.forEach((item) => map.set(item.id, item));
            newBatch.forEach((item) => map.set(item.id, item));
            return Array.from(map.values());
          });
        }
      );
    } catch (err) {
      console.warn("Global multi-scraper execution error:", err);
      setScraperError(err.message || "Failed to query live scrapers.");
    } finally {
      setIsScrapingLive(false);
    }
  };

  // Delete individual item from history
  const handleDeleteHistoryItem = (id) => {
    const updated = deleteHistoryItem(id);
    setSearchHistory(updated);
  };

  // Clear all search history
  const handleClearHistory = () => {
    const updated = clearAllHistory();
    setSearchHistory(updated);
  };

  // Reset all filters
  const handleResetFilters = () => {
    setFilters(INITIAL_FILTERS);
  };

  // Check if any non-default filters are active
  const hasActiveFilters = useMemo(() => {
    return (
      Boolean(filters.minPrice) ||
      Boolean(filters.maxPrice) ||
      Boolean(filters.minRating) ||
      filters.inStockOnly ||
      filters.primeOnly ||
      Boolean(filters.brand) ||
      filters.sortBy !== "relevance"
    );
  }, [filters]);

  // NLP Analysis for the executed query
  const parsedNLP = useMemo(() => {
    return parseSmartQuery(executedQuery);
  }, [executedQuery]);

  // Unified Product Catalog: Merges standard catalog + pre-cached scraped products + live scraped results
  const allUnifiedProducts = useMemo(() => {
    const map = new Map();
    // Only real scraped items (from disk + live search). No hand-written sample products.
    allProductsPool.forEach((p) => map.set(p.asin || p.id, p));
    return Array.from(map.values());
  }, [allProductsPool]);

// Strict store platform filter matcher: ensures each store only shows its own products
function matchesPlatform(product, selectedPlatform) {
  if (!product) return false;
  if (!selectedPlatform) return true;
  const target = selectedPlatform.toLowerCase().trim();
  if (target === "all" || target.includes("all")) {
    return true;
  }

  const channel = (product.channel || "").toLowerCase();

  // Strict store-to-channel isolation for the 5 allowed stores
  if (target.includes("reliance")) {
    return channel === "reliance" || channel.includes("reliance");
  }
  if (target.includes("jiomart") || target.includes("jio")) {
    return channel === "jiomart" || channel.includes("jiomart");
  }
  if (target.includes("croma")) {
    return channel === "croma" || channel.includes("croma");
  }
  if (target.includes("amazon")) {
    return channel === "amazon" || channel.includes("amazon");
  }
  if (target.includes("flipkart")) {
    return channel === "flipkart" || channel.includes("flipkart");
  }
  if (target.includes("vivo")) {
    return channel === "vivo" || channel.includes("vivo") || (product.brand && product.brand.toLowerCase() === "vivo");
  }
  if (target.includes("apple")) {
    return channel === "apple" || channel.includes("apple") || (product.brand && product.brand.toLowerCase() === "apple");
  }
  if (target.includes("samsung")) {
    return channel === "samsung" || channel.includes("samsung") || (product.brand && product.brand.toLowerCase() === "samsung");
  }
  if (target.includes("oppo")) {
    return channel === "oppo" || channel.includes("oppo") || (product.brand && product.brand.toLowerCase() === "oppo");
  }

  // Direct channel match
  if (channel && (channel === target || channel.includes(target) || target.includes(channel))) {
    return true;
  }

  // Any other non-allowed platform
  return false;
}

  // Connect scraper dropdown selection with specific backend catalog data
  const platformProducts = useMemo(() => {
    return allUnifiedProducts.filter((product) => matchesPlatform(product, selectedPlatform));
  }, [allUnifiedProducts, selectedPlatform]);

  // Compute Search Results: Directly displays backend scraper results filtered by selected platform
  const filteredSearchResults = useMemo(() => {
    if (!executedQuery) return [];

    // When live scrapers have responded, strictly verify query and model accuracy!
    if (liveSearchResults && liveSearchResults.length > 0) {
      const platformFiltered = liveSearchResults.filter((p) => matchesPlatform(p, selectedPlatform));
      // Strict Model Isolation: Never allow unrelated models (like S26 or A56) to leak when searching S24 Ultra
      let results = filterProducts(platformFiltered, executedQuery, filters);

      if (filters.inStockOnly) {
        results = results.filter((p) => p.inStock);
      }
      if (filters.minPrice) {
        results = results.filter((p) => (p.priceNum || parsePriceNumber(p.price)) >= Number(filters.minPrice));
      }
      if (filters.maxPrice) {
        results = results.filter((p) => (p.priceNum || parsePriceNumber(p.price)) <= Number(filters.maxPrice));
      }

      return [...results].sort((a, b) => {
        const priceA = parsePriceNumber(a.price);
        const priceB = parsePriceNumber(b.price);
        const ratingA = parseRatingNumber(a.rating);
        const ratingB = parseRatingNumber(b.rating);

        if (filters.sortBy === "price_asc") return priceA - priceB;
        if (filters.sortBy === "price_desc") return priceB - priceA;
        if (filters.sortBy === "rating_desc") return ratingB - ratingA;
        // "relevance": exact matches first, then closest to what was typed, then cheapest
        return (a.matchType === "related") - (b.matchType === "related")
          || relevance(b.modelName || b.name, executedQuery) - relevance(a.modelName || a.name, executedQuery)
          || (priceA || Infinity) - (priceB || Infinity);
      });
    }

    // Fallback when scrapers have not responded yet: filter pre-scraped disk catalog
    const platformFiltered = allUnifiedProducts.filter((p) => matchesPlatform(p, selectedPlatform));
    const results = filterProducts(platformFiltered, executedQuery, filters);

    return [...results].sort((a, b) => {
      const priceA = parsePriceNumber(a.price);
      const priceB = parsePriceNumber(b.price);
      const ratingA = parseRatingNumber(a.rating);
      const ratingB = parseRatingNumber(b.rating);

      if (filters.sortBy === "price_asc") return priceA - priceB;
      if (filters.sortBy === "price_desc") return priceB - priceA;
      if (filters.sortBy === "rating_desc") return ratingB - ratingA;
      return 0;
    });
  }, [executedQuery, filters, liveSearchResults, allUnifiedProducts, selectedPlatform]);

  // Apply any active smart filters or executed query to the catalog
  const displayedProducts = useMemo(() => {
    if (executedQuery) {
      return filteredSearchResults;
    }

    let pool = platformProducts;
    if (hasActiveFilters) {
      pool = filterProducts(platformProducts, "", filters);
    }

    return [...pool].sort((a, b) => {
      const priceA = parsePriceNumber(a.price);
      const priceB = parsePriceNumber(b.price);
      const ratingA = parseRatingNumber(a.rating);
      const ratingB = parseRatingNumber(b.rating);

      if (filters.sortBy === "price_asc") return priceA - priceB;
      if (filters.sortBy === "price_desc") return priceB - priceA;
      if (filters.sortBy === "rating_desc") return ratingB - ratingA;
      return 0; // relevance
    });
  }, [platformProducts, filteredSearchResults, executedQuery, hasActiveFilters, filters]);

  // Lowest Price Comparison Banner across all returned products
  const bestDealProduct = useMemo(() => {
    if (!filteredSearchResults || filteredSearchResults.length === 0) return null;
    const valid = filteredSearchResults.filter(
      (p) => p.matchType !== "related" && ((p.priceNum && p.priceNum > 0) || parsePriceNumber(p.price) > 0)
    );
    if (valid.length === 0) return null;
    return valid.reduce((lowest, curr) => {
      const lowestVal = lowest.priceNum || parsePriceNumber(lowest.price);
      const currVal = curr.priceNum || parsePriceNumber(curr.price);
      return currVal < lowestVal ? curr : lowest;
    }, valid[0]);
  }, [filteredSearchResults]);

  // Store pills count the current search's results once a search has run (not the whole saved catalog).
  const pillPool = executedQuery && liveSearchResults && liveSearchResults.length > 0 ? liveSearchResults : allUnifiedProducts;

  // Available brands for filter dropdown
  const availableBrands = useMemo(() => {
    const set = new Set();
    platformProducts.forEach((p) => {
      if (p.brand) set.add(p.brand);
    });
    return Array.from(set).sort();
  }, [platformProducts]);

  return (
    <div className="app">
      {/* Modern Left Sidebar */}
      <Sidebar
        user={me}
        activeItem={selectedPlatform}
        onSelectItem={(item) => {
          if (item === "Croma" || item === "Amazon" || item === "Flipkart" || item === "Reliance" || item === "Reliance Digital" || item === "JioMart") {
            setSelectedPlatform(item);
            setActiveTab("All Products");
          } else {
            setActiveTab(item);
          }
          setActiveProductPage(null);
          closeSidebar();
        }}
        isOpen={isSidebarOpen}
        onClose={closeSidebar}
        counts={{
          all: allUnifiedProducts.length,
          jiomart: allUnifiedProducts.filter((p) => (p.channel || "").toLowerCase().includes("jiomart")).length,
          reliance: allUnifiedProducts.filter((p) => (p.channel || "").toLowerCase().includes("reliance")).length,
          flipkart: allUnifiedProducts.filter((p) => (p.channel || "").toLowerCase().includes("flipkart")).length,
          amazon: allUnifiedProducts.filter((p) => (p.channel || "").toLowerCase().includes("amazon")).length,
          croma: allUnifiedProducts.filter((p) => (p.channel || "").toLowerCase().includes("croma")).length,
        }}
      />

      {/* Main Content Area */}
      <div className="main-layout-wrapper">
        <Navbar
          onToggleSidebar={toggleSidebar}
          searchQuery={searchQuery}
          onSearchChange={(val) => {
            setSearchQuery(val);
            if (!val.trim()) setExecutedQuery("");
          }}
          onSearchSubmit={handleSearchSubmit}
          searchHistory={searchHistory}
          onDeleteHistoryItem={handleDeleteHistoryItem}
          onClearHistory={handleClearHistory}
          onToggleFilters={() => setIsFilterOpen((prev) => !prev)}
          isFilterOpen={isFilterOpen}
          hasActiveFilters={hasActiveFilters}
          activeCategory={activeCategory}
          onOpenOrders={() => setActiveTab("Orders")}
          onCategorySelect={(cat) => {
            setActiveCategory(cat);
            if (cat === "Mobiles" || cat === "All products") {
              setActiveTab("All Products");
            }
            setActiveProductPage(null);
          }}
        />

        {sessionExpired && (
          <div role="alert" style={{ margin: "8px 16px", padding: "10px 14px", borderRadius: 8, background: "#fef2f2",
            border: "1px solid #fca5a5", color: "#7f1d1d", display: "flex", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
            <span><strong>Session expired.</strong> This page is no longer signed in to the app (it was opened before a restart
              or on another address). Reload to continue.</span>
            <button type="button" onClick={() => window.location.reload()} style={{ padding: "6px 12px", borderRadius: 6,
              border: "1px solid #fca5a5", background: "#fff", cursor: "pointer" }}>Reload</button>
          </div>
        )}
        {priceDropBanner && activeTab !== "Wishlist" && (
          <div
            role="alert"
            style={{
              margin: "8px 16px", padding: "10px 14px", borderRadius: 8, background: "#f0fdf4",
              border: "1px solid #86efac", color: "#14532d", display: "flex", gap: 12,
              alignItems: "center", justifyContent: "space-between", flexWrap: "wrap",
            }}
          >
            <span>
              🔔 <strong>Price drop{priceDropBanner.count > 1 ? `s (${priceDropBanner.count})` : ""}:</strong>{" "}
              {priceDropBanner.latest.title} on {priceDropBanner.latest.store} is now ₹
              {Math.round(priceDropBanner.latest.new_price).toLocaleString("en-IN")} (was ₹
              {Math.round(priceDropBanner.latest.old_price).toLocaleString("en-IN")})
            </span>
            <button type="button" className="orders-btn" onClick={() => setActiveTab("Wishlist")}>
              View price alerts
            </button>
          </div>
        )}

        {/* Big Hero Search Bar with unified API scraper monitor (hidden on Account Setup: one task at a time) */}
        {activeTab !== "Setup" && activeTab !== "Admin" && (
          <BigSearchBar
            searchQuery={searchQuery}
            onSearchChange={(val) => {
              setSearchQuery(val);
              if (!val.trim()) setExecutedQuery("");
            }}
            onSearchSubmit={handleSearchSubmit}
            scraperStatuses={scraperStatuses}
            isScrapingLive={isScrapingLive}
            selectedPlatform={selectedPlatform}
            onSelectPlatform={(storeName) => {
              setSelectedPlatform(storeName);
              setActiveTab("All Products");
              setActiveProductPage(null);
            }}
            storeCounts={{
              all: pillPool.length,
              jiomart: pillPool.filter((p) => (p.channel || "").toLowerCase().includes("jiomart")).length,
              reliance: pillPool.filter((p) => (p.channel || "").toLowerCase().includes("reliance")).length,
              flipkart: pillPool.filter((p) => (p.channel || "").toLowerCase().includes("flipkart")).length,
              amazon: pillPool.filter((p) => (p.channel || "").toLowerCase().includes("amazon")).length,
              croma: pillPool.filter((p) => (p.channel || "").toLowerCase().includes("croma")).length,
              samsung: pillPool.filter((p) => (p.channel || "").toLowerCase().includes("samsung")).length,
              xiaomi: pillPool.filter((p) => (p.channel || "").toLowerCase().includes("xiaomi")).length,
            }}
          />
        )}

        {/* Global Smart Filter Toolbar (visible on demand or during search) */}
        {isFilterOpen && (
          <section className="smart-filter-toolbar" aria-label="Smart Filters">
            <div className="filter-toolbar-header">
              <span className="filter-toolbar-title">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3" />
                </svg>
                Smart Filters
              </span>
              {hasActiveFilters && (
                <button
                  type="button"
                  className="filter-reset-link"
                  onClick={handleResetFilters}
                >
                  Reset all filters
                </button>
              )}
            </div>

            <div className="filter-controls-grid">
              {/* Price Range */}
              <div className="filter-control-group">
                <label className="filter-label">Price Range (₹)</label>
                <div className="price-inputs-row">
                  <input
                    type="number"
                    placeholder="Min"
                    className="filter-input-number"
                    value={filters.minPrice}
                    onChange={(e) =>
                      setFilters((prev) => ({ ...prev, minPrice: e.target.value }))
                    }
                  />
                  <span className="price-separator">to</span>
                  <input
                    type="number"
                    placeholder="Max"
                    className="filter-input-number"
                    value={filters.maxPrice}
                    onChange={(e) =>
                      setFilters((prev) => ({ ...prev, maxPrice: e.target.value }))
                    }
                  />
                </div>
              </div>

              {/* Customer Rating */}
              <div className="filter-control-group">
                <label className="filter-label">Min Rating</label>
                <select
                  className="filter-select"
                  value={filters.minRating}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, minRating: e.target.value }))
                  }
                >
                  <option value="">All Ratings</option>
                  <option value="4.0">4.0★ & above</option>
                  <option value="4.3">4.3★ & above</option>
                  <option value="4.5">4.5★ & above</option>
                </select>
              </div>

              {/* Brand */}
              <div className="filter-control-group">
                <label className="filter-label">Brand</label>
                <select
                  className="filter-select"
                  value={filters.brand}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, brand: e.target.value }))
                  }
                >
                  <option value="">All Brands</option>
                  {availableBrands.map((b) => (
                    <option key={b} value={b}>
                      {b}
                    </option>
                  ))}
                </select>
              </div>

              {/* Sort By */}
              <div className="filter-control-group">
                <label className="filter-label">Sort By</label>
                <select
                  className="filter-select"
                  value={filters.sortBy}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, sortBy: e.target.value }))
                  }
                >
                  <option value="relevance">Relevance</option>
                  <option value="price_asc">Price: Low to High</option>
                  <option value="price_desc">Price: High to Low</option>
                  <option value="rating_desc">Highest Rated</option>
                </select>
              </div>

              {/* Checkboxes: In Stock & Prime */}
              <div className="filter-checkbox-group">
                <label className="filter-checkbox-label">
                  <input
                    type="checkbox"
                    checked={filters.inStockOnly}
                    onChange={(e) =>
                      setFilters((prev) => ({
                        ...prev,
                        inStockOnly: e.target.checked,
                      }))
                    }
                  />
                  <span>In-Stock Only</span>
                </label>

                <label className="filter-checkbox-label">
                  <input
                    type="checkbox"
                    checked={filters.primeOnly}
                    onChange={(e) =>
                      setFilters((prev) => ({
                        ...prev,
                        primeOnly: e.target.checked,
                      }))
                    }
                  />
                  <span>Prime / Assured</span>
                </label>
              </div>
            </div>
          </section>
        )}

        {/* Dedicated Product Page View when a user clicks on any phone */}
        {activeProductPage ? (
          <ProductInfo
            product={activeProductPage}
            allProducts={allUnifiedProducts}
            onBack={() => setActiveProductPage(null)}
            onOpenBankOffers={setSelectedOffersProduct}
            onOpenAutomation={
              paymentAutomationStores.has(getAutomationStoreId(activeProductPage.channel))
                ? setBulkBotProduct
                : undefined
            }
          />
        ) : (
          <>
            {/* Tab: Search Results View */}
        {activeTab === "Search Results" && (
          <main className="main-content">
            <div className="search-results-header-card">
              <div className="search-header-top">
                <h2>
                  Search Results for <span>"{executedQuery}"</span>
                </h2>
                <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                  <SortDropdown
                    sortBy={filters.sortBy}
                    onSortChange={(val) => setFilters((prev) => ({ ...prev, sortBy: val }))}
                  />
                  <ScraperDropdown
                    selectedPlatform={selectedPlatform}
                    onSelectPlatform={setSelectedPlatform}
                  />
                  <span className="results-count-badge">
                    {filteredSearchResults.length} {filteredSearchResults.length === 1 ? "product" : "products"} found
                  </span>
                </div>
              </div>

              {/* NLP Query Insights Bar */}
              {(parsedNLP.detectedBudget || parsedNLP.detectedBrand || hasActiveFilters) && (
                <div className="nlp-tags-row">
                  <span className="nlp-tags-lead">Applied constraints:</span>
                  {parsedNLP.detectedBudget && (
                    <span className="nlp-constraint-tag budget-tag">
                      🎯 Budget: {parsedNLP.detectedBudget}
                    </span>
                  )}
                  {(filters.brand || parsedNLP.detectedBrand) && (
                    <span className="nlp-constraint-tag brand-tag">
                      🏷️ Brand: {filters.brand || parsedNLP.detectedBrand}
                    </span>
                  )}
                  {filters.minRating && (
                    <span className="nlp-constraint-tag rating-tag">
                      ⭐ {filters.minRating}★ & above
                    </span>
                  )}
                  {filters.inStockOnly && (
                    <span className="nlp-constraint-tag">✓ In-Stock</span>
                  )}
                  {filters.primeOnly && (
                    <span className="nlp-constraint-tag">⚡ Prime / Assured</span>
                  )}
                </div>
              )}
            </div>

            {/* Best Deal Comparison Callout */}
            {bestDealProduct && (
              <div className="best-price-banner">
                <span className="best-price-icon">🏆</span>
                <span>
                  Lowest Price Found: <strong>{bestDealProduct.price}</strong> on <strong>{bestDealProduct.sourceName || bestDealProduct.brand}</strong> ({bestDealProduct.name})
                </span>
                {bestDealProduct.url && bestDealProduct.url !== "#" && (
                  <a
                    href={bestDealProduct.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="best-price-link"
                  >
                    View Best Deal →
                  </a>
                )}
              </div>
            )}

            {scraperError && (
              <div className="scraper-error-banner" role="alert">
                {scraperError}
              </div>
            )}

            {/* Live scraper progress */}
            {isScrapingLive && (
              <div className="scraper-progress-banner" role="status" aria-live="polite">
                <div className="scraper-progress-header">
                  <div className="scraper-progress-header-left">
                    <span className="scraper-pulse-dot" />
                    <span className="scraper-progress-msg">
                      <strong>Live {selectedPlatform} Scraper:</strong> {scraperProgress.message || `Scanning ${selectedPlatform} catalog...`}
                    </span>
                  </div>
                  <span className="scraper-progress-number">{scraperProgress.progress || 15}%</span>
                </div>
                <div className="scraper-progress-bar">
                  <div
                    className="scraper-progress-fill"
                    style={{ width: `${Math.max(12, scraperProgress.progress || 15)}%` }}
                  />
                </div>
              </div>
            )}

            {/* Product Grid: one card per model (default) or every store listing */}
            {filteredSearchResults.length > 0 && (
              <div className="mg-toggle" role="group" aria-label="Result view">
                <button type="button" className={groupByModel ? "on" : ""} onClick={() => { setGroupByModel(true); setListingFilterKey(null); }}>
                  One card per product
                </button>
                <button type="button" className={!groupByModel ? "on" : ""} onClick={() => setGroupByModel(false)}>
                  All store listings ({filteredSearchResults.length})
                </button>
                {listingFilterKey && !groupByModel && (
                  <button type="button" onClick={() => setListingFilterKey(null)}>✕ Show every model</button>
                )}
              </div>
            )}
            {filteredSearchResults.length > 0 && groupByModel ? (
              <ModelGroupGrid
                products={filteredSearchResults}
                onCompare={setCompareProduct}
                onShowListings={(g) => { setListingFilterKey(g.key); setGroupByModel(false); }}
                query={executedQuery}
              />
            ) : filteredSearchResults.length > 0 ? (
              <div className="product-grid">
                {filteredSearchResults
                  .filter((product) => !listingFilterKey || (product.modelKey || `title:${(product.name || "").toLowerCase()}`) === listingFilterKey)
                  .map((product) => (
                  <ProductCard
                    key={product.id}
                    matchType={product.matchType}
                    name={product.name}
                    image={product.image}
                    price={product.price}
                    originalPrice={product.originalPrice}
                    discount={product.discount}
                    rating={product.rating}
                    delivery={product.delivery}
                    seller={product.seller}
                    badge={product.badge}
                    badgeType={product.badgeType}
                    url={product.url}
                    channel={product.channel}
                    brand={product.brand}
                    sourceName={product.sourceName}
                    onOpenOffersModal={setSelectedOffersProduct}
                    onCompareEverywhere={setCompareProduct}
                    onOpenBulkAutomation={
                      paymentAutomationStores.has(getAutomationStoreId(product.channel))
                        ? setBulkBotProduct
                        : undefined
                    }
                    onSelectProduct={(p) => {
                      setActiveProductPage(p);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                  />
                ))}
              </div>
            ) : (
              <div className="search-empty-state">
                <div className="empty-state-icon">🔍</div>
                <h3>No products found</h3>
                <p>
                  No gadgets matched your search for <strong>"{executedQuery}"</strong> with the currently selected filters.
                </p>
                <div className="empty-state-actions">
                  {hasActiveFilters && (
                    <button
                      type="button"
                      className="placeholder-action-btn"
                      onClick={handleResetFilters}
                    >
                      Clear Filters
                    </button>
                  )}
                  <button
                    type="button"
                    className="placeholder-action-btn"
                    style={{ backgroundColor: "#2874f0" }}
                    onClick={() => setActiveTab("All Products")}
                  >
                    View All Products
                  </button>
                </div>
              </div>
            )}
          </main>
        )}

        {/* Tab 1: All Products (Unified Catalog) */}
        {activeTab === "All Products" && (
          <main className="main-content">
            <div className="product-section-header">
              <div className="section-title-wrap">
                <h2 className="product-section-title">
                  {executedQuery ? `Search Results for "${executedQuery}"` : `${selectedPlatform} Products`}
                </h2>
                <span className="product-count-sub">
                  Showing {displayedProducts.length} {displayedProducts.length === 1 ? "product" : "products"} {executedQuery ? `matching "${executedQuery}"` : `from ${selectedPlatform}`}
                </span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                <SortDropdown
                  sortBy={filters.sortBy}
                  onSortChange={(val) => setFilters((prev) => ({ ...prev, sortBy: val }))}
                />
                <ScraperDropdown
                  selectedPlatform={selectedPlatform}
                  onSelectPlatform={setSelectedPlatform}
                />
              </div>
            </div>

            {/* Best Deal Callout */}
            {bestDealProduct && executedQuery && (
              <div className="best-price-banner">
                <span className="best-price-icon">🏆</span>
                <span>
                  Lowest Price Found: <strong>{bestDealProduct.price}</strong> on <strong>{bestDealProduct.sourceName || bestDealProduct.brand}</strong> ({bestDealProduct.name})
                </span>
                {bestDealProduct.url && bestDealProduct.url !== "#" && (
                  <a
                    href={bestDealProduct.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="best-price-link"
                  >
                    View Best Deal →
                  </a>
                )}
              </div>
            )}

            {displayedProducts.length > 0 && (
              <div className="mg-toggle" role="group" aria-label="Result view">
                <button type="button" className={groupByModel ? "on" : ""} onClick={() => { setGroupByModel(true); setListingFilterKey(null); }}>
                  One card per product
                </button>
                <button type="button" className={!groupByModel ? "on" : ""} onClick={() => setGroupByModel(false)}>
                  All store listings ({displayedProducts.length})
                </button>
                {listingFilterKey && !groupByModel && (
                  <button type="button" onClick={() => setListingFilterKey(null)}>✕ Show every model</button>
                )}
              </div>
            )}
            {displayedProducts.length > 0 && groupByModel ? (
              <ModelGroupGrid
                products={displayedProducts}
                onCompare={setCompareProduct}
                onShowListings={(g) => { setListingFilterKey(g.key); setGroupByModel(false); }}
                query={executedQuery}
              />
            ) : displayedProducts.length > 0 ? (
              <div className="product-grid">
                {displayedProducts
                  .filter((product) => !listingFilterKey || (product.modelKey || `title:${(product.name || "").toLowerCase()}`) === listingFilterKey)
                  .map((product) => (
                  <ProductCard
                    key={product.id}
                    matchType={product.matchType}
                    name={product.name}
                    image={product.image}
                    price={product.price}
                    originalPrice={product.originalPrice}
                    discount={product.discount}
                    rating={product.rating}
                    delivery={product.delivery}
                    seller={product.seller}
                    badge={product.badge}
                    badgeType={product.badgeType}
                    url={product.url}
                    channel={product.channel}
                    brand={product.brand}
                    sourceName={product.sourceName}
                    onOpenOffersModal={setSelectedOffersProduct}
                    onCompareEverywhere={setCompareProduct}
                    onOpenBulkAutomation={
                      paymentAutomationStores.has(getAutomationStoreId(product.channel))
                        ? setBulkBotProduct
                        : undefined
                    }
                    onSelectProduct={(p) => {
                      setActiveProductPage(p);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                  />
                ))}
              </div>
            ) : (
              <div className="search-empty-state">
                <div className="empty-state-icon">📦</div>
                <h3>No {selectedPlatform} products found</h3>
                <p>
                  No products matched the current filters for {selectedPlatform}.
                </p>
                {hasActiveFilters && (
                  <button
                    type="button"
                    className="placeholder-action-btn"
                    onClick={handleResetFilters}
                  >
                    Clear Filters
                  </button>
                )}
              </div>
            )}
          </main>
        )}

        {/* Tab: Flipkart Store & Deals */}
        {(activeTab === "Flipkart" || activeTab === "Flipkart Deals") && (
          <main className="main-content store-view flipkart-view">
            <div className="store-banner flipkart-banner">
              <div className="store-banner-info">
                <div className="store-badge-row">
                  <span className="store-tag flipkart-tag">FLIPKART STORE</span>
                  <span className="store-assured-badge">⚡ Flipkart Assured</span>
                </div>
                <h2>
                  {activeTab === "Flipkart Deals"
                    ? "Flipkart Super Deals & Offers"
                    : "Flipkart Smartphone Collection"}
                </h2>
                <p>
                  Explore authentic gadgets with official Flipkart warranty, bank discounts, and rapid delivery.
                </p>
              </div>
              <div className="store-banner-stats">
                <div className="store-banner-stat-box">
                  <span className="banner-stat-number">
                    {allUnifiedProducts.filter((p) => p.channel === "flipkart").length}
                  </span>
                  <span className="banner-stat-label">Live Listings</span>
                </div>
                <div className="store-banner-stat-box">
                  <span className="banner-stat-number">37%</span>
                  <span className="banner-stat-label">Max Discount</span>
                </div>
              </div>
            </div>

            <div className="store-filter-bar">
              <button
                type="button"
                className={`filter-chip ${activeTab === "Flipkart" ? "active-chip" : ""}`}
                onClick={() => setActiveTab("Flipkart")}
              >
                All Flipkart Products
              </button>
              <button
                type="button"
                className={`filter-chip ${activeTab === "Flipkart Deals" ? "active-chip" : ""}`}
                onClick={() => setActiveTab("Flipkart Deals")}
              >
                ⚡ Super Deals & Discounts
              </button>
            </div>

            <div className="product-grid">
              {allUnifiedProducts.filter((p) => p.channel === "flipkart").map((product) => (
                <ProductCard
                  key={product.id}
                  matchType={product.matchType}
                  name={product.name}
                  image={product.image}
                  price={product.price}
                  originalPrice={product.originalPrice}
                  discount={product.discount}
                  rating={product.rating}
                  delivery={product.delivery}
                  seller={product.seller}
                  badge={product.badge}
                  badgeType={product.badgeType}
                  url={product.url}
                  channel={product.channel}
                  brand={product.brand}
                  sourceName={product.sourceName}
                  onOpenOffersModal={setSelectedOffersProduct}
                    onCompareEverywhere={setCompareProduct}
                  onOpenBulkAutomation={
                    paymentAutomationStores.has(getAutomationStoreId(product.channel))
                      ? setBulkBotProduct
                      : undefined
                  }
                  onSelectProduct={(p) => {
                    setActiveProductPage(p);
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                />
              ))}
            </div>
          </main>
        )}

        {/* Tab: Amazon Store & Deals */}
        {(activeTab === "Amazon" || activeTab === "Amazon Deals") && (
          <main className="main-content store-view amazon-view">
            <div className="store-banner amazon-banner">
              <div className="store-banner-info">
                <div className="store-badge-row">
                  <span className="store-tag amazon-tag">AMAZON STORE</span>
                  <span className="store-prime-badge">✓ prime delivery</span>
                </div>
                <h2>
                  {activeTab === "Amazon Deals"
                    ? "Amazon Lightning Deals"
                    : "Amazon Smartphone Collection"}
                </h2>
                <p>
                  Shop with Amazon Prime perks: Free One-Day delivery, hassle-free returns, and best seller rankings.
                </p>
              </div>
              <div className="store-banner-stats">
                <div className="store-banner-stat-box">
                  <span className="banner-stat-number">
                    {allUnifiedProducts.filter((p) => p.channel === "amazon").length}
                  </span>
                  <span className="banner-stat-label">Verified Items</span>
                </div>
                <div className="store-banner-stat-box">
                  <span className="banner-stat-number">1-Day</span>
                  <span className="banner-stat-label">Fast Shipping</span>
                </div>
              </div>
            </div>

            <div className="store-filter-bar">
              <button
                type="button"
                className={`filter-chip ${activeTab === "Amazon" ? "active-chip" : ""}`}
                onClick={() => setActiveTab("Amazon")}
              >
                All Amazon Products
              </button>
              <button
                type="button"
                className={`filter-chip ${activeTab === "Amazon Deals" ? "active-chip" : ""}`}
                onClick={() => setActiveTab("Amazon Deals")}
              >
                ⚡ Lightning Deals
              </button>
            </div>

            <div className="product-grid">
              {allUnifiedProducts.filter((p) => p.channel === "amazon").map((product) => (
                <ProductCard
                  key={product.id}
                  matchType={product.matchType}
                  name={product.name}
                  image={product.image}
                  price={product.price}
                  originalPrice={product.originalPrice}
                  discount={product.discount}
                  rating={product.rating}
                  delivery={product.delivery}
                  seller={product.seller}
                  badge={product.badge}
                  badgeType={product.badgeType}
                  url={product.url}
                  channel={product.channel}
                  brand={product.brand}
                  sourceName={product.sourceName}
                  onOpenOffersModal={setSelectedOffersProduct}
                    onCompareEverywhere={setCompareProduct}
                  onOpenBulkAutomation={
                    paymentAutomationStores.has(getAutomationStoreId(product.channel))
                      ? setBulkBotProduct
                      : undefined
                  }
                  onSelectProduct={(p) => {
                    setActiveProductPage(p);
                    window.scrollTo({ top: 0, behavior: "smooth" });
                  }}
                />
              ))}
            </div>
          </main>
        )}

        {/* Tab 2: Dashboard Placeholder */}
        {activeTab === "Dashboard" && (
          <main className="main-content placeholder-view">
            <div className="placeholder-header">
              <h2>Dashboard Overview</h2>
              <p>Welcome back to your Scalefox control panel.</p>
            </div>
            <div className="placeholder-stats-grid">
              <div className="placeholder-stat-card">
                <span className="stat-label">Total Catalog Products</span>
                <span className="stat-value">{allUnifiedProducts.length}</span>
                <span className="stat-sub">Across All Channels</span>
              </div>
              <div className="placeholder-stat-card">
                <span className="stat-label">Recent Searches Saved</span>
                <span className="stat-value">{searchHistory.length}</span>
                <span className="stat-sub">In search history</span>
              </div>
              <div className="placeholder-stat-card">
                <span className="stat-label">Connected Marketplaces</span>
                <span className="stat-value">{SCRAPERS_CONFIG.length}</span>
                <span className="stat-sub">
                  {/* was a hard-coded "2 · Flipkart & Amazon" and an undefined variable that blanked the page (8 Dec 2026) */}
                  {paymentAutomationStores.size
                    ? `searched live · ordering on ${paymentAutomationStores.size}`
                    : "searched live"}
                </span>
              </div>
            </div>
            <div className="placeholder-card">
              <div className="placeholder-icon-wrap">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#2874f0" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <rect x="3" y="3" width="7" height="9" rx="1" />
                  <rect x="14" y="3" width="7" height="5" rx="1" />
                  <rect x="14" y="12" width="7" height="9" rx="1" />
                  <rect x="3" y="16" width="7" height="5" rx="1" />
                </svg>
              </div>
              <h3>Shopping Console</h3>
              <p>Monitor products, compare prices between Flipkart and Amazon, and manage deals across your catalog.</p>
              <div style={{ display: "flex", gap: "10px", marginTop: "8px" }}>
                <button
                  type="button"
                  className="placeholder-action-btn"
                  onClick={() => setActiveTab("Flipkart")}
                >
                  View Flipkart
                </button>
                <button
                  type="button"
                  className="placeholder-action-btn"
                  style={{ backgroundColor: "#232f3e" }}
                  onClick={() => setActiveTab("Amazon")}
                >
                  View Amazon
                </button>
              </div>
            </div>
          </main>
        )}

        {/* Tab 3: Price Comparison Placeholder */}
        {activeTab === "Price Comparison" && (
          <main className="main-content placeholder-view">
            <div className="placeholder-header">
              <h2>Price Comparison</h2>
              <p>Compare the exact same model across all 10 stores: every storage, colour, bank offer and GST invoice.</p>
            </div>
            <div className="placeholder-card">
              <div className="placeholder-icon-wrap">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#2874f0" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <line x1="18" y1="20" x2="18" y2="10" />
                  <line x1="12" y1="20" x2="12" y2="4" />
                  <line x1="6" y1="20" x2="6" y2="14" />
                </svg>
              </div>
              <h3>Compare on all stores</h3>
              <p>Search a product, then press "Compare on all stores" on its card. Prices are read live from Amazon, Flipkart,
                Croma, JioMart, Reliance Digital, Samsung, Apple, vivo, OPPO and Mi; bank offers and GST load for the five
                ordering stores. The lowest price is marked.</p>
              <button
                type="button"
                className="placeholder-action-btn"
                onClick={() => setActiveTab("All Products")}
              >
                Go to All Products
              </button>
            </div>
          </main>
        )}

        {/* Tab 4: Verified Marketplace Sellers Directory */}
        {activeTab === "Sellers" && (
          <main className="main-content sellers-directory-view">
            <div className="placeholder-header">
              <h2>Marketplace Sellers Directory</h2>
              <p>Explore verified sellers discovered by live JioMart, Reliance Digital, Flipkart, Amazon, and Croma scrapers.</p>
            </div>
            
            <div className="sellers-grid">
              {(() => {
                const sellerMap = {};
                allUnifiedProducts.forEach((p) => {
                  const s = p.seller || "Official Store";
                  if (!sellerMap[s]) {
                    sellerMap[s] = {
                      name: s,
                      channel: p.channel || "amazon",
                      sourceName: p.sourceName || p.brand,
                      count: 0,
                      minPrice: p.priceNum || 0,
                      maxPrice: p.priceNum || 0,
                      isFBA: s.includes("(FBA)") || s.toLowerCase().includes("fba"),
                      isFAssured: s.includes("(F-Assured)") || s.toLowerCase().includes("f-assured"),
                      sampleProducts: [],
                    };
                  }
                  sellerMap[s].count += 1;
                  if (p.priceNum > 0) {
                    if (sellerMap[s].minPrice === 0 || p.priceNum < sellerMap[s].minPrice) {
                      sellerMap[s].minPrice = p.priceNum;
                    }
                    if (p.priceNum > sellerMap[s].maxPrice) {
                      sellerMap[s].maxPrice = p.priceNum;
                    }
                  }
                  if (sellerMap[s].sampleProducts.length < 3) {
                    sellerMap[s].sampleProducts.push(p);
                  }
                });

                const sellersList = Object.values(sellerMap).sort((a, b) => b.count - a.count);

                return (
                  <div className="sellers-cards-container">
                    {sellersList.map((sellerItem) => (
                      <div key={sellerItem.name} className="seller-profile-card">
                        <div className="seller-card-top">
                          <div className="seller-avatar">
                            {sellerItem.name.slice(0, 2).toUpperCase()}
                          </div>
                          <div className="seller-meta-info">
                            <h3 className="seller-title" title={sellerItem.name}>
                              {sellerItem.name}
                            </h3>
                            <div className="seller-badges-row">
                              <span className={`channel-pill channel-${sellerItem.channel}`}>
                                {sellerItem.sourceName}
                              </span>
                              {sellerItem.isFBA && (
                                <span className="seller-fba-pill">Fulfilled by Amazon</span>
                              )}
                              {sellerItem.isFAssured && (
                                <span className="seller-fassured-pill">Flipkart Assured</span>
                              )}
                            </div>
                          </div>
                        </div>

                        <div className="seller-stats-strip">
                          <div className="seller-stat-box">
                            <span className="stat-label">Listed Handsets</span>
                            <span className="stat-val">{sellerItem.count} items</span>
                          </div>
                          {sellerItem.minPrice > 0 && (
                            <div className="seller-stat-box">
                              <span className="stat-label">Price Range</span>
                              <span className="stat-val">
                                ₹{sellerItem.minPrice.toLocaleString("en-IN")}
                                {sellerItem.maxPrice > sellerItem.minPrice ? ` - ₹${sellerItem.maxPrice.toLocaleString("en-IN")}` : ""}
                              </span>
                            </div>
                          )}
                        </div>

                        <div className="seller-sample-thumbs">
                          {sellerItem.sampleProducts.map((sp) => (
                            <img
                              key={sp.id}
                              src={sp.image}
                              alt={sp.name}
                              className="seller-sample-thumb"
                              title={sp.name}
                              onError={(e) => { e.target.style.display = "none"; }}
                            />
                          ))}
                        </div>

                        <button
                          type="button"
                          className="seller-filter-btn"
                          onClick={() => {
                            setSearchQuery(sellerItem.name.replace(/\(FBA\)/gi, "").trim());
                            setActiveTab("All Products");
                          }}
                        >
                          View Seller Products →
                        </button>
                      </div>
                    ))}
                  </div>
                );
              })()}
            </div>
          </main>
        )}

        {activeTab === "Wishlist" && (
          <WishlistPage onExploreProducts={() => setActiveTab("All Products")} />
        )}

        {activeTab === "Setup" && <SetupPage onDone={() => setActiveTab("Dashboard")} />}
        {activeTab === "Admin" && me?.role === "admin" && <AdminPage />}
        {activeTab === "Orders" && <OrdersPage />}

        {activeTab === "Store Health" && <StoreHealthPage />}

        {/* Tab 6: Settings Placeholder */}
        {activeTab === "Settings" && (
          <main className="main-content placeholder-view">
            <div className="placeholder-header">
              <h2>Settings & Preferences</h2>
              <p>How Scalefox reads stores and places orders.</p>
            </div>
            <div className="placeholder-card">
              <div className="placeholder-icon-wrap">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#2874f0" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="12" cy="12" r="3" />
                  <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
                </svg>
              </div>
              <h3>Store connections</h3>
              {/* was "Flipkart Catalog API / Amazon MWS: Connected", which the app never used (8 Dec 2026) */}
              <p>Prices and offers are read live from each store's own pages (no store offers a public ordering API for this).
                Orders run in the signed-in store accounts on this computer and stop for your approval before paying.
                Delivery: [client locality]. Currency: INR (₹).</p>
              <button
                type="button"
                className="placeholder-action-btn"
                onClick={() => setActiveTab("Store Health")}
              >
                See live store status
              </button>
            </div>
            <SetupStatusCard />
          </main>
        )}
          </>
        )}
      </div>

      {/* Bank Offers & Cross-Platform Price Comparison Modal */}
      {selectedOffersProduct && (
        <BankOffersAndComparisonModal
          product={selectedOffersProduct}
          allProducts={allUnifiedProducts}
          onClose={() => setSelectedOffersProduct(null)}
          onOrder={(p) => {
            setSelectedOffersProduct(null);
            setBulkBotProduct(p);
          }}
        />
      )}
      {compareProduct && (
        <CompareEverywhere
          product={compareProduct}
          onClose={() => setCompareProduct(null)}
          onOrder={(p) => {
            setCompareProduct(null);
            setBulkBotProduct(p);
          }}
        />
      )}
      {bulkBotProduct && (
        <SamsungBulkBotModal
          product={bulkBotProduct}
          onClose={() => setBulkBotProduct(null)}
        />
      )}
    </div>
  );
}

export default App;