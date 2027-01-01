/**
 * Runtime configuration for Solin Cosmetics Frontend.
 * Supports both unified same-origin deployment (Vercel proxy / Django gateway)
 * and split cross-origin deployment via window.SOLIN_API_BASE_URL.
 */

export const APP_CONFIG = {
  apiBaseUrl: (
    window.SOLIN_API_BASE_URL || "https://solin-cosmetics-1.onrender.com/api/v1"
  ).replace(/\/+$/, ""),
  guestCartStorageKey: "solin_guest_cart_token",
  currencyToggleStorageKey: "solin_show_secondary_currency",
  csrfCookieName: "solin_csrftoken",
};
