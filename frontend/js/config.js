/**
 * Runtime configuration for Solin Cosmetics Frontend.
 * - On Vercel / custom domain / Render / local Django (:8000): uses same-origin "/api/v1"
 *   (proxied via frontend/vercel.json to https://solin-cosmetics-1.onrender.com so
 *   HttpOnly session & CSRF cookies work as first-party cookies without CORS blocks).
 * - On local static dev servers (localhost:5500, :3000, :8080): points to local Django :8000.
 * - Override anytime via window.SOLIN_API_BASE_URL.
 */
const RENDER_API_BASE = "https://solin-cosmetics-1.onrender.com/api/v1";

function resolveDefaultStorefrontApi() {
  const { protocol, hostname, port } = window.location;
  if (protocol === "file:") {
    return RENDER_API_BASE;
  }
  const isLocalHost = hostname === "localhost" || hostname === "127.0.0.1";
  if (isLocalHost && port && port !== "8000") {
    return `http://${hostname}:8000/api/v1`;
  }
  return "/api/v1";
}

export const APP_CONFIG = {
  apiBaseUrl: (
    window.SOLIN_API_BASE_URL || resolveDefaultStorefrontApi()
  ).replace(/\/+$/, ""),
  renderOrigin: "https://solin-cosmetics-1.onrender.com",
  guestCartStorageKey: "solin_guest_cart_token",
  currencyToggleStorageKey: "solin_show_secondary_currency",
  csrfCookieName: "solin_csrftoken",
};
