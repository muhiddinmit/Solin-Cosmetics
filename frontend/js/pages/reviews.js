/**
 * Solin Cosmetics — Community Reviews Hub & Verified-Purchase Photo Review Submission (Vanilla ES6+)
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import { formatRatingStars } from "../core/formatters.js";
import { store } from "../core/store.js";

const urlParams = new URLSearchParams(window.location.search);
const filterState = {
  product: urlParams.get("product") || "",
  rating: urlParams.get("rating") || "",
  verified_only: false,
  with_photos: false,
  sort: "helpful",
};

let selectedRating = 5;
let eligibleItems = [];

function renderSummaryCard(summary = {}) {
  const box = document.getElementById("reviews-summary-box");
  if (!box) return;

  const total = Number(summary.total_approved || 0);
  const avg = Number(summary.average_rating || 0);
  const verifiedCount = Number(summary.verified_count || 0);
  const dist = summary.distribution || {};

  box.innerHTML = `
    <div style="display:flex;align-items:baseline;gap:0.85rem;">
      <span class="reviews-big-number">${avg > 0 ? avg.toFixed(1) : "—"}</span>
      <div>
        <div style="color:var(--color-gold);font-size:1.1rem;letter-spacing:0.08em;">
          ${escapeHtml(formatRatingStars(avg || 5))}
        </div>
        <div style="font-size:var(--text-xs);color:var(--color-ink-muted);margin-top:0.2rem;">
          ${total} approved ${total === 1 ? "review" : "reviews"} • ${verifiedCount} verified
        </div>
      </div>
    </div>

    <div style="margin-top:1.15rem;display:flex;flex-direction:column;gap:0.25rem;" id="dist-bars-host">
      ${[5, 4, 3, 2, 1]
        .map((star) => {
          const cnt = Number(dist[String(star)] || 0);
          const pct = total > 0 ? Math.round((cnt / total) * 100) : 0;
          const active = String(filterState.rating) === String(star);
          return `
            <button type="button" class="dist-bar-btn${active ? " is-active" : ""}" data-star-filter="${star}">
              <span>${star} ★</span>
              <div class="dist-bar-track"><div class="dist-bar-fill" style="width:${pct}%;"></div></div>
              <span style="text-align:right;color:var(--color-ink-muted);">${cnt}</span>
            </button>
          `;
        })
        .join("")}
    </div>
    ${
      filterState.rating
        ? `<button type="button" class="btn btn-outline btn-sm" id="clear-star-filter-btn" style="width:100%;margin-top:0.85rem;">
             Show All Star Ratings
           </button>`
        : ""
    }
  `;

  box.querySelector("#dist-bars-host")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-star-filter]");
    if (!btn) return;
    const clicked = btn.getAttribute("data-star-filter");
    filterState.rating = filterState.rating === clicked ? "" : clicked;
    const sel = document.getElementById("filter-star-rating");
    if (sel) sel.value = filterState.rating;
    loadReviews();
  });

  box.querySelector("#clear-star-filter-btn")?.addEventListener("click", () => {
    filterState.rating = "";
    const sel = document.getElementById("filter-star-rating");
    if (sel) sel.value = "";
    loadReviews();
  });
}

async function renderComposerBox(user) {
  const box = document.getElementById("review-composer-box");
  if (!box) return;

  if (!user) {
    box.innerHTML = `
      <span class="badge badge--verified" style="margin-bottom:0.65rem;">Verified Purchasers</span>
      <h2 style="font-family:var(--font-serif);font-size:var(--text-xl);">Share Your Ritual Experience</h2>
      <p style="font-size:var(--text-sm);color:var(--color-ink-secondary);margin-top:0.4rem;">
        Sign in to write a 1–5 star verified purchase review and upload skin result photos for products you have ordered.
      </p>
      <a href="/login.html?next=${encodeURIComponent(window.location.pathname + window.location.search)}" class="btn btn-primary btn-sm" style="margin-top:1rem;">
        Sign In to Write a Review
      </a>
    `;
    return;
  }

  try {
    const dash = await apiRequest("/customer/reviews/");
    eligibleItems = dash.eligible_to_review || [];
  } catch {
    eligibleItems = [];
  }

  if (!eligibleItems.length) {
    box.innerHTML = `
      <span class="badge" style="margin-bottom:0.65rem;">Verified Purchase Policy</span>
      <h2 style="font-family:var(--font-serif);font-size:var(--text-xl);">No Unreviewed Purchases Available</h2>
      <p style="font-size:var(--text-sm);color:var(--color-ink-secondary);margin-top:0.4rem;">
        To guarantee authentic community feedback, only confirmed purchases that you haven't reviewed yet appear here. Once an order is confirmed, you can submit your review and photos right away.
      </p>
      <div style="display:flex;gap:0.65rem;flex-wrap:wrap;margin-top:1rem;">
        <a href="/orders.html" class="btn btn-outline btn-sm">View My Orders</a>
        <a href="/catalog.html" class="btn btn-primary btn-sm">Explore Formulations</a>
      </div>
    `;
    return;
  }

  const preselectSlug = filterState.product;
  const defaultEligible =
    eligibleItems.find((it) => it.product_slug === preselectSlug) || eligibleItems[0];

  box.innerHTML = `
    <span class="badge badge--verified" style="margin-bottom:0.5rem;">✓ Eligible Verified Purchase</span>
    <h2 style="font-family:var(--font-serif);font-size:var(--text-xl);margin-bottom:0.85rem;">Write a Verified Purchase Review</h2>

    <form id="submit-review-form" enctype="multipart/form-data">
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0.85rem;margin-bottom:0.85rem;">
        <div>
          <label for="rev-product-slug" style="display:block;font-size:var(--text-xs);font-weight:600;margin-bottom:0.3rem;">Purchased Formulation *</label>
          <select id="rev-product-slug" name="product_slug" class="reviews-select" style="width:100%;" required>
            ${eligibleItems
              .map(
                (it) => `
                <option value="${escapeHtml(it.product_slug)}" ${it.product_slug === defaultEligible.product_slug ? "selected" : ""}>
                  ${escapeHtml(`${it.brand_name} — ${it.product_name} (${it.order_number})`)}
                </option>`
              )
              .join("")}
          </select>
        </div>

        <div>
          <span style="display:block;font-size:var(--text-xs);font-weight:600;margin-bottom:0.3rem;">Your Rating *</span>
          <div class="star-picker" id="rev-star-picker" role="radiogroup" aria-label="Star rating">
            ${[1, 2, 3, 4, 5]
              .map(
                (n) =>
                  `<button type="button" class="star-picker__btn${n <= selectedRating ? " is-lit" : ""}" data-pick-star="${n}" aria-label="${n} stars">★</button>`
              )
              .join("")}
          </div>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:2fr 1fr;gap:0.85rem;margin-bottom:0.85rem;">
        <div>
          <label for="rev-title" style="display:block;font-size:var(--text-xs);font-weight:600;margin-bottom:0.3rem;">Review Headline *</label>
          <input id="rev-title" name="title" class="reviews-select" style="width:100%;background:#fff;" maxlength="160" placeholder="e.g. Noticeably calmer barrier within a week" required />
        </div>
        <div>
          <label for="rev-skin-ctx" style="display:block;font-size:var(--text-xs);font-weight:600;margin-bottom:0.3rem;">Skin / Hair Context</label>
          <input id="rev-skin-ctx" name="skin_type_context" class="reviews-select" style="width:100%;background:#fff;" maxlength="40" placeholder="e.g. Dry & Sensitive" />
        </div>
      </div>

      <div style="margin-bottom:0.85rem;">
        <label for="rev-comment" style="display:block;font-size:var(--text-xs);font-weight:600;margin-bottom:0.3rem;">Your Detailed Experience (min 10 chars) *</label>
        <textarea id="rev-comment" name="comment" rows="3" class="reviews-select" style="width:100%;background:#fff;resize:vertical;" minlength="10" maxlength="3000" placeholder="Describe texture, absorption, scent, and how it performed in your routine…" required></textarea>
      </div>

      <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.85rem;">
        <div>
          <label for="rev-photos" style="display:block;font-size:var(--text-xs);font-weight:600;margin-bottom:0.25rem;">Upload Photos (Optional, up to 4 JPEG/PNG/WebP)</label>
          <input type="file" id="rev-photos" name="images" accept="image/jpeg,image/png,image/webp" multiple style="font-size:var(--text-xs);" />
          <div class="photo-preview-strip" id="rev-photo-previews"></div>
        </div>
        <button type="submit" class="btn btn-primary" id="rev-submit-btn">Submit Verified Review</button>
      </div>
    </form>
  `;

  const starPicker = box.querySelector("#rev-star-picker");
  starPicker?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-pick-star]");
    if (!btn) return;
    selectedRating = Number(btn.getAttribute("data-pick-star")) || 5;
    starPicker.querySelectorAll(".star-picker__btn").forEach((b) => {
      b.classList.toggle("is-lit", Number(b.getAttribute("data-pick-star")) <= selectedRating);
    });
  });

  const fileInput = box.querySelector("#rev-photos");
  const previewStrip = box.querySelector("#rev-photo-previews");
  fileInput?.addEventListener("change", () => {
    if (!previewStrip) return;
    previewStrip.innerHTML = "";
    const files = Array.from(fileInput.files || []).slice(0, 4);
    files.forEach((file) => {
      const img = document.createElement("img");
      img.className = "photo-preview-thumb";
      img.alt = file.name;
      img.src = URL.createObjectURL(file);
      previewStrip.appendChild(img);
    });
  });

  box.querySelector("#submit-review-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const submitBtn = box.querySelector("#rev-submit-btn");
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Submitting Review…";
    }

    const fd = new FormData();
    fd.append("product_slug", form.product_slug.value);
    fd.append("rating", String(selectedRating));
    fd.append("title", form.title.value.trim());
    fd.append("comment", form.comment.value.trim());
    fd.append("skin_type_context", form.skin_type_context.value.trim());

    const files = Array.from(fileInput?.files || []);
    if (files.length > 4) {
      showToast("Please select up to 4 photos maximum.", "error");
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = "Submit Verified Review";
      }
      return;
    }
    files.forEach((f) => fd.append("images", f));

    try {
      const res = await apiRequest("/reviews/", { method: "POST", body: fd });
      showToast(res.message, "success");
      await renderComposerBox(user);
      await loadReviews();
    } catch (err) {
      showToast(err.message || "Could not submit review.", "error");
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = "Submit Verified Review";
      }
    }
  });
}

function renderReviewsFeed(reviews = []) {
  const grid = document.getElementById("reviews-feed-grid");
  if (!grid) return;

  if (!reviews.length) {
    grid.innerHTML = `
      <div class="empty-bag-box" style="grid-column:1 / -1;text-align:center;padding:3rem 1.5rem;">
        <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">No Matching Reviews Found</h2>
        <p class="section-subtitle" style="margin-inline:auto;margin-top:0.4rem;">
          Try clearing one of your active star or formulation filters to view more client impressions.
        </p>
      </div>
    `;
    return;
  }

  grid.innerHTML = reviews
    .map(
      (rev) => `
      <article class="community-review-card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
          <div style="display:flex;align-items:center;gap:0.55rem;">
            <span style="color:var(--color-gold);letter-spacing:0.06em;">${escapeHtml(formatRatingStars(rev.rating))}</span>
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

        <a class="community-review-card__product" href="/product.html?slug=${encodeURIComponent(rev.product_slug)}">
          ${escapeHtml(`${rev.brand_name} — ${rev.product_name}`)} →
        </a>

        <h3 style="font-size:var(--text-md);font-weight:600;">${escapeHtml(rev.title)}</h3>
        <p style="font-size:var(--text-sm);color:var(--color-ink-secondary);line-height:1.65;flex:1;">
          ${escapeHtml(rev.comment)}
        </p>

        ${
          rev.images?.length
            ? `<div class="community-review-card__photos">
                ${rev.images
                  .map(
                    (img) =>
                      `<a href="${escapeHtml(safeUrl(img.image_url))}" target="_blank" rel="noopener noreferrer">
                         <img class="community-review-card__photo" src="${escapeHtml(safeUrl(img.image_url))}" alt="Client review photo" loading="lazy" />
                       </a>`
                  )
                  .join("")}
               </div>`
            : ""
        }

        <div style="display:flex;justify-content:space-between;align-items:center;padding-top:0.65rem;border-top:1px solid var(--color-border);font-size:var(--text-xs);">
          <div>
            <strong>${escapeHtml(rev.author_name)}</strong>
            ${
              rev.skin_type_context
                ? `<span style="color:var(--color-ink-muted);"> • ${escapeHtml(rev.skin_type_context)}</span>`
                : ""
            }
          </div>

          <button
            type="button"
            class="helpful-chip${rev.viewer_voted_helpful ? " is-voted" : ""}"
            data-helpful-id="${escapeHtml(rev.id)}"
          >
            <span>Helpful</span>
            <span data-count>(${Number(rev.helpful_count || 0)})</span>
          </button>
        </div>
      </article>
    `
    )
    .join("");
}

async function loadReviews() {
  const qs = new URLSearchParams();
  if (filterState.product) qs.set("product", filterState.product);
  if (filterState.rating) qs.set("rating", filterState.rating);
  if (filterState.verified_only) qs.set("verified_only", "1");
  if (filterState.with_photos) qs.set("with_photos", "1");
  if (filterState.sort) qs.set("sort", filterState.sort);

  try {
    const res = await apiRequest(`/reviews/?${qs.toString()}`);
    renderSummaryCard(res.summary || {});
    renderReviewsFeed(res.results || []);
  } catch (err) {
    showToast(err.message || "Could not load reviews.", "error");
  }
}

async function populateProductFilterDropdown() {
  const sel = document.getElementById("filter-product-slug");
  if (!sel) return;
  try {
    const res = await apiRequest("/catalog/products/?page_size=30");
    (res.results || []).forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.slug;
      opt.textContent = `${p.brand_name || p.brand?.name || ""} — ${p.name}`;
      if (p.slug === filterState.product) opt.selected = true;
      sel.appendChild(opt);
    });
  } catch {
    // ignore
  }
}

async function initReviewsPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  const starSel = document.getElementById("filter-star-rating");
  if (starSel && filterState.rating) starSel.value = filterState.rating;

  await Promise.all([
    populateProductFilterDropdown(),
    renderComposerBox(st.user),
    loadReviews(),
  ]);

  document.getElementById("filter-product-slug")?.addEventListener("change", (e) => {
    filterState.product = e.target.value;
    loadReviews();
  });
  document.getElementById("filter-star-rating")?.addEventListener("change", (e) => {
    filterState.rating = e.target.value;
    loadReviews();
  });
  document.getElementById("filter-verified-only")?.addEventListener("change", (e) => {
    filterState.verified_only = e.target.checked;
    loadReviews();
  });
  document.getElementById("filter-photos-only")?.addEventListener("change", (e) => {
    filterState.with_photos = e.target.checked;
    loadReviews();
  });
  document.getElementById("filter-sort")?.addEventListener("change", (e) => {
    filterState.sort = e.target.value;
    loadReviews();
  });

  document.getElementById("reviews-feed-grid")?.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-helpful-id]");
    if (!btn) return;
    if (!store.getState().user) {
      showToast("Please sign in to mark reviews as helpful.", "info");
      return;
    }
    const revId = btn.getAttribute("data-helpful-id");
    btn.disabled = true;
    try {
      const res = await apiRequest(`/reviews/${encodeURIComponent(revId)}/helpful/`, {
        method: "POST",
      });
      btn.classList.toggle("is-voted", Boolean(res.voted_helpful));
      const countEl = btn.querySelector("[data-count]");
      if (countEl) countEl.textContent = `(${Number(res.helpful_count || 0)})`;
    } catch (err) {
      showToast(err.message || "Could not update helpful vote.", "error");
    } finally {
      btn.disabled = false;
    }
  });
}

document.addEventListener("DOMContentLoaded", initReviewsPage);
