/**
 * Solin Cosmetics — Homepage Controller (Vanilla ES6+)
 * Hydrates all 11 dynamic storefront sections from PostgreSQL via `/api/v1/cms/homepage/`.
 * Zero hardcoded hero images, videos, or static placeholder products.
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { createProductCardElement } from "../components/product-card.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, observeReveals, safeUrl } from "../core/dom.js";
import { formatRatingStars } from "../core/formatters.js";
import { store } from "../core/store.js";

function renderHeroSection(hero) {
  const heroEl = document.getElementById("hero-section");
  if (!heroEl || !hero) return;

  if (hero.is_active === false) {
    heroEl.hidden = true;
    return;
  }
  heroEl.hidden = false;

  // Dynamic overlay opacity controlled by Admin Dashboard (0.00 - 0.95)
  const opacity = Math.max(0, Math.min(0.95, Number(hero.overlay_opacity ?? 0.38)));
  heroEl.style.setProperty("--hero-overlay-opacity", String(opacity));

  // Alignment class
  heroEl.classList.remove("hero--align-left", "hero--align-center", "hero--align-right");
  const align = String(hero.text_alignment || "LEFT").toLowerCase();
  heroEl.classList.add(
    align === "center"
      ? "hero--align-center"
      : align === "right"
      ? "hero--align-right"
      : "hero--align-left"
  );

  // Media stage: Video | Image | Pure CSS Editorial Gradient (NEVER hardcoded files)
  const mediaStage = document.getElementById("hero-media-stage");
  const hasUploadedMedia =
    (hero.media_type === "VIDEO" && Boolean(hero.background_video_url)) ||
    (hero.media_type === "IMAGE" && Boolean(hero.background_image_url));
  heroEl.classList.toggle("hero--has-media", hasUploadedMedia);

  if (mediaStage) {
    mediaStage.innerHTML = "";
    if (hero.media_type === "VIDEO" && hero.background_video_url) {
      const video = document.createElement("video");
      video.className = "hero__media-el";
      video.src = safeUrl(hero.background_video_url, "");
      if (hero.video_poster_url) {
        video.poster = safeUrl(hero.video_poster_url, "");
      }
      video.autoplay = true;
      video.muted = true;
      video.loop = true;
      video.playsInline = true;
      video.setAttribute("playsinline", "");
      mediaStage.appendChild(video);
    } else if (hero.media_type === "IMAGE" && hero.background_image_url) {
      const img = document.createElement("img");
      img.className = "hero__media-el";
      img.src = safeUrl(hero.background_image_url, "");
      img.alt = hero.title || "Solin Cosmetics Featured Campaign";
      img.setAttribute("fetchpriority", "high");
      mediaStage.appendChild(img);
    } else {
      const ambient = document.createElement("div");
      ambient.className = "hero__ambient-canvas";
      ambient.setAttribute("aria-hidden", "true");
      mediaStage.appendChild(ambient);
    }
  }

  const eyebrowEl = document.getElementById("hero-eyebrow");
  if (eyebrowEl) {
    eyebrowEl.textContent = hero.eyebrow_text || "";
    eyebrowEl.hidden = !hero.eyebrow_text;
  }

  const titleEl = document.getElementById("hero-title");
  if (titleEl) {
    titleEl.textContent = hero.title || "Luminous Skin Crafted With Clinical Purity";
  }

  const subEl = document.getElementById("hero-subtitle");
  if (subEl) {
    subEl.textContent = hero.subtitle || "";
    subEl.hidden = !hero.subtitle;
  }

  const primaryBtn = document.getElementById("hero-primary-cta");
  if (primaryBtn) {
    if (hero.primary_cta_label) {
      primaryBtn.textContent = hero.primary_cta_label;
      primaryBtn.href = safeUrl(hero.primary_cta_url, "/catalog.html");
      primaryBtn.hidden = false;
    } else {
      primaryBtn.hidden = true;
    }
  }

  const secondaryBtn = document.getElementById("hero-secondary-cta");
  if (secondaryBtn) {
    if (hero.secondary_cta_label) {
      secondaryBtn.textContent = hero.secondary_cta_label;
      secondaryBtn.href = safeUrl(hero.secondary_cta_url, "/ai-assistant.html");
      secondaryBtn.hidden = false;
    } else {
      secondaryBtn.hidden = true;
    }
  }
}

function renderFeaturedCategories(categories) {
  const grid = document.getElementById("featured-categories-grid");
  if (!grid) return;

  if (!categories || !categories.length) {
    grid.innerHTML = `<p style="color:var(--color-ink-muted);">Categories will appear here once configured in the Admin Studio.</p>`;
    return;
  }

  grid.innerHTML = categories
    .map((cat) => {
      const hasImage = Boolean(cat.image_url);
      const count = Number(cat.product_count || 0);
      return `
        <a
          href="/catalog.html?category=${encodeURIComponent(cat.slug)}"
          class="category-card reveal${hasImage ? " category-card--has-image" : ""}"
        >
          ${
            hasImage
              ? `<img class="category-card__bg" src="${escapeHtml(safeUrl(cat.image_url))}" alt="${escapeHtml(cat.name)}" loading="lazy" />`
              : ""
          }
          <span class="category-card__count">${count} ${count === 1 ? "Formulation" : "Formulations"}</span>
          <div>
            <h3 class="category-card__name">${escapeHtml(cat.name)}</h3>
            <p class="category-card__desc">${escapeHtml(cat.description || "")}</p>
            <span class="category-card__cta">Explore Ritual →</span>
          </div>
        </a>
      `;
    })
    .join("");
}

function renderProductSection(gridId, products, emptyMessage) {
  const grid = document.getElementById(gridId);
  if (!grid) return;
  grid.innerHTML = "";

  if (!products || !products.length) {
    const msg = document.createElement("p");
    msg.style.color = "var(--color-ink-muted)";
    msg.style.gridColumn = "1 / -1";
    msg.textContent = emptyMessage;
    grid.appendChild(msg);
    return;
  }

  const fragment = document.createDocumentFragment();
  products.slice(0, 4).forEach((product) => {
    fragment.appendChild(createProductCardElement(product));
  });
  grid.appendChild(fragment);
}

function renderPromotionalBanners(banners) {
  const host = document.getElementById("promotional-banners-grid");
  if (!host) return;

  if (!banners || !banners.length) {
    host.hidden = true;
    return;
  }
  host.hidden = false;
  host.innerHTML = banners
    .map(
      (b) => `
      <article class="promo-banner reveal">
        <div>
          ${b.badge_text ? `<span class="promo-banner__badge">${escapeHtml(b.badge_text)}</span>` : ""}
          <h3 class="promo-banner__title" style="margin-top:0.4rem;">${escapeHtml(b.title)}</h3>
          ${b.subtitle ? `<p class="promo-banner__subtitle" style="margin-top:0.55rem;">${escapeHtml(b.subtitle)}</p>` : ""}
        </div>
        <div>
          <a href="${escapeHtml(safeUrl(b.cta_url, "/catalog.html"))}" class="btn btn-light btn-sm">
            ${escapeHtml(b.cta_label || "Explore")} →
          </a>
        </div>
      </article>
    `
    )
    .join("");
}

function renderCustomerReviews(reviews) {
  const grid = document.getElementById("customer-reviews-grid");
  if (!grid) return;

  if (!reviews || !reviews.length) {
    grid.innerHTML = `<p style="color:var(--color-ink-muted);grid-column:1/-1;">Verified customer reviews will appear here after moderation approval.</p>`;
    return;
  }

  grid.innerHTML = reviews
    .slice(0, 3)
    .map(
      (rev) => `
      <article class="review-card reveal">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;">
          <span class="review-card__stars" aria-label="Rated ${escapeHtml(rev.rating)} out of 5">${escapeHtml(
            formatRatingStars(rev.rating)
          )}</span>
          ${
            rev.is_verified_purchase
              ? `<span class="badge badge--verified">✓ Verified Purchase</span>`
              : ""
          }
        </div>
        <h3 class="review-card__title">“${escapeHtml(rev.title)}”</h3>
        <p class="review-card__comment">${escapeHtml(rev.comment)}</p>
        <div>
          <div class="review-card__footer">
            <strong>${escapeHtml(rev.author_name)}</strong>
            ${
              rev.skin_type_context
                ? `<span style="color:var(--color-ink-muted);">${escapeHtml(rev.skin_type_context)}</span>`
                : ""
            }
          </div>
          <a class="review-card__product-link" href="/product.html?slug=${encodeURIComponent(rev.product_slug)}">
            ${escapeHtml(rev.brand_name)} — ${escapeHtml(rev.product_name)} →
          </a>
        </div>
      </article>
    `
    )
    .join("");
}

function renderAboutBrandExcerpt(settings) {
  if (!settings) return;
  const titleEl = document.getElementById("about-home-title");
  const summaryEl = document.getElementById("about-home-summary");
  const visualEl = document.getElementById("about-home-visual");

  if (titleEl && settings.about_home_title) {
    titleEl.textContent = settings.about_home_title;
  }
  if (summaryEl && settings.about_home_summary) {
    summaryEl.textContent = settings.about_home_summary;
  }
  if (visualEl && settings.about_home_image_url) {
    visualEl.innerHTML = `<img src="${escapeHtml(safeUrl(settings.about_home_image_url))}" alt="${escapeHtml(
      settings.about_home_title || "Solin Cosmetics Atelier"
    )}" loading="lazy" />`;
  }
}

function bindNewsletterForm() {
  const form = document.getElementById("newsletter-form");
  const input = document.getElementById("newsletter-email-input");
  const btn = document.getElementById("newsletter-submit-btn");
  const feedback = document.getElementById("newsletter-feedback");
  if (!form || !input || !btn) return;

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = input.value.trim();
    if (!email || !email.includes("@")) {
      if (feedback) {
        feedback.textContent = "Please enter a valid email address.";
        feedback.style.color = "var(--color-sale)";
      }
      return;
    }

    btn.disabled = true;
    const origText = btn.textContent;
    btn.textContent = "Joining…";

    try {
      const res = await apiRequest("/cms/newsletter/subscribe/", {
        method: "POST",
        body: { email },
      });
      input.value = "";
      if (feedback) {
        feedback.textContent = res.message;
        feedback.style.color = "var(--color-botanical)";
      }
      showToast(res.message, "success");
    } catch (err) {
      if (feedback) {
        feedback.textContent = err.message || "Could not complete subscription.";
        feedback.style.color = "var(--color-sale)";
      }
    } finally {
      btn.disabled = false;
      btn.textContent = origText;
    }
  });
}

async function initHomepage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  bindNewsletterForm();

  // Bootstrap global auth/cart/settings state and Homepage payload in parallel
  const [, homeRes] = await Promise.allSettled([
    store.bootstrap(),
    apiRequest("/cms/homepage/"),
  ]);

  if (homeRes.status !== "fulfilled" || !homeRes.value) {
    showToast("Unable to load storefront data. Please refresh.", "error");
    return;
  }

  const data = homeRes.value;
  if (data.settings) {
    store.setSettings(data.settings);
  }
  if (data.featured_categories?.length) {
    store.setCategories(data.featured_categories);
  }

  renderHeroSection(data.hero);
  renderFeaturedCategories(data.featured_categories);
  renderProductSection(
    "best-sellers-grid",
    data.best_sellers,
    "Best-selling formulations will appear here."
  );
  renderPromotionalBanners(data.promotional_banners);
  renderProductSection(
    "special-offers-grid",
    data.special_offers,
    "No special offers are currently active."
  );
  renderProductSection(
    "new-arrivals-grid",
    data.new_arrivals,
    "New formulations are arriving soon."
  );
  renderProductSection(
    "trending-products-grid",
    data.trending_products,
    "Trending formulations will appear here."
  );

  const { user } = store.getState();
  const recEyebrow = document.getElementById("recommended-eyebrow");
  if (recEyebrow && user?.profile && (user.profile.skin_type || user.profile.hair_type)) {
    recEyebrow.textContent = `Personalized For ${user.first_name || "Your Profile"}`;
  }
  renderProductSection(
    "recommended-products-grid",
    data.recommended_products,
    "Curated recommendations will appear here."
  );

  renderCustomerReviews(data.customer_reviews);
  renderAboutBrandExcerpt(data.settings);
  observeReveals(document);
}

document.addEventListener("DOMContentLoaded", initHomepage);
