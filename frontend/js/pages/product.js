/**
 * Solin Cosmetics — Product Details Controller (Vanilla ES6+)
 * Manages multi-image studio gallery, dynamic variation switching, live stock &
 * dual-currency (`KRW (~ so'm)`) calculation, Add-to-Cart, Wishlist, INCI tabs,
 * verified customer reviews with helpful voting, and related formulations.
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { createProductCardElement } from "../components/product-card.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, observeReveals, safeUrl } from "../core/dom.js";
import {
  formatApproxUzs,
  formatKrw,
  formatRatingStars,
  shouldShowSecondaryCurrency,
} from "../core/formatters.js";
import { store } from "../core/store.js";

let currentProduct = null;
let selectedVariant = null;
let selectedQty = 1;
let galleryImages = [];
let activeImageIndex = 0;

function extractProductSlug() {
  const params = new URLSearchParams(window.location.search);
  const querySlug = (params.get("slug") || "").trim();
  if (querySlug) return querySlug;

  const parts = window.location.pathname.split("/").filter(Boolean);
  if (parts[0] === "products" && parts[1]) {
    return decodeURIComponent(parts[1]);
  }
  return "";
}

function renderBreadcrumbs(product) {
  const el = document.getElementById("product-breadcrumbs");
  if (!el) return;
  let html = `<a href="/index.html">Home</a> <span aria-hidden="true">/</span> <a href="/catalog.html">Collections</a>`;
  if (product.parent_category) {
    html += ` <span aria-hidden="true">/</span> <a href="/catalog.html?category=${encodeURIComponent(
      product.parent_category.slug
    )}">${escapeHtml(product.parent_category.name)}</a>`;
  }
  if (product.category) {
    const paramKey = product.parent_category ? "subcategory" : "category";
    html += ` <span aria-hidden="true">/</span> <a href="/catalog.html?${paramKey}=${encodeURIComponent(
      product.category.slug
    )}">${escapeHtml(product.category.name)}</a>`;
  }
  html += ` <span aria-hidden="true">/</span> <span>${escapeHtml(product.name)}</span>`;
  el.innerHTML = html;
}

function setActiveGalleryImage(index) {
  if (!galleryImages.length) return;
  activeImageIndex = (index + galleryImages.length) % galleryImages.length;
  const imgData = galleryImages[activeImageIndex];

  const mainImg = document.getElementById("gallery-main-image");
  if (mainImg) {
    mainImg.src = safeUrl(imgData.image_url, "");
    mainImg.alt = imgData.alt_text || currentProduct?.name || "Product image";
  }

  document.querySelectorAll(".gallery-thumb-btn").forEach((btn, idx) => {
    btn.classList.toggle("is-active", idx === activeImageIndex);
    btn.setAttribute("aria-selected", String(idx === activeImageIndex));
  });
}

function renderGallery(product) {
  galleryImages = Array.isArray(product.images) ? product.images : [];
  const mainImg = document.getElementById("gallery-main-image");
  const rail = document.getElementById("gallery-thumbs-rail");
  const prevBtn = document.getElementById("gallery-prev-btn");
  const nextBtn = document.getElementById("gallery-next-btn");

  if (!galleryImages.length) {
    if (mainImg) mainImg.hidden = true;
    if (rail) rail.innerHTML = "";
    return;
  }

  if (mainImg) mainImg.hidden = false;
  if (prevBtn) prevBtn.hidden = galleryImages.length <= 1;
  if (nextBtn) nextBtn.hidden = galleryImages.length <= 1;

  if (rail) {
    rail.innerHTML = galleryImages
      .map(
        (img, idx) => `
        <button
          type="button"
          role="tab"
          class="gallery-thumb-btn${idx === 0 ? " is-active" : ""}"
          aria-selected="${idx === 0 ? "true" : "false"}"
          data-gallery-idx="${idx}"
        >
          <img src="${escapeHtml(safeUrl(img.image_url))}" alt="${escapeHtml(
          img.alt_text || `${product.name} view ${idx + 1}`
        )}" />
        </button>
      `
      )
      .join("");
  }

  setActiveGalleryImage(0);
}

function syncPriceAndStockForVariant() {
  if (!currentProduct) return;

  const basePrice = Number(selectedVariant ? selectedVariant.price : currentProduct.base_price);
  const effPrice = Number(
    selectedVariant ? selectedVariant.effective_price : currentProduct.effective_price
  );
  const hasDiscount = effPrice < basePrice;
  const discountPct = hasDiscount ? Math.round(((basePrice - effPrice) / basePrice) * 100) : 0;

  const inStock = selectedVariant
    ? Boolean(selectedVariant.is_in_stock)
    : Boolean(currentProduct.in_stock);
  const availQty = Number(
    selectedVariant ? selectedVariant.available_quantity : currentProduct.available_quantity
  );

  // SKU
  const skuEl = document.getElementById("detail-sku-label");
  if (skuEl) {
    skuEl.textContent = `SKU: ${selectedVariant ? selectedVariant.sku : currentProduct.sku_prefix}`;
  }

  // Price box (KRW + ~UZS so'm)
  const effEl = document.getElementById("detail-effective-price");
  const origEl = document.getElementById("detail-original-price");
  const discBadge = document.getElementById("detail-discount-badge");
  const uzsEl = document.getElementById("detail-uzs-price");

  if (effEl) effEl.textContent = formatKrw(effPrice);
  if (origEl) {
    origEl.textContent = formatKrw(basePrice);
    origEl.hidden = !hasDiscount;
  }
  if (discBadge) {
    discBadge.textContent = `Save ${discountPct}%`;
    discBadge.hidden = !hasDiscount;
  }
  if (uzsEl) {
    if (shouldShowSecondaryCurrency()) {
      uzsEl.textContent = `${formatApproxUzs(effPrice)} (approximate UZS reference)`;
      uzsEl.hidden = false;
    } else {
      uzsEl.hidden = true;
    }
  }

  // Badges on gallery stage
  const badgesEl = document.getElementById("detail-badges");
  if (badgesEl) {
    let bHtml = "";
    if (!inStock) {
      bHtml += `<span class="badge badge--soldout">Out of Stock</span>`;
    } else {
      if (hasDiscount) bHtml += `<span class="badge badge--sale">-${discountPct}%</span>`;
      if (currentProduct.is_trending) bHtml += `<span class="badge badge--trending">Trending</span>`;
    }
    badgesEl.innerHTML = bHtml;
  }

  // Stock pill
  const stockEl = document.getElementById("detail-stock-pill");
  if (stockEl) {
    stockEl.classList.toggle("product-card__stock--out", !inStock);
    let txt = "In Stock — Ready to Ship";
    if (!inStock) {
      txt = "Out of Stock";
    } else if (availQty > 0 && availQty <= 7) {
      txt = `Low Stock — Only ${availQty} left`;
    } else if (availQty > 0) {
      txt = `In Stock (${availQty} available)`;
    }
    stockEl.innerHTML = `<span class="stock-dot" aria-hidden="true"></span><span>${escapeHtml(txt)}</span>`;
  }

  // Clamp quantity & Add-to-Cart button
  const maxAllowed = inStock ? Math.min(99, Math.max(1, availQty || 99)) : 1;
  if (selectedQty > maxAllowed) selectedQty = maxAllowed;
  const qtyDisplay = document.getElementById("qty-value-display");
  if (qtyDisplay) qtyDisplay.textContent = String(selectedQty);

  const decBtn = document.getElementById("qty-decrease-btn");
  const incBtn = document.getElementById("qty-increase-btn");
  if (decBtn) decBtn.disabled = !inStock || selectedQty <= 1;
  if (incBtn) incBtn.disabled = !inStock || selectedQty >= maxAllowed;

  const addBtn = document.getElementById("detail-add-cart-btn");
  if (addBtn) {
    addBtn.disabled = !inStock;
    addBtn.textContent = inStock ? `Add to Bag — ${formatKrw(effPrice * selectedQty)}` : "Currently Out of Stock";
  }

  // Highlight active variant pill
  document.querySelectorAll(".variant-pill").forEach((pill) => {
    const isSel = selectedVariant && pill.dataset.variantId === String(selectedVariant.id);
    pill.classList.toggle("is-selected", Boolean(isSel));
    pill.setAttribute("aria-pressed", String(Boolean(isSel)));
  });

  // Switch gallery image if variant has a dedicated image
  if (selectedVariant) {
    const variantImgIdx = galleryImages.findIndex(
      (img) => img.variant && String(img.variant) === String(selectedVariant.id)
    );
    if (variantImgIdx >= 0) {
      setActiveGalleryImage(variantImgIdx);
    }
  }
}

function renderVariants(product) {
  const variants = product.variants || [];
  const block = document.getElementById("detail-variants-block");
  const pillsHost = document.getElementById("detail-variant-pills");
  const heading = document.getElementById("detail-variant-heading");

  selectedVariant = variants.find((v) => v.is_default) || variants[0] || null;

  if (!variants.length || !pillsHost || !block) {
    if (block) block.hidden = true;
    return;
  }

  block.hidden = false;
  if (heading) {
    const vType = selectedVariant?.variant_type || "DEFAULT";
    heading.textContent =
      vType === "SHADE"
        ? "Select Shade"
        : vType === "VOLUME" || vType === "SIZE"
        ? "Select Volume / Size"
        : vType === "PACK"
        ? "Select Program / Pack"
        : "Formulation Option";
  }

  pillsHost.innerHTML = variants
    .map(
      (v) => `
      <button
        type="button"
        class="variant-pill${selectedVariant?.id === v.id ? " is-selected" : ""}${!v.is_in_stock ? " is-out" : ""}"
        data-variant-id="${escapeHtml(v.id)}"
        aria-pressed="${selectedVariant?.id === v.id ? "true" : "false"}"
      >
        ${
          v.color_hex
            ? `<span class="variant-swatch-dot" style="background-color:${escapeHtml(v.color_hex)};"></span>`
            : ""
        }
        <span>${escapeHtml(v.name)}</span>
      </button>
    `
    )
    .join("");
}

function renderCompatibilityAndTabs(product) {
  const compatEl = document.getElementById("detail-compatibility-panel");
  if (compatEl) {
    const rows = [];
    if (product.routine_step_label) {
      rows.push(`
        <div class="compat-row">
          <span class="compat-row__label">Ritual Step:</span>
          <span class="compat-tag">${escapeHtml(product.routine_step_label)}</span>
        </div>
      `);
    }
    if (product.suitable_skin_types?.length) {
      rows.push(`
        <div class="compat-row">
          <span class="compat-row__label">Skin Types:</span>
          ${product.suitable_skin_types
            .map(
              (st) =>
                `<a class="compat-tag" href="/catalog.html?skin_type=${encodeURIComponent(st)}">${escapeHtml(
                  st.replace("_", " ")
                )}</a>`
            )
            .join("")}
        </div>
      `);
    }
    if (product.suitable_hair_types?.length) {
      rows.push(`
        <div class="compat-row">
          <span class="compat-row__label">Hair / Scalp:</span>
          ${product.suitable_hair_types
            .map(
              (ht) =>
                `<a class="compat-tag" href="/catalog.html?hair_type=${encodeURIComponent(ht)}">${escapeHtml(
                  ht.replace("_", " ")
                )}</a>`
            )
            .join("")}
        </div>
      `);
    }
    if (product.benefits?.length) {
      rows.push(`
        <div class="compat-row">
          <span class="compat-row__label">Benefits:</span>
          ${product.benefits
            .map(
              (bf) =>
                `<a class="compat-tag" href="/catalog.html?benefit=${encodeURIComponent(bf.slug)}">${escapeHtml(
                  bf.name
                )}</a>`
            )
            .join("")}
        </div>
      `);
    }
    compatEl.innerHTML = rows.join("");
    compatEl.hidden = rows.length === 0;
  }

  // Overview description
  const descEl = document.getElementById("detail-full-description");
  if (descEl) {
    descEl.textContent = product.description || "";
  }

  // Hero ingredients & Full INCI
  const heroIngEl = document.getElementById("detail-hero-ingredients");
  if (heroIngEl) {
    const heroList = product.hero_ingredients || [];
    heroIngEl.innerHTML = heroList.length
      ? heroList
          .map(
            (ing) => `
          <article class="ingredient-card">
            <h4 class="ingredient-card__name">${escapeHtml(ing.name)}</h4>
            ${
              ing.inci_name
                ? `<div class="ingredient-card__inci">INCI: ${escapeHtml(ing.inci_name)}</div>`
                : ""
            }
            ${
              ing.concentration_note
                ? `<div style="font-size:0.78rem;font-weight:600;margin-top:0.25rem;">${escapeHtml(
                    ing.concentration_note
                  )}</div>`
                : ""
            }
            <p style="font-size:var(--text-sm);color:var(--color-ink-secondary);margin-top:0.55rem;">
              ${escapeHtml(ing.function_summary || "Dermatologically active botanical/clinical component.")}
            </p>
          </article>
        `
          )
          .join("")
      : "";
    heroIngEl.hidden = heroList.length === 0;
  }

  const fullInciEl = document.getElementById("detail-full-inci");
  if (fullInciEl) {
    fullInciEl.textContent =
      product.full_ingredients_text ||
      "Refer to product outer packaging for batch-specific INCI listing.";
  }

  const usageEl = document.getElementById("detail-usage-text");
  if (usageEl) {
    usageEl.textContent =
      product.usage_instructions ||
      "Apply gently to clean skin as directed for optimal absorption.";
  }

  const askAiLink = document.getElementById("detail-ask-ai-link");
  if (askAiLink) {
    askAiLink.href = `/ai-assistant.html?product=${encodeURIComponent(product.slug)}`;
  }
}

function renderReviewsSection(summary, reviews, productSlug) {
  const breakdownEl = document.getElementById("detail-rating-breakdown");
  const listEl = document.getElementById("detail-reviews-list");
  const writeCta = document.getElementById("write-review-cta");

  if (writeCta) {
    writeCta.href = `/reviews.html?product=${encodeURIComponent(productSlug)}`;
  }

  const total = Number(summary?.total_count || 0);
  const avg = Number(summary?.average_rating || 0);
  const dist = summary?.distribution || {};

  if (breakdownEl) {
    const barsHtml = [5, 4, 3, 2, 1]
      .map((star) => {
        const cnt = Number(dist[String(star)] || 0);
        const pct = total > 0 ? Math.round((cnt / total) * 100) : 0;
        return `
          <div class="rating-bar-row">
            <span>${star} ★</span>
            <div class="rating-bar-track"><div class="rating-bar-fill" style="width:${pct}%;"></div></div>
            <span style="text-align:right;color:var(--color-ink-muted);">${cnt}</span>
          </div>
        `;
      })
      .join("");

    breakdownEl.innerHTML = `
      <div style="display:flex;align-items:baseline;gap:0.75rem;">
        <span class="rating-big-score">${avg > 0 ? avg.toFixed(1) : "—"}</span>
        <div>
          <div style="color:var(--color-gold);letter-spacing:0.1em;">${escapeHtml(
            formatRatingStars(avg || 5)
          )}</div>
          <div style="font-size:var(--text-xs);color:var(--color-ink-muted);margin-top:2px;">
            Based on ${total} approved ${total === 1 ? "review" : "reviews"}
          </div>
        </div>
      </div>
      <div style="margin-top:1.25rem;">${barsHtml}</div>
    `;
  }

  if (listEl) {
    if (!reviews || !reviews.length) {
      listEl.innerHTML = `
        <div class="review-card">
          <p style="color:var(--color-ink-secondary);">
            No reviews have been published for this formulation yet. Verified purchasers can submit the first review from their order history or the Reviews hub.
          </p>
        </div>
      `;
      return;
    }

    listEl.innerHTML = reviews
      .map(
        (rev) => `
        <article class="review-card">
          <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.5rem;">
            <div style="display:flex;align-items:center;gap:0.6rem;">
              <span class="review-card__stars">${escapeHtml(formatRatingStars(rev.rating))}</span>
              ${
                rev.is_verified_purchase
                  ? `<span class="badge badge--verified">✓ Verified Purchase</span>`
                  : ""
              }
            </div>
            <span style="font-size:var(--text-xs);color:var(--color-ink-muted);">
              ${new Date(rev.created_at).toLocaleDateString("en-US", {
                year: "numeric",
                month: "short",
                day: "numeric",
              })}
            </span>
          </div>

          <h3 class="review-card__title">${escapeHtml(rev.title)}</h3>
          <p class="review-card__comment">${escapeHtml(rev.comment)}</p>

          ${
            rev.images?.length
              ? `<div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-top:0.4rem;">
                  ${rev.images
                    .map(
                      (img) =>
                        `<img src="${escapeHtml(safeUrl(img.image_url))}" alt="Customer review photo" style="width:72px;height:72px;object-fit:cover;border-radius:var(--radius-sm);" />`
                    )
                    .join("")}
                </div>`
              : ""
          }

          <div class="review-card__footer">
            <div>
              <strong>${escapeHtml(rev.author_name)}</strong>
              ${
                rev.skin_type_context
                  ? `<span style="color:var(--color-ink-muted);margin-left:0.5rem;">• ${escapeHtml(
                      rev.skin_type_context
                    )}</span>`
                  : ""
              }
            </div>

            <button
              type="button"
              class="helpful-btn${rev.viewer_voted_helpful ? " is-voted" : ""}"
              data-helpful-review-id="${escapeHtml(rev.id)}"
            >
              <span>Helpful</span>
              <span data-helpful-count>(${Number(rev.helpful_count || 0)})</span>
            </button>
          </div>
        </article>
      `
      )
      .join("");
  }
}

function bindProductDetailEvents() {
  // Gallery thumbnails & prev/next
  document.getElementById("gallery-thumbs-rail")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-gallery-idx]");
    if (!btn) return;
    setActiveGalleryImage(parseInt(btn.getAttribute("data-gallery-idx"), 10) || 0);
  });
  document
    .getElementById("gallery-prev-btn")
    ?.addEventListener("click", () => setActiveGalleryImage(activeImageIndex - 1));
  document
    .getElementById("gallery-next-btn")
    ?.addEventListener("click", () => setActiveGalleryImage(activeImageIndex + 1));

  // Variant selection
  document.getElementById("detail-variant-pills")?.addEventListener("click", (e) => {
    const pill = e.target.closest("[data-variant-id]");
    if (!pill || !currentProduct) return;
    const vid = pill.getAttribute("data-variant-id");
    const match = (currentProduct.variants || []).find((v) => String(v.id) === vid);
    if (match) {
      selectedVariant = match;
      selectedQty = 1;
      syncPriceAndStockForVariant();
    }
  });

  // Quantity stepper
  document.getElementById("qty-decrease-btn")?.addEventListener("click", () => {
    if (selectedQty > 1) {
      selectedQty -= 1;
      syncPriceAndStockForVariant();
    }
  });
  document.getElementById("qty-increase-btn")?.addEventListener("click", () => {
    selectedQty += 1;
    syncPriceAndStockForVariant();
  });

  // Add to Bag
  const addBtn = document.getElementById("detail-add-cart-btn");
  addBtn?.addEventListener("click", async () => {
    if (!currentProduct) return;
    addBtn.disabled = true;
    addBtn.textContent = "Adding to Bag…";
    try {
      const res = await apiRequest("/cart/items/", {
        method: "POST",
        body: {
          product_id: currentProduct.id,
          variant_id: selectedVariant?.id || null,
          quantity: selectedQty,
        },
      });
      if (res?.cart) store.setCart(res.cart);
      showToast(
        `${selectedQty} × ${currentProduct.name}${
          selectedVariant ? ` (${selectedVariant.name})` : ""
        } added to your bag.`,
        "success"
      );
    } catch (err) {
      showToast(err.message || "Could not add item to bag.", "error");
    } finally {
      syncPriceAndStockForVariant();
    }
  });

  // Wishlist toggle
  const wishBtn = document.getElementById("detail-wishlist-btn");
  wishBtn?.addEventListener("click", async () => {
    if (!currentProduct) return;
    const { user } = store.getState();
    if (!user) {
      showToast("Please sign in to save items to your wishlist.", "info");
      window.setTimeout(() => {
        window.location.href = `/login.html?next=${encodeURIComponent(
          window.location.pathname + window.location.search
        )}`;
      }, 650);
      return;
    }

    wishBtn.disabled = true;
    try {
      const res = await apiRequest("/customer/wishlist/", {
        method: "POST",
        body: {
          product_id: currentProduct.id,
          variant_id: selectedVariant?.id || null,
          toggle: true,
        },
      });
      store.setWishlistIds(res.wishlist_product_ids || []);
      wishBtn.classList.toggle("is-active", Boolean(res.wishlisted));
      wishBtn.setAttribute("aria-pressed", String(Boolean(res.wishlisted)));
      showToast(
        res.wishlisted ? "Saved to your wishlist." : "Removed from your wishlist.",
        "success"
      );
    } catch (err) {
      showToast(err.message || "Could not update wishlist.", "error");
    } finally {
      wishBtn.disabled = false;
    }
  });

  // Tabs switching
  document.querySelector(".tabs-nav")?.addEventListener("click", (e) => {
    const tabBtn = e.target.closest("[data-tab-target]");
    if (!tabBtn) return;
    const targetId = tabBtn.getAttribute("data-tab-target");

    document.querySelectorAll(".tab-btn").forEach((b) => {
      const active = b === tabBtn;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.hidden = panel.id !== targetId;
    });
  });

  // Review Helpful voting
  document.getElementById("detail-reviews-list")?.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-helpful-review-id]");
    if (!btn) return;

    const { user } = store.getState();
    if (!user) {
      showToast("Please sign in to vote on customer reviews.", "info");
      return;
    }

    const revId = btn.getAttribute("data-helpful-review-id");
    btn.disabled = true;
    try {
      const res = await apiRequest(`/reviews/${revId}/helpful/`, { method: "POST" });
      btn.classList.toggle("is-voted", Boolean(res.voted_helpful));
      const cntEl = btn.querySelector("[data-helpful-count]");
      if (cntEl) cntEl.textContent = `(${Number(res.helpful_count || 0)})`;
    } catch (err) {
      showToast(err.message || "Unable to record helpful vote.", "error");
    } finally {
      btn.disabled = false;
    }
  });

  // React to currency toggle (KRW / ~UZS)
  store.subscribe(() => {
    if (currentProduct) syncPriceAndStockForVariant();
  });
}

async function initProductDetailsPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  bindProductDetailEvents();

  const slug = extractProductSlug();
  const loadingEl = document.getElementById("product-loading-state");
  const hydratedRoot = document.getElementById("product-hydrated-root");

  if (!slug) {
    if (loadingEl) {
      loadingEl.innerHTML = `
        <div class="catalog-empty-state" style="grid-column:1/-1;">
          <h2 class="catalog-empty-state__title">No Formulation Selected</h2>
          <p class="section-subtitle" style="margin-inline:auto;">Browse our curated catalog to explore individual skincare and beauty formulations.</p>
          <a href="/catalog.html" class="btn btn-primary btn-sm" style="margin-top:1.25rem;">Browse Collections</a>
        </div>
      `;
    }
    await store.bootstrap();
    return;
  }

  const [, detailRes] = await Promise.allSettled([
    store.bootstrap(),
    apiRequest(`/catalog/products/${encodeURIComponent(slug)}/`),
  ]);

  if (detailRes.status !== "fulfilled" || !detailRes.value?.product) {
    if (loadingEl) {
      loadingEl.innerHTML = `
        <div class="catalog-empty-state" style="grid-column:1/-1;">
          <h2 class="catalog-empty-state__title">Formulation Not Found</h2>
          <p class="section-subtitle" style="margin-inline:auto;">This formulation may have been archived or moved.</p>
          <a href="/catalog.html" class="btn btn-primary btn-sm" style="margin-top:1.25rem;">Return to Catalog</a>
        </div>
      `;
    }
    return;
  }

  const payload = detailRes.value;
  currentProduct = payload.product;
  document.title = `${currentProduct.name} | ${currentProduct.brand?.name || "Solin Cosmetics"}`;

  if (loadingEl) loadingEl.hidden = true;
  if (hydratedRoot) hydratedRoot.hidden = false;

  renderBreadcrumbs(currentProduct);
  renderGallery(currentProduct);

  const brandLink = document.getElementById("detail-brand-link");
  if (brandLink && currentProduct.brand) {
    brandLink.textContent = currentProduct.brand.name;
    brandLink.href = `/catalog.html?brand=${encodeURIComponent(currentProduct.brand.slug)}`;
  }

  const titleEl = document.getElementById("detail-title");
  if (titleEl) titleEl.textContent = currentProduct.name;

  const shortDescEl = document.getElementById("detail-short-desc");
  if (shortDescEl) shortDescEl.textContent = currentProduct.short_description || "";

  const starsEl = document.getElementById("detail-stars");
  const ratingLink = document.getElementById("detail-rating-link");
  const avgNum = Number(currentProduct.average_rating || 0);
  if (starsEl) starsEl.textContent = formatRatingStars(avgNum || 5);
  if (ratingLink) {
    const revCnt = Number(payload.reviews_summary?.total_count || 0);
    ratingLink.textContent =
      revCnt > 0 ? `${avgNum.toFixed(1)} (${revCnt} Verified ${revCnt === 1 ? "Review" : "Reviews"})` : "Verified Clinical Quality";
  }

  const wishBtn = document.getElementById("detail-wishlist-btn");
  const wishActive = Boolean(payload.is_wishlisted || store.isWishlisted(currentProduct.id));
  if (wishBtn) {
    wishBtn.classList.toggle("is-active", wishActive);
    wishBtn.setAttribute("aria-pressed", String(wishActive));
  }

  renderVariants(currentProduct);
  syncPriceAndStockForVariant();
  renderCompatibilityAndTabs(currentProduct);
  renderReviewsSection(payload.reviews_summary, payload.reviews, currentProduct.slug);

  const relatedHost = document.getElementById("detail-related-products");
  if (relatedHost) {
    relatedHost.innerHTML = "";
    (payload.related_products || []).slice(0, 4).forEach((rel) => {
      relatedHost.appendChild(createProductCardElement(rel));
    });
    observeReveals(relatedHost);
  }
}

document.addEventListener("DOMContentLoaded", initProductDetailsPage);
