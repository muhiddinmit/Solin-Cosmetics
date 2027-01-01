/**
 * Admin Studio runtime config. Independent of the storefront.
 * Override at deploy time with window.SOLIN_ADMIN_API_BASE_URL (e.g. https://api.example.com/api/v1).
 */
const defaultApi =
  window.location.port === "8080" || window.location.hostname === "127.0.0.1"
    ? `http://${window.location.hostname}:8000/api/v1`
    : "https://solin-cosmetics-1.onrender.com/api/v1";

export const CONFIG = {
  apiBase: (window.SOLIN_ADMIN_API_BASE_URL || defaultApi).replace(/\/+$/, ""),
  tokenKey: "solin_admin_token",
  userKey: "solin_admin_user",
};

/** Resolves backend-relative media paths (e.g. /media/..) against the API origin. */
export function mediaUrl(url) {
  if (!url) return "";
  if (/^https?:\/\//i.test(url)) return url;
  try {
    return new URL(url, new URL(CONFIG.apiBase, window.location.origin).origin)
      .href;
  } catch {
    return url;
  }
}
