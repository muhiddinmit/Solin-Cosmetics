/**
 * Global Storefront Header, Mega-Menu, Debounced Live Search, and Mobile Navigation Drawer.
 */
import { apiRequest } from "../core/api-client.js";
import { debounce, escapeHtml, safeUrl } from "../core/dom.js";
import { formatInlinePrice } from "../core/formatters.js";
import { store } from "../core/store.js";
import { refreshRenderedPriceBlocks } from "./product-card.js";

function buildMegaMenuHtml(categories) {
  if (!categories.length) {
    return `<p style="font-size:0.85rem;color:var(--color-ink-muted);">Loading collections…</p>`;
  }
  return `
    <div class="mega-menu__grid">
      ${categories
        .slice(0, 5)
        .map(
          (cat) => `
          <div>
            <a class="mega-menu__cat-title" href="/catalog.html?category=${encodeURIComponent(cat.slug)}">
              ${escapeHtml(cat.name)}
            </a>
            <ul class="mega-menu__sublist">
              ${(cat.subcategories || [])
                .map(
                  (sub) => `
                  <li>
                    <a class="mega-menu__sublink" href="/catalog.html?category=${encodeURIComponent(cat.slug)}&subcategory=${encodeURIComponent(sub.slug)}">
                      ${escapeHtml(sub.name)}
                    </a>
                  </li>
                `
                )
                .join("")}
            </ul>
          </div>
        `
        )
        .join("")}
    </div>
  `;
}

function buildMobileCategoriesHtml(categories) {
  return categories
    .map(
      (cat, idx) => `
      <div>
        <div class="mobile-nav-list__link">
          <a href="/catalog.html?category=${encodeURIComponent(cat.slug)}" style="flex:1;">
            ${escapeHtml(cat.name)}
          </a>
          ${
            cat.subcategories?.length
              ? `<button type="button" class="icon-btn" data-mobile-cat-toggle="mcat-${idx}" aria-expanded="false" aria-label="Expand ${escapeHtml(cat.name)}">+</button>`
              : ""
          }
        </div>
        ${
          cat.subcategories?.length
            ? `<div id="mcat-${idx}" class="mobile-cat-sublist" hidden>
                ${cat.subcategories
                  .map(
                    (sub) =>
                      `<a href="/catalog.html?category=${encodeURIComponent(cat.slug)}&subcategory=${encodeURIComponent(sub.slug)}">${escapeHtml(sub.name)}</a>`
                  )
                  .join("")}
              </div>`
            : ""
        }
      </div>
    `
    )
    .join("");
}

export function mountGlobalHeader(mountSelector = "#site-header-root") {
  const host = document.querySelector(mountSelector);
  if (!host) return;

  const currentPath = window.location.pathname;

  host.innerHTML = `
    <div class="topbar">
      <div class="container topbar__inner">
        <p class="topbar__message" id="topbar-shipping-msg">
          Complimentary Express Shipping on orders over <strong>₩50,000</strong>
        </p>
        <div class="topbar__actions">
          <a href="/admin/index.html" class="currency-pill" id="topbar-admin-link" hidden>
            Admin Studio
          </a>
          <a href="/ai-assistant.html" class="topbar__hide-mobile" style="color:var(--color-gold);font-weight:600;">
            ✦ AI Beauty Concierge
          </a>
          <button
            type="button"
            class="currency-pill"
            id="currency-mode-toggle"
            title="Toggle approximate Uzbek So'm (~ so'm) dual price display"
          >
            KRW • ~so'm
          </button>
        </div>
      </div>
    </div>

    <header class="site-header" id="main-site-header">
      <div class="container site-header__inner">
        <button
          type="button"
          class="icon-btn mobile-menu-toggle"
          id="mobile-menu-open-btn"
          aria-label="Open navigation menu"
          aria-expanded="false"
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
            <line x1="3" y1="6" x2="21" y2="6"></line>
            <line x1="3" y1="12" x2="17" y2="12"></line>
            <line x1="3" y1="18" x2="21" y2="18"></line>
          </svg>
        </button>

        <a href="/index.html" class="brand-logo" aria-label="Solin Cosmetics Home">
          <span class="brand-logo__wordmark">SOLIN</span>
          <span class="brand-logo__sub">SEOUL • ATELIER</span>
        </a>

        <nav class="primary-nav" aria-label="Primary Navigation">
          <div class="primary-nav__item">
            <a href="/index.html" class="primary-nav__link${currentPath === "/" || currentPath.endsWith("/index.html") ? " is-active" : ""}">Home</a>
          </div>
          <div class="primary-nav__item primary-nav__item--has-mega">
            <a href="/catalog.html" class="primary-nav__link${currentPath.includes("catalog") ? " is-active" : ""}">
              Collections
              <span aria-hidden="true" style="font-size:0.7rem;">▾</span>
            </a>
            <div class="mega-menu" id="desktop-mega-menu" role="region" aria-label="Product Categories"></div>
          </div>
          <div class="primary-nav__item">
            <a href="/ai-assistant.html" class="primary-nav__link primary-nav__link--ai" id="nav-ai-link">✦ AI Advisor</a>
          </div>
          <div class="primary-nav__item">
            <a href="/reviews.html" class="primary-nav__link${currentPath.includes("reviews") ? " is-active" : ""}">Reviews</a>
          </div>
          <div class="primary-nav__item">
            <a href="/about.html" class="primary-nav__link${currentPath.includes("about") ? " is-active" : ""}">Our Maison</a>
          </div>
          <div class="primary-nav__item">
            <a href="/contact.html" class="primary-nav__link${currentPath.includes("contact") ? " is-active" : ""}">Contact</a>
          </div>
        </nav>

        <div class="header-actions">
          <button
            type="button"
            class="icon-btn"
            id="header-search-toggle"
            aria-label="Search products, brands, and ingredients"
            aria-expanded="false"
          >
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <circle cx="11" cy="11" r="7.5"></circle>
              <line x1="20.5" y1="20.5" x2="16.4" y2="16.4"></line>
            </svg>
          </button>

          <a href="/wishlist.html" class="icon-btn" aria-label="Wishlist">
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"></path>
            </svg>
            <span class="icon-btn__badge" id="header-wishlist-badge" hidden>0</span>
          </a>

          <a href="/login.html" class="icon-btn" id="header-account-link" aria-label="Account">
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path>
              <circle cx="12" cy="7" r="4"></circle>
            </svg>
          </a>

          <a href="/cart.html" class="icon-btn" aria-label="Shopping Bag">
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"></path>
              <line x1="3" y1="6" x2="21" y2="6"></line>
              <path d="M16 10a4 4 0 0 1-8 0"></path>
            </svg>
            <span class="icon-btn__badge" id="header-cart-badge" hidden>0</span>
          </a>
        </div>
      </div>

      <div class="search-bar-panel" id="header-search-panel">
        <div class="container search-bar__inner">
          <form class="search-bar__form" id="header-search-form" action="/catalog.html" method="get">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
              <circle cx="11" cy="11" r="7.5"></circle>
              <line x1="20.5" y1="20.5" x2="16.4" y2="16.4"></line>
            </svg>
            <input
              type="search"
              name="q"
              id="header-search-input"
              class="search-bar__input"
              placeholder="Search serums, Centella, cushions, marine collagen, or brands…"
              autocomplete="off"
            />
            <button type="submit" class="btn btn-primary btn-sm">Search</button>
          </form>
          <div class="search-suggestions" id="header-search-suggestions" hidden></div>
        </div>
      </div>
    </header>

    <div class="mobile-drawer-backdrop" id="mobile-drawer-backdrop"></div>
    <aside class="mobile-drawer" id="mobile-nav-drawer" aria-label="Mobile Navigation" aria-hidden="true">
      <div class="mobile-drawer__header">
        <span class="brand-logo__wordmark" style="font-size:1.35rem;">SOLIN</span>
        <button type="button" class="icon-btn" id="mobile-menu-close-btn" aria-label="Close navigation menu">✕</button>
      </div>
      <div class="mobile-drawer__body">
        <form class="search-bar__form" action="/catalog.html" method="get">
          <input
            type="search"
            name="q"
            class="search-bar__input"
            placeholder="Search formulations…"
          />
          <button type="submit" class="btn btn-primary btn-sm">Go</button>
        </form>

        <nav aria-label="Mobile Primary Links">
          <div class="mobile-nav-list">
            <a class="mobile-nav-list__link" href="/index.html">Home</a>
            <a class="mobile-nav-list__link" href="/catalog.html">All Collections</a>
            <div id="mobile-categories-accordion"></div>
            <a class="mobile-nav-list__link" href="/ai-assistant.html" style="color:var(--color-botanical);font-weight:600;">✦ AI Beauty Concierge</a>
            <a class="mobile-nav-list__link" href="/reviews.html">Verified Reviews</a>
            <a class="mobile-nav-list__link" href="/about.html">About Solin</a>
            <a class="mobile-nav-list__link" href="/contact.html">Contact Concierge</a>
          </div>
        </nav>

        <div style="margin-top:auto;display:flex;flex-direction:column;gap:0.65rem;">
          <a href="/login.html" class="btn btn-primary" id="mobile-account-cta">Sign In / Register</a>
          <a href="/orders.html" class="btn btn-outline">Track Orders</a>
        </div>
      </div>
    </aside>
  `;

  // Sticky elevation on scroll
  const headerEl = host.querySelector("#main-site-header");
  window.addEventListener(
    "scroll",
    () => {
      headerEl?.classList.toggle("is-scrolled", window.scrollY > 12);
    },
    { passive: true }
  );

  // Currency mode toggle (KRW + ~so'm vs KRW only)
  const currencyBtn = host.querySelector("#currency-mode-toggle");
  currencyBtn?.addEventListener("click", () => {
    store.toggleSecondaryCurrency();
    refreshRenderedPriceBlocks(document);
  });

  // Search panel & debounced live database suggestions
  const searchToggle = host.querySelector("#header-search-toggle");
  const searchPanel = host.querySelector("#header-search-panel");
  const searchInput = host.querySelector("#header-search-input");
  const suggestionsBox = host.querySelector("#header-search-suggestions");

  searchToggle?.addEventListener("click", () => {
    const opening = !searchPanel.classList.contains("is-open");
    searchPanel.classList.toggle("is-open", opening);
    searchToggle.setAttribute("aria-expanded", String(opening));
    if (opening) {
      window.setTimeout(() => searchInput?.focus(), 120);
    } else if (suggestionsBox) {
      suggestionsBox.hidden = true;
    }
  });

  const runLiveSearch = debounce(async (rawQuery) => {
    const q = (rawQuery || "").trim();
    if (q.length < 2) {
      suggestionsBox.hidden = true;
      suggestionsBox.innerHTML = "";
      return;
    }
    try {
      const data = await apiRequest(
        `/catalog/search/suggestions/?q=${encodeURIComponent(q)}`
      );
      const products = data.products || [];
      const brands = data.brands || [];
      const categories = data.categories || [];

      if (!products.length && !brands.length && !categories.length) {
        suggestionsBox.innerHTML = `<p style="font-size:0.85rem;color:var(--color-ink-muted);">No matching formulations found for "${escapeHtml(q)}".</p>`;
        suggestionsBox.hidden = false;
        return;
      }

      let html = "";
      if (products.length) {
        html += `
          <div class="search-suggestions__group">
            <div class="search-suggestions__label">Formulations</div>
            ${products
              .map(
                (p) => `
                <a class="search-suggestion-item" href="/product.html?slug=${encodeURIComponent(p.slug)}">
                  ${
                    p.primary_image_url
                      ? `<img class="search-suggestion-item__thumb" src="${escapeHtml(safeUrl(p.primary_image_url))}" alt="${escapeHtml(p.name)}" />`
                      : `<div class="search-suggestion-item__thumb"></div>`
                  }
                  <div class="search-suggestion-item__meta">
                    <div class="search-suggestion-item__brand">${escapeHtml(p.brand?.name || "")}</div>
                    <div class="search-suggestion-item__name">${escapeHtml(p.name)}</div>
                  </div>
                  <div class="search-suggestion-item__price">${escapeHtml(formatInlinePrice(p.effective_price))}</div>
                </a>
              `
              )
              .join("")}
          </div>
        `;
      }
      if (categories.length || brands.length) {
        html += `
          <div class="search-suggestions__group" style="display:flex;flex-wrap:wrap;gap:0.5rem;">
            ${categories
              .map(
                (c) =>
                  `<a class="btn btn-outline btn-sm" href="/catalog.html?category=${encodeURIComponent(c.slug)}">Category: ${escapeHtml(c.name)}</a>`
              )
              .join("")}
            ${brands
              .map(
                (b) =>
                  `<a class="btn btn-outline btn-sm" href="/catalog.html?brand=${encodeURIComponent(b.slug)}">Brand: ${escapeHtml(b.name)}</a>`
              )
              .join("")}
          </div>
        `;
      }
      suggestionsBox.innerHTML = html;
      suggestionsBox.hidden = false;
    } catch {
      suggestionsBox.hidden = true;
    }
  }, 280);

  searchInput?.addEventListener("input", (e) => runLiveSearch(e.target.value));

  document.addEventListener("click", (e) => {
    if (
      suggestionsBox &&
      !suggestionsBox.hidden &&
      !searchPanel.contains(e.target) &&
      !searchToggle.contains(e.target)
    ) {
      suggestionsBox.hidden = true;
    }
  });

  // Mobile Drawer Controls
  const drawer = host.querySelector("#mobile-nav-drawer");
  const backdrop = host.querySelector("#mobile-drawer-backdrop");
  const openBtn = host.querySelector("#mobile-menu-open-btn");
  const closeBtn = host.querySelector("#mobile-menu-close-btn");

  const setDrawerOpen = (open) => {
    drawer?.classList.toggle("is-open", open);
    backdrop?.classList.toggle("is-open", open);
    drawer?.setAttribute("aria-hidden", String(!open));
    openBtn?.setAttribute("aria-expanded", String(open));
    document.body.style.overflow = open ? "hidden" : "";
  };

  openBtn?.addEventListener("click", () => setDrawerOpen(true));
  closeBtn?.addEventListener("click", () => setDrawerOpen(false));
  backdrop?.addEventListener("click", () => setDrawerOpen(false));

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      setDrawerOpen(false);
      if (suggestionsBox) suggestionsBox.hidden = true;
    }
  });

  host.addEventListener("click", (e) => {
    const toggleBtn = e.target.closest("[data-mobile-cat-toggle]");
    if (!toggleBtn) return;
    const targetId = toggleBtn.getAttribute("data-mobile-cat-toggle");
    const panel = host.querySelector(`#${targetId}`);
    if (!panel) return;
    const willOpen = panel.hidden;
    panel.hidden = !willOpen;
    toggleBtn.textContent = willOpen ? "−" : "+";
    toggleBtn.setAttribute("aria-expanded", String(willOpen));
  });

  // Reactive store synchronization
  const syncHeaderWithStore = (st) => {
    const shippingEl = host.querySelector("#topbar-shipping-msg");
    if (shippingEl && st.settings?.free_shipping_threshold) {
      shippingEl.innerHTML = `Complimentary Express Shipping on orders over <strong>${escapeHtml(
        formatInlinePrice(st.settings.free_shipping_threshold)
      )}</strong>`;
    }

    if (currencyBtn) {
      currencyBtn.textContent = st.showSecondaryCurrency ? "KRW • ~so'm" : "KRW Only";
    }

    const megaMenu = host.querySelector("#desktop-mega-menu");
    if (megaMenu) {
      megaMenu.innerHTML = buildMegaMenuHtml(st.categories || []);
    }

    const mobileCatHost = host.querySelector("#mobile-categories-accordion");
    if (mobileCatHost && !mobileCatHost.dataset.rendered && st.categories?.length) {
      mobileCatHost.innerHTML = buildMobileCategoriesHtml(st.categories);
      mobileCatHost.dataset.rendered = "1";
    }

    const aiNavLink = host.querySelector("#nav-ai-link");
    if (aiNavLink) {
      aiNavLink.hidden = st.settings?.ai_assistant_enabled === false;
    }

    const cartBadge = host.querySelector("#header-cart-badge");
    if (cartBadge) {
      cartBadge.textContent = String(st.cartCount || 0);
      cartBadge.hidden = !st.cartCount;
    }

    const wishBadge = host.querySelector("#header-wishlist-badge");
    const wishCount = st.wishlistIds?.size || 0;
    if (wishBadge) {
      wishBadge.textContent = String(wishCount);
      wishBadge.hidden = wishCount === 0;
    }

    const accountLink = host.querySelector("#header-account-link");
    const mobileAccountCta = host.querySelector("#mobile-account-cta");
    const adminLink = host.querySelector("#topbar-admin-link");

    if (st.user) {
      if (accountLink) {
        accountLink.href = "/account.html";
        accountLink.title = `Signed in as ${st.user.full_name || st.user.email}`;
      }
      if (mobileAccountCta) {
        mobileAccountCta.href = "/account.html";
        mobileAccountCta.textContent = `My Account (${st.user.first_name || "Member"})`;
      }
      if (adminLink) {
        adminLink.hidden = !st.user.is_admin_portal_user;
      }
    } else {
      if (accountLink) accountLink.href = "/login.html";
      if (mobileAccountCta) {
        mobileAccountCta.href = "/login.html";
        mobileAccountCta.textContent = "Sign In / Register";
      }
      if (adminLink) adminLink.hidden = true;
    }
  };

  store.subscribe(syncHeaderWithStore);
  syncHeaderWithStore(store.getState());
}
