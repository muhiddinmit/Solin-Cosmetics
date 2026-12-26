/**
 * Solin Cosmetics — Product Catalog Controller (Vanilla ES6+)
 * Synchronizes all 10 database filters, live search, 6 sort modes, and pagination
 * bidirectionally with URL query parameters and PostgreSQL backend queries.
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { renderPagination } from "../components/pagination.js";
import { createProductCardElement } from "../components/product-card.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { debounce, escapeHtml, observeReveals } from "../core/dom.js";
import { formatKrw } from "../core/formatters.js";
import { store } from "../core/store.js";

const DEFAULT_STATE = {
  q: "",
  category: "",
  subcategory: [],
  brand: [],
  min_price: "",
  max_price: "",
  min_rating: "",
  in_stock: false,
  on_sale: false,
  skin_type: [],
  hair_type: [],
  ingredient: [],
  benefit: [],
  sort: "best_selling",
  page: 1,
};

let filterState = structuredClone(DEFAULT_STATE);
let metadata = {
  categories: [],
  brands: [],
  ingredients: [],
  benefits: [],
  skin_types: [],
  hair_types: [],
};
let activeFetchController = 0;

function parseCsvParam(params, key) {
  const raw = params.get(key) || "";
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function readStateFromUrl() {
  const params = new URLSearchParams(window.location.search);
  filterState = {
    q: (params.get("q") || "").trim(),
    category: (params.get("category") || "").trim(),
    subcategory: parseCsvParam(params, "subcategory"),
    brand: parseCsvParam(params, "brand"),
    min_price: (params.get("min_price") || "").trim(),
    max_price: (params.get("max_price") || "").trim(),
    min_rating: (params.get("min_rating") || "").trim(),
    in_stock: ["1", "true", "yes"].includes((params.get("in_stock") || "").toLowerCase()),
    on_sale: ["1", "true", "yes"].includes((params.get("on_sale") || "").toLowerCase()),
    skin_type: parseCsvParam(params, "skin_type").map((s) => s.toUpperCase()),
    hair_type: parseCsvParam(params, "hair_type").map((s) => s.toUpperCase()),
    ingredient: parseCsvParam(params, "ingredient"),
    benefit: parseCsvParam(params, "benefit"),
    sort: (params.get("sort") || "best_selling").trim(),
    page: Math.max(1, parseInt(params.get("page") || "1", 10) || 1),
  };
}

function buildQueryParams({ includePage = true } = {}) {
  const p = new URLSearchParams();
  if (filterState.q) p.set("q", filterState.q);
  if (filterState.category) p.set("category", filterState.category);
  if (filterState.subcategory.length) p.set("subcategory", filterState.subcategory.join(","));
  if (filterState.brand.length) p.set("brand", filterState.brand.join(","));
  if (filterState.min_price) p.set("min_price", filterState.min_price);
  if (filterState.max_price) p.set("max_price", filterState.max_price);
  if (filterState.min_rating) p.set("min_rating", filterState.min_rating);
  if (filterState.in_stock) p.set("in_stock", "true");
  if (filterState.on_sale) p.set("on_sale", "true");
  if (filterState.skin_type.length) p.set("skin_type", filterState.skin_type.join(","));
  if (filterState.hair_type.length) p.set("hair_type", filterState.hair_type.join(","));
  if (filterState.ingredient.length) p.set("ingredient", filterState.ingredient.join(","));
  if (filterState.benefit.length) p.set("benefit", filterState.benefit.join(","));
  if (filterState.sort && filterState.sort !== "best_selling") p.set("sort", filterState.sort);
  if (includePage && filterState.page > 1) p.set("page", String(filterState.page));
  return p;
}

function syncUrlWithState(replace = false) {
  const qs = buildQueryParams({ includePage: true }).toString();
  const nextUrl = `${window.location.pathname}${qs ? `?${qs}` : ""}`;
  if (replace) {
    window.history.replaceState(null, "", nextUrl);
  } else {
    window.history.pushState(null, "", nextUrl);
  }
}

function toggleArrayItem(arr, val) {
  return arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val];
}

function renderCategoryHeaderAndPills() {
  const pillsEl = document.getElementById("catalog-category-pills");
  const titleEl = document.getElementById("catalog-page-title");
  const descEl = document.getElementById("catalog-page-desc");
  const crumbsEl = document.getElementById("catalog-breadcrumbs");

  const activeCat = metadata.categories.find((c) => c.slug === filterState.category);

  if (pillsEl) {
    const allActive = !filterState.category;
    let html = `
      <button type="button" class="cat-pill${allActive ? " is-active" : ""}" data-cat-pill="">
        All Collections
      </button>
    `;
    html += metadata.categories
      .map(
        (cat) => `
        <button
          type="button"
          class="cat-pill${filterState.category === cat.slug ? " is-active" : ""}"
          data-cat-pill="${escapeHtml(cat.slug)}"
        >
          <span>${escapeHtml(cat.name)}</span>
          <span style="opacity:0.65;">(${Number(cat.product_count || 0)})</span>
        </button>
      `
      )
      .join("");
    pillsEl.innerHTML = html;
  }

  if (titleEl && descEl && crumbsEl) {
    if (activeCat) {
      titleEl.textContent = activeCat.name;
      descEl.textContent =
        activeCat.description ||
        `Explore authentic Korean ${activeCat.name.toLowerCase()} formulations.`;
      crumbsEl.innerHTML = `
        <a href="/index.html">Home</a>
        <span aria-hidden="true">/</span>
        <a href="/catalog.html">Collections</a>
        <span aria-hidden="true">/</span>
        <span>${escapeHtml(activeCat.name)}</span>
      `;
    } else if (filterState.on_sale) {
      titleEl.textContent = "Special Offers";
      descEl.textContent = "Privileged savings on dermatologist-formulated skincare, makeup, hair rituals, and marine collagen.";
      crumbsEl.innerHTML = `
        <a href="/index.html">Home</a>
        <span aria-hidden="true">/</span>
        <span>Special Offers</span>
      `;
    } else if (filterState.q) {
      titleEl.textContent = `Search: “${filterState.q}”`;
      descEl.textContent = "Database search results across product names, brands, categories, and INCI ingredients.";
      crumbsEl.innerHTML = `
        <a href="/index.html">Home</a>
        <span aria-hidden="true">/</span>
        <a href="/catalog.html">Collections</a>
        <span aria-hidden="true">/</span>
        <span>Search</span>
      `;
    } else {
      titleEl.textContent = "All Formulations";
      descEl.textContent =
        "Dermatologist-vetted skincare, breathable color artistry, scalp-to-strand rituals, and bio-available marine collagen.";
      crumbsEl.innerHTML = `
        <a href="/index.html">Home</a>
        <span aria-hidden="true">/</span>
        <span>Collections</span>
      `;
    }
  }
}

function renderSidebarFacets() {
  // Subcategories scoped to active main category (or all subcategories if no main category chosen)
  const subHost = document.getElementById("filter-subcategories-list");
  if (subHost) {
    const activeCat = metadata.categories.find((c) => c.slug === filterState.category);
    const subList = activeCat
      ? activeCat.subcategories || []
      : metadata.categories.flatMap((c) => c.subcategories || []);

    subHost.innerHTML = subList
      .map(
        (sub) => `
        <label class="filter-check">
          <span class="filter-check__left">
            <input
              type="checkbox"
              data-filter-type="subcategory"
              value="${escapeHtml(sub.slug)}"
              ${filterState.subcategory.includes(sub.slug) ? "checked" : ""}
            />
            <span>${escapeHtml(sub.name)}</span>
          </span>
          <span class="filter-check__count">${Number(sub.product_count || 0)}</span>
        </label>
      `
      )
      .join("");
  }

  // Brands
  const brandHost = document.getElementById("filter-brands-list");
  if (brandHost) {
    brandHost.innerHTML = metadata.brands
      .map(
        (b) => `
        <label class="filter-check">
          <span class="filter-check__left">
            <input
              type="checkbox"
              data-filter-type="brand"
              value="${escapeHtml(b.slug)}"
              ${filterState.brand.includes(b.slug) ? "checked" : ""}
            />
            <span>${escapeHtml(b.name)}</span>
          </span>
          <span class="filter-check__count">${Number(b.product_count || 0)}</span>
        </label>
      `
      )
      .join("");
  }

  // Skin types
  const skinHost = document.getElementById("filter-skin-types");
  if (skinHost) {
    skinHost.innerHTML = metadata.skin_types
      .map(
        (st) => `
        <button
          type="button"
          class="filter-tag-btn${filterState.skin_type.includes(st.code) ? " is-selected" : ""}"
          data-filter-chip="skin_type"
          data-value="${escapeHtml(st.code)}"
        >
          ${escapeHtml(st.label)}
        </button>
      `
      )
      .join("");
  }

  // Hair types
  const hairHost = document.getElementById("filter-hair-types");
  if (hairHost) {
    hairHost.innerHTML = metadata.hair_types
      .map(
        (ht) => `
        <button
          type="button"
          class="filter-tag-btn${filterState.hair_type.includes(ht.code) ? " is-selected" : ""}"
          data-filter-chip="hair_type"
          data-value="${escapeHtml(ht.code)}"
        >
          ${escapeHtml(ht.label)}
        </button>
      `
      )
      .join("");
  }

  // Ingredients
  const ingHost = document.getElementById("filter-ingredients-list");
  if (ingHost) {
    ingHost.innerHTML = metadata.ingredients
      .map(
        (ing) => `
        <label class="filter-check">
          <span class="filter-check__left">
            <input
              type="checkbox"
              data-filter-type="ingredient"
              value="${escapeHtml(ing.slug)}"
              ${filterState.ingredient.includes(ing.slug) ? "checked" : ""}
            />
            <span>${escapeHtml(ing.name)}</span>
          </span>
          <span class="filter-check__count">${Number(ing.product_count || 0)}</span>
        </label>
      `
      )
      .join("");
  }

  // Benefits
  const benHost = document.getElementById("filter-benefits-list");
  if (benHost) {
    benHost.innerHTML = metadata.benefits
      .map(
        (bf) => `
        <label class="filter-check">
          <span class="filter-check__left">
            <input
              type="checkbox"
              data-filter-type="benefit"
              value="${escapeHtml(bf.slug)}"
              ${filterState.benefit.includes(bf.slug) ? "checked" : ""}
            />
            <span>${escapeHtml(bf.name)}</span>
          </span>
          <span class="filter-check__count">${Number(bf.product_count || 0)}</span>
        </label>
      `
      )
      .join("");
  }

  // Sync simple inputs
  const inStockEl = document.getElementById("filter-in-stock");
  if (inStockEl) inStockEl.checked = filterState.in_stock;

  const onSaleEl = document.getElementById("filter-on-sale");
  if (onSaleEl) onSaleEl.checked = filterState.on_sale;

  const minPriceEl = document.getElementById("filter-min-price");
  const maxPriceEl = document.getElementById("filter-max-price");
  if (minPriceEl) minPriceEl.value = filterState.min_price;
  if (maxPriceEl) maxPriceEl.value = filterState.max_price;

  const ratingRadios = document.querySelectorAll('input[name="min_rating"]');
  ratingRadios.forEach((r) => {
    r.checked = r.value === filterState.min_rating;
  });

  const searchInput = document.getElementById("catalog-live-search-input");
  if (searchInput && document.activeElement !== searchInput) {
    searchInput.value = filterState.q;
  }

  const sortSelect = document.getElementById("catalog-sort-select");
  if (sortSelect) {
    sortSelect.value = filterState.sort || "best_selling";
  }
}

function renderActiveFilterChips() {
  const host = document.getElementById("active-filter-chips");
  const mobileCountEl = document.getElementById("mobile-filter-count");
  if (!host) return;

  const chips = [];
  const pushChip = (label, removeFn) => chips.push({ label, removeFn });

  if (filterState.q) {
    pushChip(`Search: “${filterState.q}”`, () => {
      filterState.q = "";
      const inp = document.getElementById("catalog-live-search-input");
      if (inp) inp.value = "";
    });
  }
  if (filterState.category) {
    const c = metadata.categories.find((x) => x.slug === filterState.category);
    pushChip(`Category: ${c ? c.name : filterState.category}`, () => {
      filterState.category = "";
    });
  }
  filterState.subcategory.forEach((slug) => {
    pushChip(`Subcategory: ${slug}`, () => {
      filterState.subcategory = filterState.subcategory.filter((s) => s !== slug);
    });
  });
  filterState.brand.forEach((slug) => {
    const b = metadata.brands.find((x) => x.slug === slug);
    pushChip(`Brand: ${b ? b.name : slug}`, () => {
      filterState.brand = filterState.brand.filter((s) => s !== slug);
    });
  });
  if (filterState.min_price || filterState.max_price) {
    const minTxt = filterState.min_price ? formatKrw(filterState.min_price) : "₩0";
    const maxTxt = filterState.max_price ? formatKrw(filterState.max_price) : "Any";
    pushChip(`Price: ${minTxt} – ${maxTxt}`, () => {
      filterState.min_price = "";
      filterState.max_price = "";
    });
  }
  if (filterState.min_rating) {
    pushChip(`${filterState.min_rating}★ & Up`, () => {
      filterState.min_rating = "";
    });
  }
  if (filterState.in_stock) {
    pushChip("In Stock Only", () => {
      filterState.in_stock = false;
    });
  }
  if (filterState.on_sale) {
    pushChip("Special Offers", () => {
      filterState.on_sale = false;
    });
  }
  filterState.skin_type.forEach((code) => {
    const st = metadata.skin_types.find((x) => x.code === code);
    pushChip(`Skin: ${st ? st.label : code}`, () => {
      filterState.skin_type = filterState.skin_type.filter((c) => c !== code);
    });
  });
  filterState.hair_type.forEach((code) => {
    const ht = metadata.hair_types.find((x) => x.code === code);
    pushChip(`Hair: ${ht ? ht.label : code}`, () => {
      filterState.hair_type = filterState.hair_type.filter((c) => c !== code);
    });
  });
  filterState.ingredient.forEach((slug) => {
    const ing = metadata.ingredients.find((x) => x.slug === slug);
    pushChip(`Ingredient: ${ing ? ing.name : slug}`, () => {
      filterState.ingredient = filterState.ingredient.filter((s) => s !== slug);
    });
  });
  filterState.benefit.forEach((slug) => {
    const bf = metadata.benefits.find((x) => x.slug === slug);
    pushChip(`Benefit: ${bf ? bf.name : slug}`, () => {
      filterState.benefit = filterState.benefit.filter((s) => s !== slug);
    });
  });

  if (mobileCountEl) {
    mobileCountEl.textContent = chips.length ? `(${chips.length})` : "";
  }

  if (!chips.length) {
    host.hidden = true;
    host.innerHTML = "";
    return;
  }

  host.hidden = false;
  host.innerHTML = "";
  chips.forEach((chip) => {
    const span = document.createElement("span");
    span.className = "active-chip";
    const text = document.createElement("span");
    text.textContent = chip.label;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("aria-label", `Remove ${chip.label} filter`);
    btn.textContent = "✕";
    btn.addEventListener("click", () => {
      chip.removeFn();
      filterState.page = 1;
      applyFiltersAndReload();
    });
    span.append(text, btn);
    host.appendChild(span);
  });
}

async function fetchAndRenderProducts() {
  const fetchId = ++activeFetchController;
  const grid = document.getElementById("catalog-products-grid");
  const countEl = document.getElementById("catalog-results-count");
  const paginationEl = document.getElementById("catalog-pagination");
  if (!grid) return;

  grid.style.opacity = "0.55";
  const apiParams = buildQueryParams({ includePage: true });
  apiParams.set("sort", filterState.sort || "best_selling");

  try {
    const data = await apiRequest(`/catalog/products/?${apiParams.toString()}`);
    if (fetchId !== activeFetchController) return;

    grid.style.opacity = "1";
    grid.innerHTML = "";

    const results = data.results || [];
    const total = Number(data.count || 0);
    if (countEl) {
      countEl.textContent = `${total} ${total === 1 ? "Formulation" : "Formulations"}`;
    }

    if (!results.length) {
      grid.innerHTML = `
        <div class="catalog-empty-state">
          <h3 class="catalog-empty-state__title">No Matching Formulations Found</h3>
          <p class="section-subtitle" style="margin-inline:auto;">
            Try broadening your selected skin/hair filters, clearing price limits, or consulting our AI Beauty Advisor.
          </p>
          <div style="margin-top:1.5rem;display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;">
            <button type="button" class="btn btn-primary btn-sm" id="empty-clear-filters-btn">Reset All Filters</button>
            <a href="/ai-assistant.html" class="btn btn-outline btn-sm">✦ Ask AI Beauty Advisor</a>
          </div>
        </div>
      `;
      grid.querySelector("#empty-clear-filters-btn")?.addEventListener("click", resetAllFilters);
      if (paginationEl) paginationEl.hidden = true;
      return;
    }

    const frag = document.createDocumentFragment();
    results.forEach((product) => frag.appendChild(createProductCardElement(product)));
    grid.appendChild(frag);
    observeReveals(grid);

    renderPagination(paginationEl, {
      currentPage: Number(data.current_page || filterState.page),
      totalPages: Number(data.total_pages || 1),
      onPageChange: (nextPage) => {
        filterState.page = nextPage;
        syncUrlWithState();
        fetchAndRenderProducts();
        window.scrollTo({ top: 180, behavior: "smooth" });
      },
    });
  } catch (err) {
    grid.style.opacity = "1";
    showToast(err.message || "Could not load catalog formulations.", "error");
  }
}

function applyFiltersAndReload({ replaceUrl = false } = {}) {
  renderCategoryHeaderAndPills();
  renderSidebarFacets();
  renderActiveFilterChips();
  syncUrlWithState(replaceUrl);
  fetchAndRenderProducts();
}

function resetAllFilters() {
  filterState = structuredClone(DEFAULT_STATE);
  applyFiltersAndReload();
}

function bindCatalogEvents() {
  // Main category pills
  document.getElementById("catalog-category-pills")?.addEventListener("click", (e) => {
    const pill = e.target.closest("[data-cat-pill]");
    if (!pill) return;
    filterState.category = pill.getAttribute("data-cat-pill") || "";
    filterState.subcategory = [];
    filterState.page = 1;
    applyFiltersAndReload();
  });

  // Sidebar delegated checkboxes, radios, and tag chips
  const sidebar = document.getElementById("catalog-filter-sidebar");
  sidebar?.addEventListener("change", (e) => {
    const target = e.target;
    const fType = target.getAttribute("data-filter-type");
    if (fType && Array.isArray(filterState[fType])) {
      filterState[fType] = toggleArrayItem(filterState[fType], target.value);
      filterState.page = 1;
      applyFiltersAndReload();
      return;
    }
    if (target.id === "filter-in-stock") {
      filterState.in_stock = target.checked;
      filterState.page = 1;
      applyFiltersAndReload();
    } else if (target.id === "filter-on-sale") {
      filterState.on_sale = target.checked;
      filterState.page = 1;
      applyFiltersAndReload();
    } else if (target.name === "min_rating") {
      filterState.min_rating = target.value;
      filterState.page = 1;
      applyFiltersAndReload();
    }
  });

  sidebar?.addEventListener("click", (e) => {
    const chipBtn = e.target.closest("[data-filter-chip]");
    if (chipBtn) {
      const group = chipBtn.getAttribute("data-filter-chip");
      const val = chipBtn.getAttribute("data-value");
      filterState[group] = toggleArrayItem(filterState[group], val);
      filterState.page = 1;
      applyFiltersAndReload();
      return;
    }

    const presetBtn = e.target.closest("[data-price-preset]");
    if (presetBtn) {
      const [minP, maxP] = (presetBtn.getAttribute("data-price-preset") || "-").split("-");
      filterState.min_price = minP || "";
      filterState.max_price = maxP || "";
      filterState.page = 1;
      applyFiltersAndReload();
    }
  });

  document.getElementById("apply-price-btn")?.addEventListener("click", () => {
    const minEl = document.getElementById("filter-min-price");
    const maxEl = document.getElementById("filter-max-price");
    filterState.min_price = (minEl?.value || "").trim();
    filterState.max_price = (maxEl?.value || "").trim();
    filterState.page = 1;
    applyFiltersAndReload();
  });

  document.getElementById("reset-all-filters-btn")?.addEventListener("click", resetAllFilters);

  // Live catalog search input
  const debouncedSearch = debounce((val) => {
    filterState.q = val.trim();
    filterState.page = 1;
    applyFiltersAndReload();
  }, 300);

  document
    .getElementById("catalog-live-search-input")
    ?.addEventListener("input", (e) => debouncedSearch(e.target.value));

  // Sorting select
  document.getElementById("catalog-sort-select")?.addEventListener("change", (e) => {
    filterState.sort = e.target.value;
    filterState.page = 1;
    applyFiltersAndReload();
  });

  // Mobile Filter Drawer
  const openBtn = document.getElementById("open-filter-drawer-btn");
  const closeBtn = document.getElementById("close-filter-drawer-btn");
  const backdrop = document.getElementById("filter-drawer-backdrop");

  const setFilterDrawer = (open) => {
    sidebar?.classList.toggle("is-open", open);
    backdrop?.classList.toggle("is-open", open);
    document.body.style.overflow = open ? "hidden" : "";
  };
  openBtn?.addEventListener("click", () => setFilterDrawer(true));
  closeBtn?.addEventListener("click", () => setFilterDrawer(false));
  backdrop?.addEventListener("click", () => setFilterDrawer(false));

  // Browser back/forward navigation support
  window.addEventListener("popstate", () => {
    readStateFromUrl();
    renderCategoryHeaderAndPills();
    renderSidebarFacets();
    renderActiveFilterChips();
    fetchAndRenderProducts();
  });
}

async function initCatalogPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  readStateFromUrl();
  bindCatalogEvents();

  const [, metaRes] = await Promise.allSettled([
    store.bootstrap(),
    apiRequest("/catalog/filters-metadata/"),
  ]);

  if (metaRes.status === "fulfilled" && metaRes.value) {
    metadata = { ...metadata, ...metaRes.value };
    if (metaRes.value.categories?.length) {
      store.setCategories(metaRes.value.categories);
    }
  }

  renderCategoryHeaderAndPills();
  renderSidebarFacets();
  renderActiveFilterChips();
  await fetchAndRenderProducts();
}

document.addEventListener("DOMContentLoaded", initCatalogPage);
