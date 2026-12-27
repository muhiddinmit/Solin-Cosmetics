/**
 * Solin Cosmetics — Post-Gateway Payment Verification Controller (Vanilla ES6+)
 * Handles return redirects from Stripe (Card / Google Pay), PayPal Orders v2, and Toss Payments.
 * Never trusts URL query strings alone — always confirms or reads authoritative state from Django REST API.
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

function renderPaidReceipt(order, payment) {
  const root = document.getElementById("checkout-result-root");
  if (!root) return;
  const showUzs = shouldShowSecondaryCurrency();

  root.innerHTML = `
    <section class="order-confirmation-card">
      <span class="badge badge--verified" style="margin-bottom:1rem;">✓ Payment Verified &amp; Confirmed</span>
      <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Thank You, ${escapeHtml(order.recipient_name)}</h2>
      <p class="section-subtitle" style="margin-inline:auto;margin-top:0.5rem;">
        Your payment for order <strong>${escapeHtml(order.order_number)}</strong> has been verified server-side and your cosmetics are moving into preparation.
      </p>

      <div style="margin:1.75rem auto;max-width:520px;text-align:left;padding:1.35rem;border-radius:var(--radius-md);background:var(--color-surface-soft);font-size:var(--text-sm);">
        <div class="summary-line"><span>Order Number</span><strong>${escapeHtml(order.order_number)}</strong></div>
        <div class="summary-line" style="margin-top:0.45rem;"><span>Order Status</span><strong>${escapeHtml(order.status.replace(/_/g, " "))}</strong></div>
        <div class="summary-line" style="margin-top:0.45rem;"><span>Payment Status</span><strong>${escapeHtml(order.payment_status.replace(/_/g, " "))}</strong></div>
        ${
          payment
            ? `<div class="summary-line" style="margin-top:0.45rem;">
                 <span>Payment Method</span>
                 <strong>${escapeHtml(payment.method_detail || `${payment.provider} (${payment.payment_method_type})`)}</strong>
               </div>
               <div class="summary-line" style="margin-top:0.45rem;">
                 <span>Settled Charge</span>
                 <strong>${escapeHtml(`${payment.settlement_amount} ${payment.settlement_currency}`)}</strong>
               </div>`
            : ""
        }
        <div class="summary-line" style="margin-top:0.55rem;padding-top:0.55rem;border-top:1px solid var(--color-border);">
          <span>Order Total</span>
          <strong>${escapeHtml(formatKrw(order.grand_total))}${
            showUzs
              ? ` (${escapeHtml(formatApproxUzs(order.grand_total, order.exchange_rate_uzs_snapshot))})`
              : ""
          }</strong>
        </div>
      </div>

      <div style="display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
        <a href="/orders.html?order=${encodeURIComponent(order.order_number)}" class="btn btn-primary">
          Track Order &amp; Receipt
        </a>
        ${
          payment?.receipt_url
            ? `<a href="${escapeHtml(safeUrl(payment.receipt_url))}" target="_blank" rel="noopener noreferrer" class="btn btn-outline">
                 Provider Receipt ↗
               </a>`
            : ""
        }
        <a href="/catalog.html" class="btn btn-outline">Continue Shopping</a>
      </div>
    </section>
  `;
}

function renderFailedOrPending(orderNumber, reasonMessage, order = null) {
  const root = document.getElementById("checkout-result-root");
  if (!root) return;
  const showUzs = shouldShowSecondaryCurrency();

  root.innerHTML = `
    <section class="order-confirmation-card">
      <span class="badge badge--sale" style="margin-bottom:1rem;">Payment Not Completed</span>
      <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Payment Authorization Incomplete</h2>
      <p class="section-subtitle" style="margin-inline:auto;margin-top:0.5rem;">
        ${escapeHtml(reasonMessage || "Your payment was cancelled or declined by the payment provider.")}
      </p>

      ${
        orderNumber
          ? `<div style="margin:1.5rem auto;max-width:480px;text-align:left;padding:1.25rem;border-radius:var(--radius-md);background:var(--color-surface-soft);font-size:var(--text-sm);">
               <div class="summary-line"><span>Order Number</span><strong>${escapeHtml(orderNumber)}</strong></div>
               ${
                 order
                   ? `<div class="summary-line" style="margin-top:0.4rem;">
                        <span>Amount Due</span>
                        <strong>${escapeHtml(formatKrw(order.grand_total))}${
                          showUzs
                            ? ` (${escapeHtml(formatApproxUzs(order.grand_total, order.exchange_rate_uzs_snapshot))})`
                            : ""
                        }</strong>
                      </div>`
                   : ""
               }
               <p style="font-size:var(--text-xs);color:var(--color-ink-muted);margin-top:0.75rem;">
                 Your inventory remains reserved while the order awaits payment. You may retry immediately or choose another payment method.
               </p>
             </div>`
          : ""
      }

      <div style="display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
        ${
          orderNumber
            ? `<a href="/checkout.html?pay_order=${encodeURIComponent(orderNumber)}" class="btn btn-primary">
                 Retry Payment / Change Method
               </a>
               <a href="/orders.html?order=${encodeURIComponent(orderNumber)}" class="btn btn-outline">
                 View Order Status
               </a>`
            : `<a href="/orders.html" class="btn btn-primary">Go to My Orders</a>`
        }
      </div>
    </section>
  `;
}

async function verifyAndRender() {
  const params = new URLSearchParams(window.location.search);
  const orderNumber = (params.get("order") || "").trim();
  const provider = (params.get("provider") || "").trim().toUpperCase();

  if (!orderNumber) {
    renderFailedOrPending("", "Missing order reference in return URL.");
    return;
  }

  // Handle explicit customer cancellation / failure flags from PayPal or Toss redirects
  if (params.get("cancelled") === "1" || params.get("failed") === "1") {
    const providerMsg = params.get("message") || "Payment session was cancelled before completion.";
    try {
      const { order } = await apiRequest(`/orders/${encodeURIComponent(orderNumber)}/`);
      if (order.payment_status === "PAID") {
        const hist = await apiRequest(`/payments/order/${encodeURIComponent(orderNumber)}/`);
        const settled = (hist.payments || []).find((p) => p.status === "SUCCEEDED") || null;
        renderPaidReceipt(order, settled);
        return;
      }
      renderFailedOrPending(orderNumber, providerMsg, order);
    } catch {
      renderFailedOrPending(orderNumber, providerMsg);
    }
    return;
  }

  // If already verified inline before navigating here, read authoritative server state
  if (params.get("verified") === "1") {
    try {
      const [{ order }, hist] = await Promise.all([
        apiRequest(`/orders/${encodeURIComponent(orderNumber)}/`),
        apiRequest(`/payments/order/${encodeURIComponent(orderNumber)}/`),
      ]);
      const settled = (hist.payments || []).find((p) => p.status === "SUCCEEDED") || hist.payments?.[0] || null;
      if (order.payment_status === "PAID") {
        renderPaidReceipt(order, settled);
      } else {
        renderFailedOrPending(orderNumber, settled?.failure_message || "Payment is still awaiting verification.", order);
      }
      return;
    } catch (err) {
      renderFailedOrPending(orderNumber, err.message || "Could not verify order status.");
      return;
    }
  }

  // Build provider-specific confirmation payload from redirect callback params
  const confirmationData = {};
  if (params.get("payment_intent")) {
    confirmationData.payment_intent_id = params.get("payment_intent");
  }
  if (params.get("token")) {
    confirmationData.token = params.get("token");
    confirmationData.paypal_order_id = params.get("token");
  }
  if (params.get("PayerID")) {
    confirmationData.payer_id = params.get("PayerID");
  }
  if (params.get("paymentKey")) {
    confirmationData.paymentKey = params.get("paymentKey");
  }
  if (params.get("orderId")) {
    confirmationData.orderId = params.get("orderId");
  }
  if (params.get("amount")) {
    confirmationData.amount = params.get("amount");
  }

  try {
    const res = await apiRequest("/payments/confirm/", {
      method: "POST",
      body: {
        order_number: orderNumber,
        provider,
        confirmation_data: confirmationData,
      },
    });
    showToast(res.message || "Payment verified.", "success");
    renderPaidReceipt(res.order, res.payment);
  } catch (err) {
    const errOrder = err.payload?.order || null;
    renderFailedOrPending(
      orderNumber,
      err.message || "Payment verification failed at the provider.",
      errOrder
    );
  }
}

async function initCheckoutResultPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  if (!st.user) {
    const nextUrl = window.location.pathname + window.location.search;
    window.location.replace(`/login.html?next=${encodeURIComponent(nextUrl)}`);
    return;
  }

  await verifyAndRender();
}

document.addEventListener("DOMContentLoaded", initCheckoutResultPage);
