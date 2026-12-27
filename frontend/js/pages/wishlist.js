/**
 * Solin Cosmetics — Customer Wishlist Page Controller (Vanilla ES6+)
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { createProductCardElement } from "../components/product-card.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { observeReveals } from "../core/dom.js";
import { store } from "../core/store.js";

function renderEmptyWishlist(isGuest = false) {
  const root = document.getElementById("wishlist-root");
  if (!root) return;
  root.innerHTML = `
    <div class="empty-bag-box">
      <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);margin-bottom:0.5rem;">
        ${isGuest ? "Sign In to Curate Your Wishlist" : "Your Wishlist is Currently Empty"}
      </h2>
      <p class="section-subtitle" style="margin-inline:auto;">
        ${
          isGuest
            ? "Save your favorite serums, cushions, and marine collagen programs across all your devices."
            : "Tap the heart icon on any formulation to save it here for quick ritual building."
        }
      </p>
      <div style="margin-top:1.75rem;display:flex;justify-content:center;gap:0.75rem;flex-wrap:wrap;">
        ${
          isGuest
            ? `<a href="/login.html?next=%2Fwishlist.html" class="btn btn-primary">Sign In</a>
               <a href="/register.html?next=%2Fwishlist.html" class="btn btn-outline">Create Account</a>`
            : `<a href="/catalog.html" class="btn btn-primary">Browse Collections</a>`
        }
      </div>
    </div>
  `;
}

async function loadWishlist() {
  const root = document.getElementById("wishlist-root");
  if (!root) return;

  try {
    const res = await apiRequest("/customer/wishlist/");
    const items = res.items || [];
    if (!items.length) {
      renderEmptyWishlist(false);
      return;
    }

    root.innerHTML = `<div class="product-grid" id="wishlist-grid"></div>`;
    const grid = root.querySelector("#wishlist-grid");
    items.forEach((entry) => {
      if (entry.product) {
        grid.appendChild(createProductCardElement(entry.product));
      }
    });
    observeReveals(grid);

    // Automatically remove card when user untoggles wishlist heart
    store.subscribe((st) => {
      grid.querySelectorAll(".product-card[data-product-id]").forEach((card) => {
        if (!st.wishlistIds.has(String(card.dataset.productId))) {
          card.remove();
        }
      });
      if (!grid.children.length) {
        renderEmptyWishlist(false);
      }
    });
  } catch (err) {
    showToast(err.message || "Unable to load wishlist.", "error");
  }
}

async function initWishlistPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  if (!st.user) {
    renderEmptyWishlist(true);
    return;
  }

  await loadWishlist();
}

document.addEventListener("DOMContentLoaded", initWishlistPage);
