/** Admin API client: Bearer admin token only (never storefront cookies). */
import { CONFIG } from "./config.js";

export class ApiError extends Error {
  constructor(message, status, details) {
    super(message);
    this.status = status;
    this.details = details || {};
  }
}

export const session = {
  get token() { return sessionStorage.getItem(CONFIG.tokenKey); },
  set(token, user) {
    sessionStorage.setItem(CONFIG.tokenKey, token);
    sessionStorage.setItem(CONFIG.userKey, JSON.stringify(user || {}));
  },
  clear() {
    sessionStorage.removeItem(CONFIG.tokenKey);
    sessionStorage.removeItem(CONFIG.userKey);
  },
};

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = { Accept: "application/json" };
  if (session.token) headers.Authorization = `Bearer ${session.token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(`${CONFIG.apiBase}${path}`, { method, headers, body: payload });
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON */ }
  if (res.status === 401 && !path.startsWith("/admin/auth/login")) {
    session.clear();
    window.location.href = "login.html";
    throw new ApiError("Session expired", 401);
  }
  if (!res.ok) {
    throw new ApiError(data?.error?.message || data?.detail || `Request failed (${res.status})`, res.status, data?.error?.details);
  }
  return data;
}
