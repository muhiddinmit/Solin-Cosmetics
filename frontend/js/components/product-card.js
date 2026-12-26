/**
 * Reusable Luxury Product Card Component.
 * Connects directly to real Cart (/api/v1/cart/items/) and Wishlist (/api/v1/customer/wishlist/) APIs.
 */
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import {
  formatApproxUzs,
  formatKrw,
  shouldShowSecondaryCurrency,
} from "../core/formatters.js";
import { store } from "../core/store.js";
import { showToast } from "./toast.js";

const HEART_ICON_SVG = `
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"></path>
  </svg>
`;

export function createProductCardElement(product) {
  const article = document.createElement("article");
  const hasSecondary = Boolean(product.secondary_image_url);
  article.className = `product-card reveal${hasSecondary ? " product-card--has-secondary" : ""}`;
  article.dataset.productId = product.id;

  const productUrl = `/product.html?slug=${encodeURIComponent(product.slug)}`;
  const brandName = product.brand?.name || "Solin Cosmetics";
  const inStock = Boolean(product.in_stock);
  const availQty = Number(product.available_quantity || 0);
  const wishlisted = store.isWishlisted(product.id);
  const ratingNum = Number(product.average_rating || 0);
  const ratingText = ratingNum > 0 ? ratingNum.toFixed(1) : "New";
  const reviewCount = Number(product.review_count || 0);
  const showUzs = shouldShowSecondaryCurrency();

  let badgesHtml = "";
  if (!inStock) {
    badgesHtml += `<span class="badge badge--soldout">Out of Stock</span>`;
  } else {
    if (product.has_discount && product.discount_percentage > 0) {
      badgesHtml += `<span class="badge badge--sale">-${escapeHtml(product.discount_percentage)}%</span>`;
    }
    if (product.is_trending) {
      badgesHtml += `<span class="badge badge--trending">Trending</span>`;
    }
  }

  let mediaInnerHtml = "";
  if (product.primary_image_url) {
    mediaInnerHtml = `
      <img
        class="product-card__img product-card__img--primary"
        src="${escapeHtml(safeUrl(product.primary_image_url))}"
        alt="${escapeHtml(product.name)}"
        loading="lazy"
      />
      ${
        hasSecondary
          ? `<img
              class="product-card__img product-card__img--secondary"
              src="${escapeHtml(safeUrl(product.secondary_image_url))}"
              alt="${escapeHtml(product.name)} alternate view"
              loading="lazy"
            />`
          : ""
      }
    `;
  } else {
    mediaInnerHtml = `
      <div class="product-card__placeholder">
        <span>${escapeHtml(brandName)}</span>
      </div>
    `;
  }

  let stockText = "In Stock";
  if (!inStock) {
    stockText = "Out of Stock";
  } else if (availQty > 0 && availQty <= 7) {
    stockText = `Only ${availQty} left`;
  }

  article.innerHTML = `
    <div class="product-card__media">
      <div class="product-card__badges">${badgesHtml}</div>
      <button
        type="button"
        class="product-card__wishlist-btn${wishlisted ? " is-active" : ""}"
        data-action="toggle-wishlist"
        aria-label="${wishlisted ? "Remove from wishlist" : "Add to wishlist"}"
        aria-pressed="${wishlisted ? "true" : "false"}"
      >
        ${HEART_ICON_SVG}
      </button>
      <a href="${productUrl}" aria-label="${escapeHtml(product.name)}">
        ${mediaInnerHtml}
      </a>
    </div>

    <div class="product-card__body">
      <div class="product-card__meta-top">
        <span class="product-card__brand">${escapeHtml(brandName)}</span>
        <span class="product-card__rating" title="Rated ${escapeHtml(ratingText)} out of 5">
          <span class="product-card__rating-star">★</span>
          <span>${escapeHtml(ratingText)}</span>
          ${reviewCount > 0 ? `<span>(${reviewCount})</span>` : ""}
        </span>
      </div>

      <h3 class="product-card__title">
        <a href="${productUrl}">${escapeHtml(product.name)}</a>
      </h3>

      <div class="product-card__stock${!inStock ? " product-card__stock--out" : ""}">
        <span class="stock-dot" aria-hidden="true"></span>
        <span>${escapeHtml(stockText)}</span>
      </div>

      <div class="price-block" data-price-krw="${escapeHtml(product.effective_price)}" data-base-krw="${escapeHtml(product.base_price)}" data-has-discount="${product.has_discount ? "1" : "0"}">
        <div class="price-block__primary-row">
          <span class="price-block__effective">${escapeHtml(formatKrw(product.effective_price))}</span>
          ${
            product.has_discount
              ? `<span class="price-block__original">${escapeHtml(formatKrw(product.base_price))}</span>`
              : ""
          }
        </div>
        ${
          showUzs
            ? `<span class="price-block__secondary">${escapeHtml(formatApproxUzs(product.effective_price))}</span>`
            : `<span class="price-block__secondary" hidden></span>`
        }
      </div>

      <button
        type="button"
        class="product-card__cta"
        data-action="add-to-cart"
        ${!inStock ? "disabled" : ""}
      >
        ${inStock ? "Add to Bag" : "Sold Out"}
      </button>
    </div>
  `;

  const wishlistBtn = article.querySelector('[data-action="toggle-wishlist"]');
  const addCartBtn = article.querySelector('[data-action="add-to-cart"]');

  wishlistBtn?.addEventListener("click", async (e) => {
    e.preventDefault();
    const { user } = store.getState();
    if (!user) {
      showToast("Please sign in to save formulations to your wishlist.", "info");
      window.setTimeout(() => {
        window.location.href = `/login.html?next=${encodeURIComponent(window.location.pathname)}`;
      }, 650);
      return;
    }

    wishlistBtn.disabled = true;
    try {
      const res = await apiRequest("/customer/wishlist/", {
        method: "POST",
        body: {
          product_id: product.id,
          variant_id: product.default_variant_id,
          toggle: true,
        },
      });
      store.setWishlistIds(res.wishlist_product_ids || []);
      const active = Boolean(res.wishlisted);
      wishlistBtn.classList.toggle("is-active", active);
      wishlistBtn.setAttribute("aria-pressed", String(active));
      showToast(
        active
          ? `${product.name} saved to your wishlist.`
          : `${product.name} removed from your wishlist.`,
        "success"
      );
    } catch (err) {
      showToast(err.message || "Could not update wishlist.", "error");
    } finally {
      wishlistBtn.disabled = false;
    }
  });

  addCartBtn?.addEventListener("click", async (e) => {
    e.preventDefault();
    if (!inStock) return;

    const originalLabel = addCartBtn.textContent;
    addCartBtn.disabled = true;
    addCartBtn.textContent = "Adding…";

    try {
      const res = await apiRequest("/cart/items/", {
        method: "POST",
        body: {
          product_id: product.id,
          variant_id: product.default_variant_id,
          quantity: 1,
        },
      });
      if (res?.cart) {
        store.setCart(res.cart);
      }
      addCartBtn.textContent = "Added ✓";
      showToast(`${product.name} added to your bag.`, "success");
      window.setTimeout(() => {
        addCartBtn.textContent = originalLabel;
        addCartBtn.disabled = false;
      }, 950);
    } catch (err) {
      addCartBtn.textContent = originalLabel;
      addCartBtn.disabled = false;
      showToast(err.message || "Unable to add item to bag.", "error");
    }
  });

  return article;
}

/**
 * Re-hydrates all visible `.price-block` elements when user toggles KRW / ~UZS currency view.
 */
export function refreshRenderedPriceBlocks(root = document) {
  const showUzs = shouldShowSecondaryCurrency();
  root.querySelectorAll(".price-block[data-price-krw]").forEach((block) => {
    const krwAmount = block.dataset.priceKrw;
    const secEl = block.querySelector(".price-block__secondary");
    if (!secEl) return;
    if (showUzs) {
      secEl.textContent = formatApproxUzs(krwAmount);
      secEl.hidden = false;
    } else {
      secEl.hidden = true;
    }
  });
}
