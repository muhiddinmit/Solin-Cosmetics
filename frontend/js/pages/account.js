/**
 * Solin Cosmetics — Customer Dashboard Controller (Vanilla ES6+)
 * Manages personal profile, beauty preferences, avatar uploads, saved addresses,
 * order history, product reviews, recently viewed products, password security, & sign-out.
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { createProductCardElement } from "../components/product-card.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, observeReveals, safeUrl } from "../core/dom.js";
import { formatKrw, formatRatingStars } from "../core/formatters.js";
import { store } from "../core/store.js";

const SKIN_TYPES = ["", "DRY", "OILY", "COMBINATION", "SENSITIVE", "NORMAL", "ACNE_PRONE", "MATURE"];
const HAIR_TYPES = ["", "STRAIGHT", "WAVY", "CURLY", "COILY", "DAMAGED", "COLOR_TREATED", "FINE", "DRY_SCALP"];

let activeTab = new URLSearchParams(window.location.search).get("tab") || "profile";
let currentUser = null;

function renderBannerHtml(u) {
  const avatarUrl = u.profile?.avatar_url;
  const initials = (u.first_name?.[0] || u.email?.[0] || "S").toUpperCase();
  return `
    <section class="account-banner">
      <div class="account-banner__identity">
        <div class="account-avatar" id="banner-avatar">
          ${
            avatarUrl
              ? `<img src="${escapeHtml(safeUrl(avatarUrl))}" alt="${escapeHtml(u.full_name)}" style="width:100%;height:100%;object-fit:cover;" />`
              : escapeHtml(initials)
          }
        </div>
        <div>
          <span class="eyebrow" style="margin-bottom:2px;">Solin Member Atelier</span>
          <h1 style="font-family:var(--font-serif);font-size:var(--text-2xl);line-height:1.15;">${escapeHtml(u.full_name)}</h1>
          <div style="display:flex;flex-wrap:wrap;align-items:center;gap:0.5rem;font-size:var(--text-xs);color:var(--color-ink-secondary);margin-top:4px;">
            <span>${escapeHtml(u.email)}</span>
            ${
              u.is_email_verified
                ? `<span class="badge badge--verified">✓ Verified Email</span>`
                : `<button type="button" id="resend-verify-btn" class="badge badge--sale" style="cursor:pointer;">Unverified — Click to Resend Link</button>`
            }
            ${(u.social_providers || [])
              .map((p) => `<span class="badge">${escapeHtml(p)} Linked</span>`)
              .join("")}
          </div>
        </div>
      </div>

      <div style="display:flex;gap:0.6rem;flex-wrap:wrap;">
        <a href="/wishlist.html" class="btn btn-outline btn-sm">Saved Wishlist</a>
        <a href="/orders.html" class="btn btn-outline btn-sm">Track Orders</a>
        <button type="button" class="btn btn-primary btn-sm" id="account-logout-btn">Sign Out</button>
      </div>
    </section>
  `;
}

async function renderProfilePane(pane) {
  const u = currentUser;
  const p = u.profile || {};

  pane.innerHTML = `
    <div class="account-card">
      <h2 class="account-card__title">Personal Profile &amp; Beauty Preferences</h2>
      <p style="font-size:var(--text-xs);color:var(--color-ink-muted);margin-bottom:1.25rem;">
        Your skin and hair attributes personalize Homepage recommendations and AI Beauty Advisor consultations.
      </p>

      <div style="display:flex;flex-wrap:wrap;align-items:center;gap:0.85rem;padding-bottom:1.25rem;margin-bottom:1.25rem;border-bottom:1px solid var(--color-border);">
        <label class="btn btn-outline btn-sm" style="cursor:pointer;">
          Upload Avatar Photo
          <input type="file" id="avatar-file-input" accept="image/*" hidden />
        </label>
        ${
          p.avatar_url
            ? `<button type="button" class="btn btn-outline btn-sm" id="remove-avatar-btn" style="color:var(--color-sale);">Remove Photo</button>`
            : ""
        }
      </div>

      <form id="profile-edit-form">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1rem;">
          <div class="auth-field">
            <label for="pf-first">First Name</label>
            <input class="auth-input" id="pf-first" name="first_name" value="${escapeHtml(u.first_name || "")}" required />
          </div>
          <div class="auth-field">
            <label for="pf-last">Last Name</label>
            <input class="auth-input" id="pf-last" name="last_name" value="${escapeHtml(u.last_name || "")}" />
          </div>
          <div class="auth-field">
            <label for="pf-phone">Phone Number</label>
            <input class="auth-input" id="pf-phone" name="phone_number" value="${escapeHtml(u.phone_number || "")}" />
          </div>
          <div class="auth-field">
            <label for="pf-dob">Date of Birth</label>
            <input class="auth-input" type="date" id="pf-dob" name="date_of_birth" value="${escapeHtml(p.date_of_birth || "")}" />
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1rem;">
          <div class="auth-field">
            <label for="pf-skin">Skin Type</label>
            <select class="auth-select" id="pf-skin" name="skin_type">
              ${SKIN_TYPES.map(
                (code) =>
                  `<option value="${code}" ${(p.skin_type || "") === code ? "selected" : ""}>${
                    code ? code.replace("_", " ") : "Select skin type…"
                  }</option>`
              ).join("")}
            </select>
          </div>
          <div class="auth-field">
            <label for="pf-hair">Hair &amp; Scalp Type</label>
            <select class="auth-select" id="pf-hair" name="hair_type">
              ${HAIR_TYPES.map(
                (code) =>
                  `<option value="${code}" ${(p.hair_type || "") === code ? "selected" : ""}>${
                    code ? code.replace("_", " ") : "Select hair type…"
                  }</option>`
              ).join("")}
            </select>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1rem;">
          <div class="auth-field">
            <label for="pf-concerns">Primary Concerns (comma-separated)</label>
            <input class="auth-input" id="pf-concerns" name="skin_concerns" value="${escapeHtml((p.skin_concerns || []).join(", "))}" placeholder="Dehydration, Redness, Pores" />
          </div>
          <div class="auth-field">
            <label for="pf-allergies">Ingredients to Avoid (comma-separated)</label>
            <input class="auth-input" id="pf-allergies" name="ingredient_allergies" value="${escapeHtml((p.ingredient_allergies || []).join(", "))}" placeholder="Essential oils, Alcohol" />
          </div>
        </div>

        <label style="display:inline-flex;align-items:center;gap:0.5rem;font-size:var(--text-xs);margin-bottom:1.25rem;cursor:pointer;">
          <input type="checkbox" name="marketing_opt_in" ${p.marketing_opt_in ? "checked" : ""} />
          <span>Receive seasonal launches and private member promotions</span>
        </label>

        <div>
          <button type="submit" class="btn btn-primary">Save Profile Changes</button>
        </div>
      </form>
    </div>
  `;

  pane.querySelector("#avatar-file-input")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("avatar", file);
    try {
      const res = await apiRequest("/customer/profile/avatar/", {
        method: "POST",
        body: fd,
      });
      currentUser = res.user;
      store.setUser(currentUser);
      showToast("Profile photo updated.", "success");
      renderAccountWorkspace();
    } catch (err) {
      showToast(err.message || "Could not upload avatar.", "error");
    }
  });

  pane.querySelector("#remove-avatar-btn")?.addEventListener("click", async () => {
    try {
      const res = await apiRequest("/customer/profile/avatar/", { method: "DELETE" });
      currentUser = res.user;
      store.setUser(currentUser);
      showToast("Profile photo removed.", "info");
      renderAccountWorkspace();
    } catch (err) {
      showToast(err.message || "Could not remove photo.", "error");
    }
  });

  pane.querySelector("#profile-edit-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    const splitCsv = (str) =>
      str
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean);
    try {
      const res = await apiRequest("/customer/profile/", {
        method: "PATCH",
        body: {
          first_name: f.first_name.value.trim(),
          last_name: f.last_name.value.trim(),
          phone_number: f.phone_number.value.trim(),
          date_of_birth: f.date_of_birth.value || "",
          skin_type: f.skin_type.value,
          hair_type: f.hair_type.value,
          skin_concerns: splitCsv(f.skin_concerns.value),
          ingredient_allergies: splitCsv(f.ingredient_allergies.value),
          marketing_opt_in: Boolean(f.marketing_opt_in.checked),
        },
      });
      currentUser = res.user;
      store.setUser(currentUser);
      showToast(res.message, "success");
      renderAccountWorkspace();
    } catch (err) {
      showToast(err.message || "Could not update profile.", "error");
    }
  });
}

async function renderAddressesPane(pane) {
  pane.innerHTML = `<div class="skeleton" style="height:220px;"></div>`;
  const res = await apiRequest("/customer/addresses/");
  const addresses = res.addresses || [];

  pane.innerHTML = `
    <div class="account-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1.25rem;">
        <h2 class="account-card__title" style="margin:0;">Saved Addresses</h2>
        <button type="button" class="btn btn-primary btn-sm" id="toggle-new-addr-btn">+ Add Address</button>
      </div>

      <form id="new-addr-form" hidden style="padding:1.25rem;border:1px solid var(--color-border);border-radius:var(--radius-md);background:var(--color-surface-soft);margin-bottom:1.5rem;">
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:0.85rem;">
          <div class="auth-field"><label>Label (e.g. Home, Office)</label><input class="auth-input" name="label" value="Home" required /></div>
          <div class="auth-field"><label>Recipient Name *</label><input class="auth-input" name="recipient_name" value="${escapeHtml(currentUser.full_name)}" required /></div>
          <div class="auth-field"><label>Phone Number *</label><input class="auth-input" name="phone_number" value="${escapeHtml(currentUser.phone_number || "")}" required /></div>
          <div class="auth-field"><label>Country Code *</label><input class="auth-input" name="country_code" value="KR" maxlength="2" required /></div>
          <div class="auth-field"><label>City *</label><input class="auth-input" name="city" required /></div>
          <div class="auth-field"><label>Postal Code *</label><input class="auth-input" name="postal_code" required /></div>
        </div>
        <div class="auth-field"><label>Street Address *</label><input class="auth-input" name="street_address_1" required /></div>
        <div class="auth-field"><label>Suite / Apartment (Optional)</label><input class="auth-input" name="street_address_2" /></div>
        <label style="display:inline-flex;align-items:center;gap:0.5rem;font-size:var(--text-xs);margin-bottom:1rem;cursor:pointer;">
          <input type="checkbox" name="is_default_shipping" checked />
          <span>Set as default shipping address</span>
        </label>
        <div><button type="submit" class="btn btn-primary btn-sm">Save Address</button></div>
      </form>

      <div class="address-cards-grid" id="addr-cards-list">
        ${
          addresses.length
            ? addresses
                .map(
                  (a) => `
                <article class="address-box" data-addr-id="${escapeHtml(a.id)}">
                  <div>
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.4rem;">
                      <strong>${escapeHtml(a.label)}</strong>
                      ${a.is_default_shipping ? `<span class="badge badge--verified">Default</span>` : ""}
                    </div>
                    <div style="font-size:var(--text-sm);color:var(--color-ink-secondary);">
                      ${escapeHtml(a.recipient_name)} (${escapeHtml(a.phone_number)})<br/>
                      ${escapeHtml(a.street_address_1)} ${escapeHtml(a.street_address_2 || "")}<br/>
                      ${escapeHtml(a.city)} ${escapeHtml(a.postal_code)}, ${escapeHtml(a.country_code)}
                    </div>
                  </div>
                  <div style="display:flex;gap:0.65rem;font-size:var(--text-xs);">
                    ${
                      !a.is_default_shipping
                        ? `<button type="button" data-make-default style="color:var(--color-accent);font-weight:600;">Make Default</button>`
                        : ""
                    }
                    <button type="button" data-delete-addr style="color:var(--color-sale);">Delete</button>
                  </div>
                </article>
              `
                )
                .join("")
            : `<p style="color:var(--color-ink-muted);grid-column:1/-1;">No saved addresses yet.</p>`
        }
      </div>
    </div>
  `;

  pane.querySelector("#toggle-new-addr-btn")?.addEventListener("click", () => {
    const f = pane.querySelector("#new-addr-form");
    if (f) f.hidden = !f.hidden;
  });

  pane.querySelector("#new-addr-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      await apiRequest("/customer/addresses/", {
        method: "POST",
        body: {
          label: f.label.value.trim(),
          recipient_name: f.recipient_name.value.trim(),
          phone_number: f.phone_number.value.trim(),
          country_code: f.country_code.value.trim().toUpperCase(),
          city: f.city.value.trim(),
          postal_code: f.postal_code.value.trim(),
          street_address_1: f.street_address_1.value.trim(),
          street_address_2: f.street_address_2.value.trim(),
          is_default_shipping: Boolean(f.is_default_shipping.checked),
        },
      });
      showToast("Address saved.", "success");
      renderAddressesPane(pane);
    } catch (err) {
      showToast(err.message || "Could not save address.", "error");
    }
  });

  pane.querySelector("#addr-cards-list")?.addEventListener("click", async (e) => {
    const box = e.target.closest("[data-addr-id]");
    if (!box) return;
    const id = box.dataset.addrId;

    if (e.target.closest("[data-make-default]")) {
      try {
        await apiRequest(`/customer/addresses/${id}/`, {
          method: "PATCH",
          body: { is_default_shipping: true },
        });
        showToast("Default shipping address updated.", "success");
        renderAddressesPane(pane);
      } catch (err) {
        showToast(err.message || "Could not update address.", "error");
      }
    } else if (e.target.closest("[data-delete-addr]")) {
      if (!window.confirm("Delete this saved address?")) return;
      try {
        await apiRequest(`/customer/addresses/${id}/`, { method: "DELETE" });
        showToast("Address deleted.", "info");
        renderAddressesPane(pane);
      } catch (err) {
        showToast(err.message || "Could not delete address.", "error");
      }
    }
  });
}

async function renderOrdersSummaryPane(pane) {
  pane.innerHTML = `<div class="skeleton" style="height:200px;"></div>`;
  const res = await apiRequest("/orders/");
  const orders = res.results || [];

  pane.innerHTML = `
    <div class="account-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1.25rem;">
        <h2 class="account-card__title" style="margin:0;">Recent Orders</h2>
        <a href="/orders.html" class="btn btn-outline btn-sm">Full Tracking Console →</a>
      </div>

      ${
        orders.length
          ? `<div style="display:flex;flex-direction:column;gap:0.75rem;">
              ${orders
                .slice(0, 8)
                .map(
                  (o) => `
                  <a href="/orders.html?order=${encodeURIComponent(o.order_number)}" class="address-box" style="flex-direction:row;align-items:center;">
                    <div>
                      <strong>${escapeHtml(o.order_number)}</strong>
                      <div style="font-size:var(--text-xs);color:var(--color-ink-muted);">
                        ${new Date(o.created_at).toLocaleDateString()} • ${Number(o.item_count)} items
                      </div>
                    </div>
                    <div style="text-align:right;">
                      <span class="badge">${escapeHtml(o.status.replace(/_/g, " "))}</span>
                      <div style="font-weight:700;margin-top:4px;font-variant-numeric:tabular-nums;">${escapeHtml(formatKrw(o.grand_total))}</div>
                    </div>
                  </a>
                `
                )
                .join("")}
            </div>`
          : `<p style="color:var(--color-ink-muted);">You haven't placed any orders yet.</p>`
      }
    </div>
  `;
}

async function renderReviewsPane(pane) {
  pane.innerHTML = `<div class="skeleton" style="height:200px;"></div>`;
  const res = await apiRequest("/customer/reviews/");
  const reviews = res.reviews || [];
  const eligible = res.eligible_to_review || [];

  pane.innerHTML = `
    ${
      eligible.length
        ? `<div class="account-card">
            <h2 class="account-card__title">Eligible Verified Purchases to Review</h2>
            <div style="display:flex;flex-direction:column;gap:0.65rem;">
              ${eligible
                .map(
                  (it) => `
                  <div class="address-box" style="flex-direction:row;align-items:center;">
                    <div>
                      <strong>${escapeHtml(it.product_name)}</strong>
                      <div style="font-size:var(--text-xs);color:var(--color-ink-muted);">Order ${escapeHtml(it.order_number)}</div>
                    </div>
                    <a href="/reviews.html?product=${encodeURIComponent(it.product_slug)}" class="btn btn-primary btn-sm">Write Verified Review</a>
                  </div>
                `
                )
                .join("")}
            </div>
          </div>`
        : ""
    }

    <div class="account-card">
      <h2 class="account-card__title">My Product Reviews</h2>
      ${
        reviews.length
          ? `<div style="display:flex;flex-direction:column;gap:0.85rem;">
              ${reviews
                .map(
                  (r) => `
                  <article class="address-box">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                      <a href="/product.html?slug=${encodeURIComponent(r.product_slug)}" style="font-weight:600;">${escapeHtml(r.product_name)}</a>
                      <span class="badge">${escapeHtml(r.moderation_status)}</span>
                    </div>
                    <div style="color:var(--color-gold);">${escapeHtml(formatRatingStars(r.rating))}</div>
                    <strong>${escapeHtml(r.title)}</strong>
                    <p style="font-size:var(--text-sm);color:var(--color-ink-secondary);">${escapeHtml(r.comment)}</p>
                  </article>
                `
                )
                .join("")}
            </div>`
          : `<p style="color:var(--color-ink-muted);">You haven't submitted any reviews yet.</p>`
      }
    </div>
  `;
}

async function renderRecentViewsPane(pane) {
  pane.innerHTML = `<div class="skeleton" style="height:240px;"></div>`;
  const res = await apiRequest("/customer/recently-viewed/");
  const products = res.products || [];

  pane.innerHTML = `
    <div class="account-card">
      <h2 class="account-card__title">Recently Viewed Formulations</h2>
      <div class="product-grid" id="account-recent-grid" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr));"></div>
    </div>
  `;

  const grid = pane.querySelector("#account-recent-grid");
  if (!products.length) {
    grid.innerHTML = `<p style="color:var(--color-ink-muted);grid-column:1/-1;">Products you explore in the catalog will appear here.</p>`;
    return;
  }
  products.forEach((p) => grid.appendChild(createProductCardElement(p)));
  observeReveals(grid);
}

function renderSecurityPane(pane) {
  pane.innerHTML = `
    <div class="account-card">
      <h2 class="account-card__title">Password &amp; Account Security</h2>
      <form id="change-pw-form" style="max-width:440px;">
        <div class="auth-field">
          <label for="cur-pw">Current Password</label>
          <input class="auth-input" type="password" id="cur-pw" name="current_password" required />
        </div>
        <div class="auth-field">
          <label for="new-pw">New Password (8+ characters)</label>
          <input class="auth-input" type="password" id="new-pw" name="new_password" minlength="8" required />
        </div>
        <div class="auth-field">
          <label for="new-pw-c">Confirm New Password</label>
          <input class="auth-input" type="password" id="new-pw-c" name="new_password_confirm" minlength="8" required />
        </div>
        <button type="submit" class="btn btn-primary">Update Password</button>
      </form>
    </div>
  `;

  pane.querySelector("#change-pw-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      const res = await apiRequest("/auth/password/change/", {
        method: "POST",
        body: {
          current_password: f.current_password.value,
          new_password: f.new_password.value,
          new_password_confirm: f.new_password_confirm.value,
        },
      });
      f.reset();
      showToast(res.message, "success");
    } catch (err) {
      showToast(err.message || "Could not update password.", "error");
    }
  });
}

async function switchTab(tab) {
  activeTab = tab;
  document.querySelectorAll(".account-nav__btn[data-tab]").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.tab === tab);
  });
  const pane = document.getElementById("account-pane");
  if (!pane) return;

  try {
    if (tab === "addresses") await renderAddressesPane(pane);
    else if (tab === "orders") await renderOrdersSummaryPane(pane);
    else if (tab === "reviews") await renderReviewsPane(pane);
    else if (tab === "recent") await renderRecentViewsPane(pane);
    else if (tab === "security") renderSecurityPane(pane);
    else await renderProfilePane(pane);
  } catch (err) {
    showToast(err.message || "Unable to load section.", "error");
  }
}

function renderAccountWorkspace() {
  const root = document.getElementById("account-root");
  if (!root || !currentUser) return;

  root.innerHTML = `
    ${renderBannerHtml(currentUser)}

    <div class="account-grid">
      <nav class="account-nav" aria-label="Account Sections">
        <button type="button" class="account-nav__btn" data-tab="profile">Profile &amp; Beauty</button>
        <button type="button" class="account-nav__btn" data-tab="addresses">Saved Addresses</button>
        <button type="button" class="account-nav__btn" data-tab="orders">Order History</button>
        <button type="button" class="account-nav__btn" data-tab="reviews">My Reviews</button>
        <button type="button" class="account-nav__btn" data-tab="recent">Recently Viewed</button>
        <button type="button" class="account-nav__btn" data-tab="security">Password &amp; Security</button>
      </nav>

      <div id="account-pane"></div>
    </div>
  `;

  root.querySelector(".account-nav")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tab]");
    if (btn) switchTab(btn.dataset.tab);
  });

  root.querySelector("#resend-verify-btn")?.addEventListener("click", async () => {
    try {
      const res = await apiRequest("/auth/email/resend/", { method: "POST" });
      showToast(res.message, "success");
    } catch (err) {
      showToast(err.message || "Could not resend verification email.", "error");
    }
  });

  root.querySelector("#account-logout-btn")?.addEventListener("click", async () => {
    try {
      await apiRequest("/auth/logout/", { method: "POST" });
    } catch {
      // ignore
    }
    store.setUser(null);
    window.location.href = "/index.html";
  });

  switchTab(activeTab);
}

async function initAccountPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  if (!st.user) {
    window.location.replace(`/login.html?next=${encodeURIComponent("/account.html")}`);
    return;
  }

  currentUser = st.user;
  renderAccountWorkspace();
}

document.addEventListener("DOMContentLoaded", initAccountPage);
