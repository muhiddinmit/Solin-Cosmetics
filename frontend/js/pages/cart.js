/**
 * Solin Cosmetics — Shopping Cart Controller (Vanilla ES6+)
 * Supports guest & authenticated carts, quantity updates, coupon codes,
 * and authoritative backend KRW (~ UZS so'm) totals.
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import {
  formatApproxUzs,
  formatInlinePrice,
  formatKrw,
  shouldShowSecondaryCurrency,
} from "../core/formatters.js";
import { store } from "../core/store.js";

let currentCart = null;

function renderCart() {
  const root = document.getElementById("cart-root");
  if (!root) return;

  if (!currentCart || !currentCart.items || currentCart.items.length === 0) {
    root.innerHTML = `
      <div class="empty-bag-box">
        <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);margin-bottom:0.5rem;">Your Shopping Bag is Empty</h2>
        <p class="section-subtitle" style="margin-inline:auto;">
          Explore our dermatologist-tested skincare, artistry makeup, hair rituals, and marine collagen elixirs.
        </p>
        <div style="margin-top:1.75rem;display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;">
          <a href="/catalog.html" class="btn btn-primary">Explore Collections</a>
          <a href="/ai-assistant.html" class="btn btn-outline">✦ Consult AI Beauty Advisor</a>
        </div>
      </div>
    `;
    return;
  }

  const showUzs = shouldShowSecondaryCurrency();
  const threshold = Number(currentCart.free_shipping_threshold || 50000);
  const remaining = Number(currentCart.amount_until_free_shipping || 0);
  const pct = threshold > 0 ? Math.min(100, Math.round(((threshold - remaining) / threshold) * 100)) : 100;
  const { user } = store.getState();

  const itemsHtml = currentCart.items
    .map((item) => {
      const productUrl = `/product.html?slug=${encodeURIComponent(item.product_slug)}`;
      return `
        <article class="cart-item-card" data-item-id="${escapeHtml(item.id)}">
          <a href="${productUrl}">
            ${
              item.thumbnail_url
                ? `<img class="cart-item__thumb" src="${escapeHtml(safeUrl(item.thumbnail_url))}" alt="${escapeHtml(item.product_name)}" />`
                : `<div class="cart-item__thumb"></div>`
            }
          </a>

          <div>
            <div class="cart-item__brand">${escapeHtml(item.brand_name)}</div>
            <h2 class="cart-item__title"><a href="${productUrl}">${escapeHtml(item.product_name)}</a></h2>
            <div class="cart-item__variant">
              ${escapeHtml(item.variant_name)} • SKU: ${escapeHtml(item.sku)} • ${escapeHtml(formatKrw(item.effective_unit_price))} each
            </div>
            ${
              !item.in_stock
                ? `<div style="color:var(--color-sale);font-size:var(--text-xs);font-weight:600;margin-top:4px;">Currently out of stock — please remove to checkout.</div>`
                : ""
            }
            <div class="cart-item__controls">
              <div class="cart-qty-box">
                <button type="button" data-qty-delta="-1" aria-label="Decrease quantity">−</button>
                <span>${Number(item.quantity)}</span>
                <button type="button" data-qty-delta="1" aria-label="Increase quantity">+</button>
              </div>
              <button type="button" class="cart-remove-btn" data-remove-item>Remove</button>
            </div>
          </div>

          <div class="cart-item__price-col">
            <span class="cart-item__line-krw">${escapeHtml(formatKrw(item.line_total))}</span>
            ${
              showUzs
                ? `<span class="cart-item__line-uzs">${escapeHtml(formatApproxUzs(item.line_total))}</span>`
                : ""
            }
          </div>
        </article>
      `;
    })
    .join("");

  const shippingDisplay =
    Number(currentCart.shipping_fee) === 0
      ? "Complimentary"
      : formatKrw(currentCart.shipping_fee);

  root.innerHTML = `
    <div class="commerce-grid">
      <div>
        <div class="shipping-meter">
          <div class="shipping-meter__text">
            ${
              remaining <= 0
                ? `<strong style="color:var(--color-botanical);">✓ You have unlocked Complimentary Standard Shipping!</strong>`
                : `Add <strong>${escapeHtml(formatInlinePrice(remaining))}</strong> more to unlock Complimentary Standard Shipping.`
            }
          </div>
          <div class="shipping-meter__track">
            <div class="shipping-meter__fill" style="width:${pct}%;"></div>
          </div>
        </div>

        <div class="cart-items-stack" id="cart-items-stack">${itemsHtml}</div>

        <div style="margin-top:1rem;display:flex;justify-content:flex-end;">
          <button type="button" class="cart-remove-btn" id="clear-cart-btn">Clear Shopping Bag</button>
        </div>
      </div>

      <aside class="summary-card">
        <h2 class="summary-card__heading">Order Summary</h2>

        ${
          currentCart.applied_coupon_code
            ? `<div class="applied-coupon-pill">
                <span>Code applied: ${escapeHtml(currentCart.applied_coupon_code)}</span>
                <button type="button" id="remove-coupon-btn" aria-label="Remove coupon">Remove ✕</button>
              </div>`
            : `<form class="coupon-row" id="cart-coupon-form">
                <input type="text" id="cart-coupon-input" placeholder="Discount code" aria-label="Discount code" />
                <button type="submit" class="btn btn-outline btn-sm">Apply</button>
              </form>`
        }

        <div class="summary-lines">
          <div class="summary-line">
            <span>Subtotal (${Number(currentCart.item_count)} items)</span>
            <strong>${escapeHtml(formatKrw(currentCart.subtotal))}</strong>
          </div>
          ${
            Number(currentCart.discount_amount) > 0
              ? `<div class="summary-line summary-line--discount">
                  <span>Discount (${escapeHtml(currentCart.applied_coupon_code)})</span>
                  <span>−${escapeHtml(formatKrw(currentCart.discount_amount))}</span>
                </div>`
              : ""
          }
          <div class="summary-line">
            <span>Estimated Standard Shipping</span>
            <span>${escapeHtml(shippingDisplay)}</span>
          </div>
        </div>

        <div class="summary-total-row">
          <span style="font-weight:600;">Estimated Total</span>
          <div>
            <div class="summary-total__krw">${escapeHtml(formatKrw(currentCart.grand_total))}</div>
            ${
              showUzs
                ? `<span class="summary-total__uzs">${escapeHtml(formatApproxUzs(currentCart.grand_total))}</span>`
                : ""
            }
          </div>
        </div>

        <a
          href="${user ? "/checkout.html" : "/login.html?next=%2Fcheckout.html"}"
          class="btn btn-primary"
          style="width:100%;"
        >
          ${user ? "Proceed to Secure Checkout →" : "Sign In to Checkout →"}
        </a>

        <p style="font-size:var(--text-xs);color:var(--color-ink-muted);text-align:center;margin-top:0.85rem;">
          All prices, discounts, and stock availability are verified directly on our server.
        </p>
      </aside>
    </div>
  `;

  // Bind quantity steppers & remove buttons
  root.querySelector("#cart-items-stack")?.addEventListener("click", async (e) => {
    const card = e.target.closest("[data-item-id]");
    if (!card) return;
    const itemId = card.dataset.itemId;
    const item = currentCart.items.find((x) => x.id === itemId);
    if (!item) return;

    const deltaBtn = e.target.closest("[data-qty-delta]");
    if (deltaBtn) {
      const nextQty = Number(item.quantity) + Number(deltaBtn.dataset.qtyDelta);
      try {
        const res = await apiRequest(`/cart/items/${itemId}/`, {
          method: nextQty <= 0 ? "DELETE" : "PATCH",
          body: nextQty <= 0 ? undefined : { quantity: nextQty },
        });
        currentCart = res.cart;
        store.setCart(currentCart);
        renderCart();
      } catch (err) {
        showToast(err.message || "Could not update quantity.", "error");
      }
      return;
    }

    if (e.target.closest("[data-remove-item]")) {
      try {
        const res = await apiRequest(`/cart/items/${itemId}/`, { method: "DELETE" });
        currentCart = res.cart;
        store.setCart(currentCart);
        showToast("Item removed from your bag.", "info");
        renderCart();
      } catch (err) {
        showToast(err.message || "Could not remove item.", "error");
      }
    }
  });

  root.querySelector("#clear-cart-btn")?.addEventListener("click", async () => {
    if (!window.confirm("Remove all items from your shopping bag?")) return;
    try {
      const res = await apiRequest("/cart/", { method: "DELETE" });
      currentCart = res.cart;
      store.setCart(currentCart);
      showToast("Shopping bag cleared.", "info");
      renderCart();
    } catch (err) {
      showToast(err.message || "Could not clear bag.", "error");
    }
  });

  root.querySelector("#cart-coupon-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const code = root.querySelector("#cart-coupon-input")?.value.trim();
    if (!code) return;
    try {
      const res = await apiRequest("/cart/coupon/apply/", {
        method: "POST",
        body: { code },
      });
      currentCart = res.cart;
      store.setCart(currentCart);
      showToast(res.message, "success");
      renderCart();
    } catch (err) {
      showToast(err.message || "Invalid discount code.", "error");
    }
  });

  root.querySelector("#remove-coupon-btn")?.addEventListener("click", async () => {
    try {
      const res = await apiRequest("/cart/coupon/", { method: "DELETE" });
      currentCart = res.cart;
      store.setCart(currentCart);
      showToast("Discount code removed.", "info");
      renderCart();
    } catch (err) {
      showToast(err.message || "Could not remove coupon.", "error");
    }
  });
}

async function initCartPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  await store.bootstrap();

  try {
    const res = await apiRequest("/cart/");
    currentCart = res.cart;
    store.setCart(currentCart);
    renderCart();
  } catch (err) {
    showToast(err.message || "Unable to load shopping bag.", "error");
  }

  store.subscribe(() => {
    if (currentCart) renderCart();
  });
}

document.addEventListener("DOMContentLoaded", initCartPage);
