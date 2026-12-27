/**
 * Solin Cosmetics — Secure Checkout & Modular Payment Gateway Controller (Vanilla ES6+)
 * - Supports cart checkout (`/api/v1/checkout/preview/` -> `/api/v1/checkout/orders/`)
 *   AND retrying/completing payment on existing unpaid orders (`?pay_order=SLN-...`).
 * - Integrates official Stripe.js v3 Payment Element (Credit/Debit Card + Google Pay),
 *   PayPal Orders v2 redirect flow, and Toss Payments V1 SDK.
 * - Never simulates fake successful payments when gateway credentials are unconfigured.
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
let gatewaysMap = {};
let selectedShipping = "STANDARD";
let selectedPayment = "CARD";
let couponCode = "";
let existingUnpaidOrder = null;

const externalScriptsCache = new Map();

function loadExternalScript(src) {
  if (externalScriptsCache.has(src)) return externalScriptsCache.get(src);
  const promise = new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${src}"]`);
    if (existing) {
      resolve();
      return;
    }
    const script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(`Unable to load payment SDK: ${src}`));
    document.head.appendChild(script);
  });
  externalScriptsCache.set(src, promise);
  return promise;
}

function gatewayBadgeHtml(methodKey, defaultLabel) {
  const info = gatewaysMap[methodKey];
  if (!info) return `<span class="badge">${escapeHtml(defaultLabel)}</span>`;
  if (info.configured) {
    return `<span class="badge badge--verified">${escapeHtml(defaultLabel)} • Ready</span>`;
  }
  return `<span class="badge" title="Add sandbox API keys in .env to enable live gateway session">${escapeHtml(defaultLabel)} • Keys Pending</span>`;
}

function paymentMethodRadiosHtml() {
  return `
    <div class="radio-cards-stack" id="payment-methods-list">
      <label class="radio-card">
        <span class="radio-card__left">
          <input type="radio" name="payment_method" value="CARD" ${selectedPayment === "CARD" ? "checked" : ""} />
          <span>
            <strong>Credit / Debit Card</strong>
            <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Visa, Mastercard, AMEX via Stripe encrypted element</span>
          </span>
        </span>
        ${gatewayBadgeHtml("CARD", "Card")}
      </label>

      <label class="radio-card">
        <span class="radio-card__left">
          <input type="radio" name="payment_method" value="GOOGLE_PAY" ${selectedPayment === "GOOGLE_PAY" ? "checked" : ""} />
          <span>
            <strong>Google Pay</strong>
            <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Express tokenized wallet checkout</span>
          </span>
        </span>
        ${gatewayBadgeHtml("GOOGLE_PAY", "G Pay")}
      </label>

      <label class="radio-card">
        <span class="radio-card__left">
          <input type="radio" name="payment_method" value="PAYPAL" ${selectedPayment === "PAYPAL" ? "checked" : ""} />
          <span>
            <strong>PayPal</strong>
            <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Official PayPal Orders v2 international wallet</span>
          </span>
        </span>
        ${gatewayBadgeHtml("PAYPAL", "PayPal")}
      </label>

      <label class="radio-card">
        <span class="radio-card__left">
          <input type="radio" name="payment_method" value="TOSS" ${selectedPayment === "TOSS" ? "checked" : ""} />
          <span>
            <strong>Toss Payments</strong>
            <span style="display:block;font-size:var(--text-xs);color:var(--color-ink-muted);">Korean domestic cards &amp; Toss EasyPay</span>
          </span>
        </span>
        ${gatewayBadgeHtml("TOSS", "KR")}
      </label>
    </div>
  `;
}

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

async function startGatewaySessionForOrder(order, paymentMethod) {
  const root = document.getElementById("checkout-root");
  if (!root) return;

  root.innerHTML = `
    <section class="order-confirmation-card">
      <div class="skeleton" style="height:28px;width:220px;margin:0 auto 1rem;"></div>
      <p class="section-subtitle" style="margin-inline:auto;">
        Connecting securely to ${escapeHtml(paymentMethod.replace(/_/g, " "))} for order <strong>${escapeHtml(order.order_number)}</strong>…
      </p>
    </section>
  `;

  try {
    const res = await apiRequest("/payments/initiate/", {
      method: "POST",
      body: {
        order_number: order.order_number,
        payment_method: paymentMethod,
        return_base_url: window.location.origin,
      },
    });
    await renderActiveGatewayStep(order, paymentMethod, res.payment, res.client_config || {});
  } catch (err) {
    renderGatewayUnavailableOrError(order, paymentMethod, err);
  }
}

async function renderActiveGatewayStep(order, paymentMethod, payment, clientConfig) {
  const root = document.getElementById("checkout-root");
  if (!root) return;
  const showUzs = shouldShowSecondaryCurrency();

  if (payment.provider === "STRIPE") {
    root.innerHTML = `
      <section class="checkout-panel" style="max-width:600px;margin:0 auto;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;margin-bottom:1rem;">
          <div>
            <span class="badge badge--verified">Order ${escapeHtml(order.order_number)} Reserved</span>
            <h2 class="checkout-panel__title" style="margin:0.4rem 0 0;">
              ${paymentMethod === "GOOGLE_PAY" ? "Complete Payment with Google Pay / Card" : "Enter Card Details Securely"}
            </h2>
          </div>
          <div style="text-align:right;">
            <div style="font-weight:700;font-size:var(--text-lg);">${escapeHtml(formatKrw(order.grand_total))}</div>
            ${
              showUzs
                ? `<div style="font-size:var(--text-xs);color:var(--color-ink-muted);">${escapeHtml(formatApproxUzs(order.grand_total, order.exchange_rate_uzs_snapshot))}</div>`
                : ""
            }
          </div>
        </div>

        <div id="stripe-payment-element" style="padding:1rem;border:1px solid var(--color-border);border-radius:var(--radius-md);background:var(--color-surface);min-height:140px;"></div>
        <div id="stripe-error-msg" style="color:var(--color-sale);font-size:var(--text-xs);margin-top:0.65rem;"></div>

        <div style="display:flex;gap:0.75rem;flex-wrap:wrap;margin-top:1.25rem;">
          <button type="button" class="btn btn-primary" id="stripe-submit-btn" style="flex:1;">
            Pay ${escapeHtml(formatKrw(order.grand_total))} Now
          </button>
          <button type="button" class="btn btn-outline" id="switch-method-btn">
            Change Method
          </button>
        </div>
      </section>
    `;

    root.querySelector("#switch-method-btn")?.addEventListener("click", () => {
      renderRetryOrderMethodSelector(order);
    });

    try {
      await loadExternalScript("https://js.stripe.com/v3/");
      if (typeof window.Stripe !== "function") {
        throw new Error("Stripe.js failed to initialize.");
      }
      const stripe = window.Stripe(clientConfig.public_key);
      const elements = stripe.elements({
        clientSecret: clientConfig.client_secret,
        appearance: { theme: "stripe" },
      });
      const paymentElement = elements.create("payment", {
        wallets: {
          googlePay: "auto",
          applePay: "auto",
        },
      });
      paymentElement.mount("#stripe-payment-element");

      const submitBtn = root.querySelector("#stripe-submit-btn");
      const errBox = root.querySelector("#stripe-error-msg");
      submitBtn?.addEventListener("click", async () => {
        submitBtn.disabled = true;
        submitBtn.textContent = "Authorizing Payment…";
        if (errBox) errBox.textContent = "";

        const { error, paymentIntent } = await stripe.confirmPayment({
          elements,
          confirmParams: {
            return_url: clientConfig.return_url,
          },
          redirect: "if_required",
        });

        if (error) {
          if (errBox) errBox.textContent = error.message || "Card authorization failed.";
          submitBtn.disabled = false;
          submitBtn.textContent = `Pay ${formatKrw(order.grand_total)} Now`;
          return;
        }

        if (paymentIntent) {
          try {
            await apiRequest("/payments/confirm/", {
              method: "POST",
              body: {
                order_number: order.order_number,
                provider: "STRIPE",
                payment_id: payment.id,
                confirmation_data: { payment_intent_id: paymentIntent.id },
              },
            });
            window.location.href = `/checkout-result.html?provider=stripe&order=${encodeURIComponent(order.order_number)}&verified=1`;
          } catch (confirmErr) {
            if (errBox) errBox.textContent = confirmErr.message || "Server verification failed.";
            submitBtn.disabled = false;
            submitBtn.textContent = `Pay ${formatKrw(order.grand_total)} Now`;
          }
        }
      });
    } catch (sdkErr) {
      const errBox = root.querySelector("#stripe-error-msg");
      if (errBox) errBox.textContent = sdkErr.message || "Unable to load Stripe Payment Element.";
    }
    return;
  }

  if (payment.provider === "PAYPAL") {
    const approvalUrl = clientConfig.approval_url || "";
    root.innerHTML = `
      <section class="order-confirmation-card">
        <span class="badge badge--verified" style="margin-bottom:1rem;">PayPal Order Created</span>
        <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Continue to PayPal</h2>
        <p class="section-subtitle" style="margin-inline:auto;margin-top:0.5rem;">
          Order <strong>${escapeHtml(order.order_number)}</strong> will be settled via PayPal (${escapeHtml(`${clientConfig.amount} ${clientConfig.currency}`)}).
        </p>
        <div style="display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
          ${
            approvalUrl
              ? `<a href="${escapeHtml(safeUrl(approvalUrl))}" class="btn btn-primary" id="paypal-approve-link">Approve Payment on PayPal →</a>`
              : ""
          }
          <button type="button" class="btn btn-outline" id="switch-method-btn">Choose Another Method</button>
        </div>
      </section>
    `;
    root.querySelector("#switch-method-btn")?.addEventListener("click", () => {
      renderRetryOrderMethodSelector(order);
    });
    if (approvalUrl) {
      window.location.assign(approvalUrl);
    }
    return;
  }

  if (payment.provider === "TOSS") {
    root.innerHTML = `
      <section class="order-confirmation-card">
        <span class="badge badge--verified" style="margin-bottom:1rem;">Toss Payments Ready</span>
        <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Complete Korean Domestic Payment</h2>
        <p class="section-subtitle" style="margin-inline:auto;margin-top:0.5rem;">
          Launching Toss Payments window for order <strong>${escapeHtml(order.order_number)}</strong> (${escapeHtml(formatKrw(order.grand_total))}).
        </p>
        <div id="toss-error-msg" style="color:var(--color-sale);font-size:var(--text-xs);margin-top:0.75rem;"></div>
        <div style="display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
          <button type="button" class="btn btn-primary" id="launch-toss-btn">Open Toss Payments Window</button>
          <button type="button" class="btn btn-outline" id="switch-method-btn">Choose Another Method</button>
        </div>
      </section>
    `;

    root.querySelector("#switch-method-btn")?.addEventListener("click", () => {
      renderRetryOrderMethodSelector(order);
    });

    const launchToss = async () => {
      const errBox = root.querySelector("#toss-error-msg");
      if (errBox) errBox.textContent = "";
      try {
        await loadExternalScript("https://js.tosspayments.com/v1/payment");
        if (typeof window.TossPayments !== "function") {
          throw new Error("TossPayments SDK unavailable.");
        }
        const tossPayments = window.TossPayments(clientConfig.client_key);
        await tossPayments.requestPayment("카드", {
          amount: clientConfig.amount,
          orderId: clientConfig.toss_order_id,
          orderName: clientConfig.order_name,
          customerName: clientConfig.customer_name,
          customerEmail: clientConfig.customer_email,
          successUrl: clientConfig.success_url,
          failUrl: clientConfig.fail_url,
        });
      } catch (err) {
        if (errBox) errBox.textContent = err.message || "Toss Payments window was closed.";
      }
    };

    root.querySelector("#launch-toss-btn")?.addEventListener("click", launchToss);
    await launchToss();
  }
}

function renderGatewayUnavailableOrError(order, paymentMethod, err) {
  const root = document.getElementById("checkout-root");
  if (!root) return;
  const showUzs = shouldShowSecondaryCurrency();
  const isUnconfigured = err.status === 503 || err.payload?.code === "payment_gateway_not_configured";

  root.innerHTML = `
    <section class="order-confirmation-card">
      <span class="badge ${isUnconfigured ? "badge--trending" : "badge--sale"}" style="margin-bottom:1rem;">
        ${isUnconfigured ? "✓ Order Reserved • Gateway Credentials Pending" : "Gateway Session Error"}
      </span>
      <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Order ${escapeHtml(order.order_number)} Registered</h2>
      <p class="section-subtitle" style="margin-inline:auto;margin-top:0.5rem;">
        ${escapeHtml(err.message || "Unable to initialize the selected payment gateway.")}
      </p>

      <div style="margin:1.5rem auto;max-width:480px;text-align:left;padding:1.25rem;border-radius:var(--radius-md);background:var(--color-surface-soft);font-size:var(--text-sm);">
        <div class="summary-line"><span>Order Number</span><strong>${escapeHtml(order.order_number)}</strong></div>
        <div class="summary-line" style="margin-top:0.4rem;"><span>Order Status</span><strong>${escapeHtml(order.status.replace(/_/g, " "))}</strong></div>
        <div class="summary-line" style="margin-top:0.4rem;"><span>Payment Status</span><strong>${escapeHtml(order.payment_status.replace(/_/g, " "))}</strong></div>
        <div class="summary-line" style="margin-top:0.4rem;"><span>Selected Gateway</span><strong>${escapeHtml(paymentMethod.replace(/_/g, " "))}</strong></div>
        <div class="summary-line" style="margin-top:0.4rem;">
          <span>Authoritative Total</span>
          <strong>${escapeHtml(formatKrw(order.grand_total))}${
            showUzs
              ? ` (${escapeHtml(formatApproxUzs(order.grand_total, order.exchange_rate_uzs_snapshot))})`
              : ""
          }</strong>
        </div>
      </div>

      <div style="display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
        <button type="button" class="btn btn-primary" id="try-other-method-btn">
          Try Another Payment Method
        </button>
        <a href="/orders.html?order=${encodeURIComponent(order.order_number)}" class="btn btn-outline">
          View Order Details &amp; Tracking
        </a>
      </div>
    </section>
  `;

  root.querySelector("#try-other-method-btn")?.addEventListener("click", () => {
    renderRetryOrderMethodSelector(order);
  });
}

function renderRetryOrderMethodSelector(order) {
  const root = document.getElementById("checkout-root");
  if (!root) return;
  const showUzs = shouldShowSecondaryCurrency();

  root.innerHTML = `
    <section class="checkout-panel" style="max-width:600px;margin:0 auto;">
      <span class="badge badge--trending" style="margin-bottom:0.75rem;">Awaiting Payment</span>
      <h2 class="checkout-panel__title">Complete Payment for ${escapeHtml(order.order_number)}</h2>
      <p style="font-size:var(--text-sm);color:var(--color-ink-secondary);margin-bottom:1.25rem;">
        Total Due: <strong>${escapeHtml(formatKrw(order.grand_total))}</strong>${
          showUzs
            ? ` <span style="color:var(--color-ink-muted);">(${escapeHtml(formatApproxUzs(order.grand_total, order.exchange_rate_uzs_snapshot))})</span>`
            : ""
        }
      </p>

      <form id="retry-payment-form">
        ${paymentMethodRadiosHtml()}
        <div style="display:flex;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
          <button type="submit" class="btn btn-primary" style="flex:1;">Proceed to Secure Payment</button>
          <a href="/orders.html?order=${encodeURIComponent(order.order_number)}" class="btn btn-outline">Back to Order</a>
        </div>
      </form>
    </section>
  `;

  const form = root.querySelector("#retry-payment-form");
  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    selectedPayment = form.querySelector('input[name="payment_method"]:checked')?.value || "CARD";
    await startGatewaySessionForOrder(order, selectedPayment);
  });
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
      Proceed to Payment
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
          ${paymentMethodRadiosHtml()}
        </section>
      </form>

      <aside class="summary-card" id="checkout-summary-box"></aside>
    </div>
  `;

  renderSummarySidebar();

  root.querySelector("#saved-addr-grid")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-addr-idx]");
    if (!btn) return;
    const addr = savedAddresses[Number(btn.dataset.addrIdx)];
    if (!addr) return;
    root.querySelectorAll(".saved-addr-card").forEach((c) => c.classList.toggle("is-selected", c === btn));
    fillAddressFields(addr);
  });

  root.querySelector("#shipping-options-list")?.addEventListener("change", async (e) => {
    if (e.target.name === "shipping_method") {
      selectedShipping = e.target.value;
      await refreshPreview();
    }
  });

  root.querySelector("#payment-methods-list")?.addEventListener("change", (e) => {
    if (e.target.name === "payment_method") {
      selectedPayment = e.target.value;
    }
  });

  const form = root.querySelector("#checkout-form");
  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("place-order-btn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Verifying Stock & Creating Order…";
    }

    const chosenPay = form.querySelector('input[name="payment_method"]:checked')?.value || "CARD";
    selectedPayment = chosenPay;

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
      window.scrollTo({ top: 0, behavior: "smooth" });
      await startGatewaySessionForOrder(res.order, chosenPay);
    } catch (err) {
      showToast(err.message || "Could not create order.", "error");
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Proceed to Payment";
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
    const nextUrl = window.location.pathname + window.location.search;
    window.location.replace(`/login.html?next=${encodeURIComponent(nextUrl)}`);
    return;
  }

  try {
    const gw = await apiRequest("/payments/gateways/");
    gatewaysMap = gw.gateways || {};
  } catch {
    gatewaysMap = {};
  }

  const payOrderNum = (new URLSearchParams(window.location.search).get("pay_order") || "").trim();
  if (payOrderNum) {
    try {
      const { order } = await apiRequest(`/orders/${encodeURIComponent(payOrderNum)}/`);
      if (order.payment_status === "PAID") {
        window.location.replace(`/checkout-result.html?order=${encodeURIComponent(order.order_number)}&verified=1`);
        return;
      }
      if (order.status !== "PENDING_PAYMENT") {
        window.location.replace(`/orders.html?order=${encodeURIComponent(order.order_number)}`);
        return;
      }
      existingUnpaidOrder = order;
      renderRetryOrderMethodSelector(existingUnpaidOrder);
      return;
    } catch (err) {
      showToast(err.message || "Order not found.", "error");
    }
  }

  await refreshPreview();
  store.subscribe(() => {
    if (existingUnpaidOrder) {
      renderRetryOrderMethodSelector(existingUnpaidOrder);
    } else if (previewData && document.getElementById("checkout-summary-box")) {
      renderSummarySidebar();
    }
  });
}

document.addEventListener("DOMContentLoaded", initCheckoutPage);
