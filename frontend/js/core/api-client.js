/**
 * Centralized Fetch API wrapper with automatic CSRF token handling,
 * guest cart token persistence, and normalized API error handling.
 */
import { APP_CONFIG } from "../config.js";

export class ApiError extends Error {
  constructor(message, status, details = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

function readCookie(name) {
  const prefix = `${encodeURIComponent(name)}=`;
  const parts = document.cookie ? document.cookie.split("; ") : [];
  for (const part of parts) {
    if (part.startsWith(prefix)) {
      return decodeURIComponent(part.slice(prefix.length));
    }
  }
  return null;
}

let cachedCsrfToken = null;

export async function ensureCsrfToken() {
  const cookieToken = readCookie(APP_CONFIG.csrfCookieName);
  if (cookieToken) {
    cachedCsrfToken = cookieToken;
    return cookieToken;
  }
  if (cachedCsrfToken) return cachedCsrfToken;

  const res = await fetch(`${APP_CONFIG.apiBaseUrl}/auth/csrf/`, {
    method: "GET",
    credentials: "include",
    headers: { Accept: "application/json" },
  });
  if (res.ok) {
    const data = await res.json();
    cachedCsrfToken = data.csrfToken || readCookie(APP_CONFIG.csrfCookieName);
  }
  return cachedCsrfToken;
}

export function getGuestCartToken() {
  try {
    return window.localStorage.getItem(APP_CONFIG.guestCartStorageKey);
  } catch {
    return null;
  }
}

export function setGuestCartToken(token) {
  if (!token) return;
  try {
    window.localStorage.setItem(APP_CONFIG.guestCartStorageKey, token);
  } catch {
    // Ignore storage quota / private mode restrictions
  }
}

export async function apiRequest(endpoint, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const isMutating = !["GET", "HEAD", "OPTIONS"].includes(method);
  const url = endpoint.startsWith("http")
    ? endpoint
    : `${APP_CONFIG.apiBaseUrl}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;

  const headers = new Headers(options.headers || {});
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }

  const isFormData = options.body instanceof FormData;
  if (options.body && !isFormData && typeof options.body === "object") {
    headers.set("Content-Type", "application/json");
  }

  if (isMutating) {
    const csrf = await ensureCsrfToken();
    if (csrf) {
      headers.set("X-CSRFToken", csrf);
    }
  }

  const guestToken = getGuestCartToken();
  if (guestToken) {
    headers.set("X-Guest-Cart-Token", guestToken);
  }

  const response = await fetch(url, {
    ...options,
    method,
    headers,
    credentials: "include",
    body:
      options.body && !isFormData && typeof options.body === "object"
        ? JSON.stringify(options.body)
        : options.body,
  });

  if (response.status === 204) {
    return null;
  }

  let payload = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    payload = await response.json();
  }

  if (payload?.csrfToken) {
    cachedCsrfToken = payload.csrfToken;
  }
  if (payload?.cart?.guest_token) {
    setGuestCartToken(payload.cart.guest_token);
  }

  if (!response.ok) {
    const errMsg =
      payload?.error?.message ||
      payload?.detail ||
      `Request failed with status ${response.status}`;
    throw new ApiError(errMsg, response.status, payload?.error?.details || {});
  }

  return payload;
}
