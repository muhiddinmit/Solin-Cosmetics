/**
 * Reactive global state store for user session, site settings, currency mode,
 * category taxonomy, shopping cart summary, and wishlist product IDs.
 */
import { APP_CONFIG } from "../config.js";
import { apiRequest } from "./api-client.js";

function readInitialSecondaryPref() {
  try {
    const stored = window.localStorage.getItem(APP_CONFIG.currencyToggleStorageKey);
    if (stored === "false") return false;
    if (stored === "true") return true;
  } catch {
    // ignore
  }
  return null;
}

const state = {
  initialized: false,
  user: null,
  settings: {
    brand_name: "Solin Cosmetics",
    tagline: "Conscious Korean Beauty & Clinical Formulations",
    base_currency: "KRW",
    secondary_display_currency: "UZS",
    show_secondary_currency: true,
    krw_to_uzs_rate: "9.3000",
    free_shipping_threshold: "50000.00",
    ai_assistant_enabled: true,
  },
  showSecondaryCurrency: readInitialSecondaryPref() ?? true,
  categories: [],
  cartCount: 0,
  cart: null,
  wishlistIds: new Set(),
};

const subscribers = new Set();

export const store = {
  getState() {
    return state;
  },

  subscribe(listener) {
    subscribers.add(listener);
    return () => subscribers.delete(listener);
  },

  notify() {
    subscribers.forEach((fn) => {
      try {
        fn(state);
      } catch (err) {
        console.error("Store subscriber error:", err);
      }
    });
  },

  setSettings(settingsObj) {
    if (!settingsObj) return;
    state.settings = { ...state.settings, ...settingsObj };
    if (readInitialSecondaryPref() === null) {
      state.showSecondaryCurrency = Boolean(settingsObj.show_secondary_currency);
    }
    this.notify();
  },

  toggleSecondaryCurrency() {
    state.showSecondaryCurrency = !state.showSecondaryCurrency;
    try {
      window.localStorage.setItem(
        APP_CONFIG.currencyToggleStorageKey,
        String(state.showSecondaryCurrency)
      );
    } catch {
      // ignore
    }
    this.notify();
    return state.showSecondaryCurrency;
  },

  setCategories(categories) {
    state.categories = Array.isArray(categories) ? categories : [];
    this.notify();
  },

  setUser(user) {
    state.user = user || null;
    if (!user) {
      state.wishlistIds = new Set();
    }
    this.notify();
  },

  setCart(cartSummary) {
    state.cart = cartSummary || null;
    state.cartCount = Number(cartSummary?.item_count || 0);
    this.notify();
  },

  setWishlistIds(ids) {
    state.wishlistIds = new Set((ids || []).map(String));
    this.notify();
  },

  isWishlisted(productId) {
    return state.wishlistIds.has(String(productId));
  },

  async bootstrap() {
    if (state.initialized) return state;

    const [settingsRes, meRes, cartRes] = await Promise.allSettled([
      apiRequest("/cms/settings/"),
      apiRequest("/auth/me/"),
      apiRequest("/cart/"),
    ]);

    if (settingsRes.status === "fulfilled" && settingsRes.value) {
      if (settingsRes.value.settings) {
        state.settings = { ...state.settings, ...settingsRes.value.settings };
        if (readInitialSecondaryPref() === null) {
          state.showSecondaryCurrency = Boolean(
            settingsRes.value.settings.show_secondary_currency
          );
        }
      }
      if (settingsRes.value.categories) {
        state.categories = settingsRes.value.categories;
      }
      if (Array.isArray(settingsRes.value.wishlist_product_ids)) {
        state.wishlistIds = new Set(
          settingsRes.value.wishlist_product_ids.map(String)
        );
      }
    }

    if (meRes.status === "fulfilled" && meRes.value?.user) {
      state.user = meRes.value.user;
    } else {
      state.user = null;
    }

    if (cartRes.status === "fulfilled" && cartRes.value?.cart) {
      state.cart = cartRes.value.cart;
      state.cartCount = Number(cartRes.value.cart.item_count || 0);
    }

    state.initialized = true;
    this.notify();
    return state;
  },
};
