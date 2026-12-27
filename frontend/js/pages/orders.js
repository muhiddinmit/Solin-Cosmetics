/**
 * Solin Cosmetics — Customer Order History, Payment Ledger & Live Tracking Controller (Vanilla ES6+)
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

const FLOW_STEPS = [
  ["PENDING_PAYMENT", "Ordered"],
  ["CONFIRMED", "Confirmed"],
  ["PROCESSING", "Preparing"],
  ["SHIPPED", "Shipped"],
  ["DELIVERED", "Delivered"],
];

let ordersList = [];
let selectedOrderNumber = new URLSearchParams(window.location.search).get("order") || "";
let activeOrderDetail = null;
let activeOrderPayments = [];

function formatDate(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusBadgeHtml(status) {
  const cls =
    status === "DELIVERED" || status === "PAID" || status === "SUCCEEDED"
      ? "badge--verified"
      : status === "CANCELLED" || status === "FAILED" || status === "REFUNDED"
      ? "badge--sale"
      : "badge--trending";
  return `<span class="badge ${cls}">${escapeHtml(String(status || "").replace(/_/g, " "))}</span>`;
}

function renderOrderDetailPanel() {
  const panel = document.getElementById("order-detail-panel");
  if (!panel) return;

  if (!activeOrderDetail) {
    panel.innerHTML = `<p style="color:var(--color-ink-muted);">Select an order to inspect items and live tracking updates.</p>`;
    return;
  }

  const o = activeOrderDetail;
  const showUzs = shouldShowSecondaryCurrency();
  const activeStepIdx = FLOW_STEPS.findIndex(([code]) => code === o.status);
  const addr = o.shipping_address_snapshot || {};
  const canCompletePayment = o.status === "PENDING_PAYMENT" && o.payment_status !== "PAID";

  panel.innerHTML = `
    <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.65rem;padding-bottom:1rem;border-bottom:1px solid var(--color-border);">
      <div>
        <div class="order-number-label" style="font-size:1.1rem;">${escapeHtml(o.order_number)}</div>
        <div style="font-size:var(--text-xs);color:var(--color-ink-muted);">Placed ${escapeHtml(formatDate(o.created_at))}</div>
      </div>
      <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
        ${statusBadgeHtml(o.status)}
        ${statusBadgeHtml(o.payment_status)}
      </div>
    </div>

    ${
      canCompletePayment
        ? `<div style="margin-top:1rem;padding:0.9rem 1rem;border-radius:var(--radius-sm);background:var(--color-surface-soft);border:1px solid var(--color-border);display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.75rem;">
            <span style="font-size:var(--text-xs);color:var(--color-ink-secondary);">
              Inventory is reserved for this order. Complete payment to begin shipment preparation.
            </span>
            <a href="/checkout.html?pay_order=${encodeURIComponent(o.order_number)}" class="btn btn-primary btn-sm">
              Complete / Retry Payment →
            </a>
          </div>`
        : ""
    }

    ${
      activeStepIdx >= 0
        ? `<div class="tracking-steps" aria-label="Order progress">
            ${FLOW_STEPS.map(
              ([, label], idx) => `
              <div class="tracking-step${idx <= activeStepIdx ? " is-done" : ""}">
                <div class="tracking-step__bar"></div>
                <span>${escapeHtml(label)}</span>
              </div>
            `
            ).join("")}
          </div>`
        : ""
    }

    ${
      o.tracking_number
        ? `<div style="padding:0.85rem 1rem;border-radius:var(--radius-sm);background:var(--color-botanical-bg);color:var(--color-botanical);font-size:var(--text-xs);margin-bottom:1rem;">
            <strong>Shipment Tracking:</strong> ${escapeHtml(o.tracking_carrier || "Carrier")} — <code>${escapeHtml(o.tracking_number)}</code>
          </div>`
        : ""
    }

    <div style="margin-bottom:1.25rem;">
      <h3 style="font-size:var(--text-xs);letter-spacing:0.12em;text-transform:uppercase;color:var(--color-ink-muted);margin-bottom:0.6rem;">Items</h3>
      <div style="display:flex;flex-direction:column;gap:0.75rem;">
        ${(o.items || [])
          .map(
            (item) => `
            <div style="display:flex;align-items:center;gap:0.75rem;font-size:var(--text-sm);">
              ${
                item.thumbnail_url_snapshot
                  ? `<img src="${escapeHtml(safeUrl(item.thumbnail_url_snapshot))}" alt="${escapeHtml(item.product_name_snapshot)}" style="width:52px;height:64px;border-radius:6px;object-fit:cover;" />`
                  : `<div style="width:52px;height:64px;border-radius:6px;background:var(--color-surface-soft);"></div>`
              }
              <div style="flex:1;min-width:0;">
                <a href="/product.html?slug=${encodeURIComponent(item.product_slug || "")}" style="font-weight:600;">${escapeHtml(item.product_name_snapshot)}</a>
                <div style="font-size:var(--text-xs);color:var(--color-ink-muted);">${escapeHtml(item.brand_name_snapshot)} • ${escapeHtml(item.variant_name_snapshot)} × ${Number(item.quantity)}</div>
              </div>
              <div style="font-weight:600;font-variant-numeric:tabular-nums;">${escapeHtml(formatKrw(item.line_total))}</div>
            </div>
          `
          )
          .join("")}
      </div>
    </div>

    <div class="summary-lines">
      <div class="summary-line"><span>Subtotal</span><span>${escapeHtml(formatKrw(o.subtotal_amount))}</span></div>
      ${
        Number(o.discount_amount) > 0
          ? `<div class="summary-line summary-line--discount"><span>Discount (${escapeHtml(o.coupon_code_snapshot)})</span><span>−${escapeHtml(formatKrw(o.discount_amount))}</span></div>`
          : ""
      }
      <div class="summary-line"><span>Shipping (${escapeHtml(o.shipping_method)})</span><span>${Number(o.shipping_fee) === 0 ? "Complimentary" : escapeHtml(formatKrw(o.shipping_fee))}</span></div>
      <div class="summary-line" style="font-weight:700;font-size:var(--text-base);padding-top:0.35rem;">
        <span>Grand Total</span>
        <span>${escapeHtml(formatKrw(o.grand_total))}${
          showUzs ? ` <small style="color:var(--color-ink-muted);font-weight:500;">(${escapeHtml(formatApproxUzs(o.grand_total, o.exchange_rate_uzs_snapshot))})</small>` : ""
        }</span>
      </div>
    </div>

    ${
      activeOrderPayments.length
        ? `<div style="margin-top:1.25rem;">
            <h3 style="font-size:var(--text-xs);letter-spacing:0.12em;text-transform:uppercase;color:var(--color-ink-muted);margin-bottom:0.5rem;">Payment Records</h3>
            <div style="display:flex;flex-direction:column;gap:0.5rem;">
              ${activeOrderPayments
                .map(
                  (p) => `
                  <div style="padding:0.65rem 0.85rem;border-radius:var(--radius-sm);background:var(--color-surface-soft);font-size:var(--text-xs);display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:0.5rem;">
                    <div>
                      <strong>${escapeHtml(p.method_detail || `${p.provider} (${p.payment_method_type})`)}</strong>
                      <span style="color:var(--color-ink-muted);"> • ${escapeHtml(`${p.settlement_amount} ${p.settlement_currency}`)}</span>
                      ${
                        Number(p.refunded_amount) > 0
                          ? `<span style="color:var(--color-sale);"> • Refunded ${escapeHtml(formatKrw(p.refunded_amount))}</span>`
                          : ""
                      }
                      ${
                        p.failure_message
                          ? `<div style="color:var(--color-sale);margin-top:0.2rem;">${escapeHtml(p.failure_message)}</div>`
                          : ""
                      }
                    </div>
                    <div style="display:flex;align-items:center;gap:0.4rem;">
                      ${statusBadgeHtml(p.status)}
                      ${
                        p.receipt_url
                          ? `<a href="${escapeHtml(safeUrl(p.receipt_url))}" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">Receipt ↗</a>`
                          : ""
                      }
                    </div>
                  </div>
                `
                )
                .join("")}
            </div>
          </div>`
        : ""
    }

    <div style="margin-top:1.25rem;font-size:var(--text-xs);color:var(--color-ink-secondary);">
      <strong>Shipping To:</strong> ${escapeHtml(o.recipient_name)} (${escapeHtml(o.recipient_phone)})<br/>
      ${escapeHtml([addr.street_address_1, addr.street_address_2, addr.city, addr.state_province, addr.postal_code, addr.country_code].filter(Boolean).join(", "))}
    </div>

    <div style="margin-top:1.25rem;">
      <h3 style="font-size:var(--text-xs);letter-spacing:0.12em;text-transform:uppercase;color:var(--color-ink-muted);">Order Timeline</h3>
      <div class="timeline-list">
        ${(o.status_history || [])
          .map(
            (h) => `
            <div class="timeline-entry">
              <div class="timeline-entry__status">${escapeHtml(h.to_status.replace(/_/g, " "))}</div>
              <div class="timeline-entry__meta">${escapeHtml(formatDate(h.created_at))}${h.note ? ` — ${escapeHtml(h.note)}` : ""}</div>
            </div>
          `
          )
          .join("")}
      </div>
    </div>

    ${
      o.can_cancel
        ? `<div style="margin-top:1.5rem;padding-top:1rem;border-top:1px solid var(--color-border);display:flex;gap:0.75rem;flex-wrap:wrap;">
            ${
              canCompletePayment
                ? `<a href="/checkout.html?pay_order=${encodeURIComponent(o.order_number)}" class="btn btn-primary btn-sm">Complete Payment</a>`
                : ""
            }
            <button type="button" class="btn btn-outline btn-sm" id="cancel-order-btn" style="color:var(--color-sale);border-color:var(--color-sale);">
              Cancel Unpaid Order
            </button>
          </div>`
        : ""
    }
  `;

  panel.querySelector("#cancel-order-btn")?.addEventListener("click", async () => {
    if (!window.confirm(`Cancel order ${o.order_number} and release reserved inventory?`)) return;
    try {
      const res = await apiRequest(`/orders/${encodeURIComponent(o.order_number)}/cancel/`, {
        method: "POST",
      });
      activeOrderDetail = res.order;
      showToast(res.message, "success");
      await loadOrdersAndDetail(o.order_number);
    } catch (err) {
      showToast(err.message || "Unable to cancel order.", "error");
    }
  });
}

async function selectOrder(orderNumber) {
  selectedOrderNumber = orderNumber;
  document.querySelectorAll(".order-row-card").forEach((card) => {
    card.classList.toggle("is-selected", card.dataset.orderNumber === orderNumber);
  });
  try {
    const [orderRes, payRes] = await Promise.all([
      apiRequest(`/orders/${encodeURIComponent(orderNumber)}/`),
      apiRequest(`/payments/order/${encodeURIComponent(orderNumber)}/`).catch(() => ({ payments: [] })),
    ]);
    activeOrderDetail = orderRes.order;
    activeOrderPayments = payRes.payments || [];
    renderOrderDetailPanel();
  } catch (err) {
    showToast(err.message || "Could not load order details.", "error");
  }
}

async function loadOrdersAndDetail(preferredOrderNumber = "") {
  const root = document.getElementById("orders-root");
  if (!root) return;

  const res = await apiRequest("/orders/");
  ordersList = res.results || [];

  if (!ordersList.length) {
    root.innerHTML = `
      <div class="empty-bag-box">
        <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);margin-bottom:0.5rem;">No Orders Yet</h2>
        <p class="section-subtitle" style="margin-inline:auto;">Once you complete a purchase, your order receipts and live delivery tracking will appear here.</p>
        <a href="/catalog.html" class="btn btn-primary" style="margin-top:1.5rem;">Explore Collections</a>
      </div>
    `;
    return;
  }

  const targetNum =
    preferredOrderNumber ||
    (ordersList.some((o) => o.order_number === selectedOrderNumber)
      ? selectedOrderNumber
      : ordersList[0].order_number);

  root.innerHTML = `
    <div class="orders-layout">
      <div class="orders-list-stack" id="orders-list-stack">
        ${ordersList
          .map(
            (o) => `
            <button type="button" class="order-row-card${o.order_number === targetNum ? " is-selected" : ""}" data-order-number="${escapeHtml(o.order_number)}">
              <div class="order-row-card__top">
                <span class="order-number-label">${escapeHtml(o.order_number)}</span>
                ${statusBadgeHtml(o.status)}
              </div>
              <div style="display:flex;justify-content:space-between;font-size:var(--text-xs);color:var(--color-ink-secondary);">
                <span>${Number(o.item_count)} ${Number(o.item_count) === 1 ? "item" : "items"} • ${escapeHtml(formatDate(o.created_at))}</span>
                <strong style="color:var(--color-ink);font-variant-numeric:tabular-nums;">${escapeHtml(formatKrw(o.grand_total))}</strong>
              </div>
            </button>
          `
          )
          .join("")}
      </div>

      <section class="order-detail-panel" id="order-detail-panel">
        <div class="skeleton" style="height:220px;"></div>
      </section>
    </div>
  `;

  root.querySelector("#orders-list-stack")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-order-number]");
    if (btn) selectOrder(btn.dataset.orderNumber);
  });

  await selectOrder(targetNum);
}

async function initOrdersPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  if (!st.user) {
    window.location.replace(`/login.html?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
    return;
  }

  try {
    await loadOrdersAndDetail(selectedOrderNumber);
  } catch (err) {
    showToast(err.message || "Unable to load your orders.", "error");
  }

  store.subscribe(() => {
    if (activeOrderDetail) renderOrderDetailPanel();
  });
}

document.addEventListener("DOMContentLoaded", initOrdersPage);
