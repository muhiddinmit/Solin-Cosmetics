/**
 * Solin Cosmetics — Secure Checkout Controller (Vanilla ES6+)
 * Calls `/api/v1/checkout/preview/` and `/api/v1/checkout/orders/`.
 * Every price, discount, shipping fee, and stock lock is validated on the backend.
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import {
  formatApproxUzs,
  formatKrw,
  shouldShowSecondaryCurrency,
} from "../core/formatters.js";
import { store } from "../core/store.js";

let previewData = null;
let savedAddresses = [];
let customerInfo = {};
let selectedShipping = "STANDARD";
let selectedPayment = "CARD";
let couponCode = "";

function fillAddressFields(addr) {
  const form = document.getElementById("checkout-form");
  if (!form || !addr) return;
  form.recipient_name.value = addr.recipient_name || customerInfo.full_name || "";
  form.recipient_phone.value = addr.phone_number || customerInfo.phone_number || "";
  form.country_code.value = addr.country_code || "KR";
  form.city.value = addr.city || "";
  form.state_province.value = addr.state_province || "";
  form.postal_code.value = addr.postal_code || "";
  form.street_address_1.value = addr.street_address_1 || "";
  form.street_address_2.value = addr.street_address_2 || "";
  form.delivery_notes.value = addr.delivery_notes || "";
}

function renderSummarySidebar() {
  const box = document.getElementById("checkout-summary-box");
  if (!box || !previewData) return;

  const showUzs = shouldShowSecondaryCurrency();
  const s = previewData;

  box.innerHTML = `
    <h2 class="summary-card__heading">Order Summary</h2>

    <div style="display:flex;flex-direction:column;gap:0.75rem;margin-bottom:1rem;max-height:260px;overflow-y:auto;">
      ${s.items
        .map(
          (item) => `
          <div style="display:flex;align-items:center;gap:0.75rem;font-size:var(--text-xs);">
            ${
              item.thumbnail_url
                ? `<img src="${escapeHtml(safeUrl(item.thumbnail_url))}" alt="${escapeHtml(item.product_name)}" style="width:48px;height:60px;border-radius:6px;object-fit:cover;flex-shrink:0;" />`
                : `<div style="width:48px;height:60px;border-radius:6px;background:var(--color-surface-soft);flex-shrink:0;"></div>`
            }
            <div style="flex:1;min-width:0;">
              <div style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(item.product_name)}</div>
              <div style="color:var(--color-ink-muted);">${escapeHtml(item.variant_name)} × ${Number(item.quantity)}</div>
            </div>
            <div style="font-weight:600;font-variant-numeric:tabular-nums;">${escapeHtml(formatKrw(item.line_total))}</div>
          </div>
        `
        )
        .join("")}
    </div>

    ${
      s.coupon_code
        ? `<div class="applied-coupon-pill">
            <span>Code: ${escapeHtml(s.coupon_code)}</span>
            <button type="button" id="chk-remove-coupon">Remove ✕</button>
          </div>`
        : `<div class="coupon-row">
            <input type="text" id="chk-coupon-input" placeholder="Discount code" value="${escapeHtml(couponCode)}" />
            <button type="button" class="btn btn-outline btn-sm" id="chk-apply-coupon">Apply</button>
          </div>`
    }

    <div class="summary-lines">
      <div class="summary-line">
        <span>Subtotal (${Number(s.item_count)} items)</span>
        <strong>${escapeHtml(formatKrw(s.subtotal_amount))}</strong>
      </div>
      ${
        Number(s.discount_amount) > 0
          ? `<div class="summary-line summary-line--discount">
              <span>Discount (${escapeHtml(s.coupon_code)})</span>
              <span>−${escapeHtml(formatKrw(s.discount_amount))}</span>
            </div>`
          : ""
      }
      <div class="summary-line">
        <span>Shipping (${s.shipping_method === "EXPRESS" ? "Express" : "Standard"})</span>
        <span>${Number(s.shipping_fee) === 0 ? "Complimentary" : escapeHtml(formatKrw(s.shipping_fee))}</span>
      </div>
    </div>

    <div class="summary-total-row">
      <span style="font-weight:600;">Total Due</span>
      <div>
        <div class="summary-total__krw">${escapeHtml(formatKrw(s.grand_total))}</div>
        ${
          showUzs
            ? `<span class="summary-total__uzs">${escapeHtml(formatApproxUzs(s.grand_total, s.exchange_rate_uzs))}</span>`
            : ""
        }
      </div>
    </div>

    <button type="submit" form="checkout-form" class="btn btn-primary" id="place-order-btn" style="width:100%;">
      Confirm Order &amp; Reserve Stock
    </button>

    <p style="font-size:0.72rem;color:var(--color-ink-muted);text-align:center;margin-top:0.8rem;">
      Payment credentials are processed exclusively by official gateways (Stripe / PayPal / Toss). We never store raw card numbers or CVV.
    </p>
  `;

  box.querySelector("#chk-apply-coupon")?.addEventListener("click", async () => {
    const val = box.querySelector("#chk-coupon-input")?.value.trim();
    if (!val) return;
    couponCode = val.toUpperCase();
    await refreshPreview({ announceCoupon: true });
  });

  box.querySelector("#chk-remove-coupon")?.addEventListener("click", async () => {
    couponCode = "";
    try {
      await apiRequest("/cart/coupon/", { method: "DELETE" });
    } catch {
      // ignore
    }
    await refreshPreview();
  });
}

function renderOrderConfirmation(order, paymentMethod) {
  const root = document.getElementById("checkout-root");
  if (!root) return;
  const showUzs = shouldShowSecondaryCurrency();

  root.innerHTML = `
    <section class="order-confirmation-card">
      <span class="badge badge--verified" style="margin-bottom:1rem;">✓ Inventory Reserved</span>
      <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Thank You, ${escapeHtml(order.recipient_name)}</h2>
      <p class="section-subtitle" style="margin-inline:auto;margin-top:0.5rem;">
        Your order <strong>${escapeHtml(order.order_number)}</strong> has been securely registered with backend-verified totals.
      </p>

      <div style="margin:1.75rem auto;max-width:460px;text-align:left;padding:1.25rem;border-radius:var(--radius-md);background:var(--color-surface-soft);font-size:var(--text-sm);">
        <div class="summary-line"><span>Order Number</span><strong>${escapeHtml(order.order_number)}</strong></div>
        <div class="summary-line" style="margin-top:0.4rem;"><span>Status</span><strong>${escapeHtml(order.status.replace(/_/g, " "))}</strong></div>
        <div class="summary-line" style="margin-top:0.4rem;"><span>Selected Gateway</span><strong>${escapeHtml(paymentMethod.replace(/_/g, " "))}</strong></div>
        <div class="summary-line" style="margin-top:0.4rem;">
          <span>Authoritative Total</span>
          <strong>${escapeHtml(formatKrw(order.grand_total))}${
            showUzs ? ` (${escapeHtml(formatApproxUzs(order.grand_total, order.exchange_rate_uzs_snapshot))})` : ""
          }</strong>
        </div>
      </div>

      <div style="display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
        <a href="/orders.html?order=${encodeURIComponent(order.order_number)}" class="btn btn-primary">
          View Order Details &amp; Tracking
        </a>
        <a href="/catalog.html" class="btn btn-outline">Continue Shopping</a>
      </div>
    </section>
  `;
}

function renderCheckoutLayout() {
  const root = document.getElementById("checkout-root");
  if (!root || !previewData) return;

  const defaultAddr =
    savedAddresses.find((a) => a.is_default_shipping) || savedAddresses[0] || null;

  root.innerHTML = `
    <div class="commerce-grid">
      <form id="checkout-form">
        <!-- 1. Customer & Shipping Information -->
        <section class="checkout-panel">
          <h2 class="checkout-panel__title">1. Customer &amp; Shipping Address</h2>

          ${
            savedAddresses.length
              ? `<div style="font-size:var(--text-xs);font-weight:600;color:var(--color-ink-muted);margin-bottom:0.5rem;">SAVED ADDRESSES</div>
                 <div class="saved-addresses-grid" id="saved-addr-grid">
                  ${savedAddresses
                    .map(
                      (a, idx) => `
                      <button type="button" class="saved-addr-card${defaultAddr?.id === a.id ? " is-selected" : ""}" data-addr-idx="${idx}">
                        <strong>${escapeHtml(a.label)}</strong> — ${escapeHtml(a.recipient_name)}<br/>
                        <span style="color:var(--color-ink-secondary);">${escapeHtml(a.street_address_1)}, ${escapeHtml(a.city)} ${escapeHtml(a.postal_code)}</span>
                      </button>
                    `
                    )
                    .join("")}
                 </div>`
              : ""
          }

          <div class="form-grid-2">
            <div class="form-field">
              <label for="recipient_name">Recipient Full Name *</label>
              <input class="form-input" id="recipient_name" name="recipient_name" required value="${escapeHtml(defaultAddr?.recipient_name || customerInfo.full_name || "")}" />
            </div>
            <div class="form-field">
              <label for="recipient_email">Order Confirmation Email *</label>
              <input class="form-input" id="recipient_email" name="recipient_email" type="email" required value="${escapeHtml(customerInfo.email || "")}" />
            </div>
          </div>

          <div class="form-grid-2">
            <div class="form-field">
              <label for="recipient_phone">Phone Number *</label>
              <input class="form-input" id="recipient_phone" name="recipient_phone" required value="${escapeHtml(defaultAddr?.phone_number || customerInfo.phone_number || "")}" placeholder="+82-10-1234-5678" />
            </div>
            <div class="form-field">
              <label for="country_code">Destination Country *</label>
              <select class="form-select" id="country_code" name="country_code">
                <option value="KR" ${(defaultAddr?.country_code || "KR") === "KR" ? "selected" : ""}>South Korea (KR)</option>
                <option value="UZ" ${defaultAddr?.country_code === "UZ" ? "selected" : ""}>Uzbekistan (UZ)</option>
                <option value="US" ${defaultAddr?.country_code === "US" ? "selected" : ""}>United States (US)</option>
                <option value="JP" ${defaultAddr?.country_code === "JP" ? "selected" : ""}>Japan (JP)</option>
                <option value="SG" ${defaultAddr?.country_code === "SG" ? "selected" : ""}>Singapore (SG)</option>
              </select>
            </div>
          </div>

          <div class="form-grid-2">
            <div class="form-field">
              <label for="city">City *</label>
              <input class="form-input" id="city" name="city" required value="${escapeHtml(defaultAddr?.city || "")}" placeholder="Seoul / Tashkent" />
            </div>
            <div class="form-field">
              <label for="postal_code">Postal Code *</label>
              <input class="form-input" id="postal_code" name="postal_code" required value="${escapeHtml(defaultAddr?.postal_code || "")}" placeholder="06021" />
            </div>
          </div>

          <div class="form-field">
            <label for="street_address_1">Street Address *</label>
            <input class="form-input" id="street_address_1" name="street_address_1" required value="${escapeHtml(defaultAddr?.street_address_1 || "")}" />
          </div>

          <div class="form-grid-2">
            <div class="form-field">
              <label for="street_address_2">Apartment / Suite (Optional)</label>
              <input class="form-input" id="street_address_2" name="street_address_2" value="${escapeHtml(defaultAddr?.street_address_2 || "")}" />
            </div>
            <div class="form-field">
              <label for="state_province">Province / District (Optional)</label>
              <input class="form-input" id="state_province" name="state_province" value="${escapeHtml(defaultAddr?.state_province || "")}" />
            </div>
          </div>

          <div class="form-field">
            <label for="delivery_notes">Delivery Instructions (Optional)</label>
            <textarea class="form-textarea" id="delivery_notes" name="delivery_notes" placeholder="Gate code, concierge instructions…">${escapeHtml(defaultAddr?.delivery_notes || "")}</textarea>
          </div>

          <label style="display:inline-flex;align-items:center;gap:0.5rem;font-size:var(--text-xs);cursor:pointer;">
            <input type="checkbox" name="save_address" ${savedAddresses.length === 0 ? "checked" : ""} />
            <span>Save this shipping address to my account</span>
          </label>
        </section>

        <!-- 2. Delivery Method -->
        <section class="checkout-panel">
          <h2 class="checkout-panel__title">2. Delivery Method</h2>
          <div class="radio-cards-stack" id="shipping-options-list">
            ${previewData.shipping_options
              .map(
                (opt) => `
                <label class="radio-card">
                  <span class="radio-card__left">
                    <input type="radio" name="shipping_method" value="${escapeHtml(opt.code)}" ${selectedShipping === opt.code ? "checked" : ""} />
                    <span><strong>${escapeHtml(opt.label)}</strong></span>
                  </span>
                  <strong>${opt.is_free ? "Complimentary" : escapeHtml(formatKrw(opt.fee))}</strong>
                </label>
              `
              )
              .join("")}
          </div>
        </section>

        <!-- 3. Payment Method Selection -->
        <section class="checkout-panel">
          <h2 class="checkout-panel__title">3. Payment Method</h2>
          <div class="radio-cards-stack">
            <label class="radio-card">
              <span class="radio-card__left">
                <input type="radio" name="payment_method" value="CARD" ${selectedPayment === "CARD" ? "checked" : ""} />
                <span>
                  <strong>Credit / Debit Card</strong>
                  <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Visa, Mastercard, AMEX via Stripe encrypted element</span>
                </span>
              </span>
              <span class="badge badge--verified">Card</span>
            </label>

            <label class="radio-card">
              <span class="radio-card__left">
                <input type="radio" name="payment_method" value="GOOGLE_PAY" ${selectedPayment === "GOOGLE_PAY" ? "checked" : ""} />
                <span>
                  <strong>Google Pay</strong>
                  <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Express tokenized wallet checkout</span>
                </span>
              </span>
              <span class="badge badge--verified">G Pay</span>
            </label>

            <label class="radio-card">
              <span class="radio-card__left">
                <input type="radio" name="payment_method" value="PAYPAL" ${selectedPayment === "PAYPAL" ? "checked" : ""} />
                <span>
                  <strong>PayPal</strong>
                  <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Official PayPal Orders v2 international wallet</span>
                </span>
              </span>
              <span class="badge">PayPal</span>
            </label>

            <label class="radio-card">
              <span class="radio-card__left">
                <input type="radio" name="payment_method" value="TOSS" ${selectedPayment === "TOSS" ? "checked" : ""} />
                <span>
                  <strong>Toss Payments</strong>
                  <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Korean domestic cards &amp; Toss EasyPay</span>
                </span>
              </span>
              <span class="badge">KR</span>
            </label>
          </div>
        </section>
      </form>

      <aside class="summary-card" id="checkout-summary-box"></aside>
    </div>
  `;

  renderSummarySidebar();

  // Saved address click selector
  root.querySelector("#saved-addr-grid")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-addr-idx]");
    if (!btn) return;
    const addr = savedAddresses[Number(btn.dataset.addrIdx)];
    if (!addr) return;
    root.querySelectorAll(".saved-addr-card").forEach((c) => c.classList.toggle("is-selected", c === btn));
    fillAddressFields(addr);
  });

  // Delivery method live recalculation
  root.querySelector("#shipping-options-list")?.addEventListener("change", async (e) => {
    if (e.target.name === "shipping_method") {
      selectedShipping = e.target.value;
      await refreshPreview();
    }
  });

  // Submit authoritative order creation
  const form = root.querySelector("#checkout-form");
  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("place-order-btn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Verifying Stock & Creating Order…";
    }

    const chosenPay = form.querySelector('input[name="payment_method"]:checked')?.value || "CARD";
    const payload = {
      recipient_name: form.recipient_name.value.trim(),
      recipient_email: form.recipient_email.value.trim(),
      recipient_phone: form.recipient_phone.value.trim(),
      shipping_method: selectedShipping,
      coupon_code: previewData?.coupon_code || couponCode || "",
      payment_method: chosenPay,
      save_address: Boolean(form.save_address?.checked),
      customer_note: form.delivery_notes.value.trim(),
      shipping_address: {
        country_code: form.country_code.value,
        state_province: form.state_province.value.trim(),
        city: form.city.value.trim(),
        postal_code: form.postal_code.value.trim(),
        street_address_1: form.street_address_1.value.trim(),
        street_address_2: form.street_address_2.value.trim(),
        delivery_notes: form.delivery_notes.value.trim(),
      },
    };

    try {
      const res = await apiRequest("/checkout/orders/", {
        method: "POST",
        body: payload,
      });
      store.setCart({ item_count: 0, items: [] });
      showToast(res.message, "success");
      renderOrderConfirmation(res.order, res.selected_payment_method);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      showToast(err.message || "Could not create order.", "error");
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Confirm Order & Reserve Stock";
      }
    }
  });
}

async function refreshPreview({ announceCoupon = false } = {}) {
  try {
    const res = await apiRequest("/checkout/preview/", {
      method: "POST",
      body: {
        shipping_method: selectedShipping,
        coupon_code: couponCode || undefined,
      },
    });
    previewData = res.summary;
    savedAddresses = res.saved_addresses || [];
    customerInfo = res.customer || {};
    if (announceCoupon && previewData.coupon_code) {
      showToast(`Discount code '${previewData.coupon_code}' applied.`, "success");
    }
    if (document.getElementById("checkout-summary-box")) {
      renderSummarySidebar();
    } else {
      renderCheckoutLayout();
    }
  } catch (err) {
    if (announceCoupon) {
      couponCode = "";
      showToast(err.message || "Invalid discount code.", "error");
    } else {
      const root = document.getElementById("checkout-root");
      if (root) {
        root.innerHTML = `
          <div class="empty-bag-box">
            <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Unable to Start Checkout</h2>
            <p class="section-subtitle" style="margin-inline:auto;">${escapeHtml(err.message || "Your shopping bag is currently empty.")}</p>
            <a href="/cart.html" class="btn btn-primary" style="margin-top:1.5rem;">Return to Shopping Bag</a>
          </div>
        `;
      }
    }
  }
}

async function initCheckoutPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  if (!st.user) {
    showToast("Please sign in to complete your checkout.", "info");
    window.location.replace(`/login.html?next=${encodeURIComponent("/checkout.html")}`);
    return;
  }

  await refreshPreview();
  store.subscribe(() => {
    if (previewData && document.getElementById("checkout-summary-box")) {
      renderSummarySidebar();
    }
  });
}

document.addEventListener("DOMContentLoaded", initCheckoutPage);
