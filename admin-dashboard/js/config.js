/**
 * Admin Studio runtime config. Strictly independent of the customer storefront.
 * - On Vercel / custom admin subdomain: uses same-origin "/api/v1"
 *   (proxied via admin-dashboard/vercel.json to https://solin-cosmetics-1.onrender.com).
 * - On local static server (localhost:8080, 127.0.0.1:8080, etc.): points to local Django :8000.
 * - Override anytime via window.SOLIN_ADMIN_API_BASE_URL.
 */
const RENDER_ADMIN_API_BASE = "https://solin-cosmetics-1.onrender.com/api/v1";

function resolveDefaultAdminApi() {
  const { protocol, hostname, port } = window.location;
  if (protocol === "file:") {
    return RENDER_ADMIN_API_BASE;
  }
  const isLocalHost = hostname === "localhost" || hostname === "127.0.0.1";
  if (isLocalHost && port !== "8000") {
    return `http://${hostname}:8000/api/v1`;
  }
  return "/api/v1";
}

export const CONFIG = {
  apiBase: (
    window.SOLIN_ADMIN_API_BASE_URL || resolveDefaultAdminApi()
  ).replace(/\/+$/, ""),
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
