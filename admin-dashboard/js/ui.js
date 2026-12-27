/** Shared UI helpers: escaping, toasts, modals, formatters. All dynamic text is escaped. */
export const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const krw = (n) => `₩${Math.round(Number(n || 0)).toLocaleString("en-US")}`;
export const dt = (s) => (s ? new Date(s).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "—");

const STATUS_TONE = {
  PAID: "ok", DELIVERED: "ok", APPROVED: "ok", RESOLVED: "ok", SUCCEEDED: "ok",
  PENDING: "warn", PENDING_PAYMENT: "warn", UNPAID: "warn", NEW: "warn", PROCESSING: "info", CONFIRMED: "info", SHIPPED: "info", IN_PROGRESS: "info",
  CANCELLED: "bad", FAILED: "bad", REJECTED: "bad", REFUNDED: "bad",
};
export const badge = (s) => `<span class="badge badge--${STATUS_TONE[s] || ""}">${esc(String(s || "").replace(/_/g, " "))}</span>`;

export function toast(msg, type = "ok") {
  let host = document.querySelector(".toast-host");
  if (!host) { host = document.createElement("div"); host.className = "toast-host"; document.body.appendChild(host); }
  const t = document.createElement("div");
  t.className = `toast${type === "error" ? " toast--error" : ""}`;
  t.textContent = msg;
  host.appendChild(t);
  setTimeout(() => t.remove(), 4200);
}

export function openModal(title, bodyHtml, footHtml = "") {
  const back = document.createElement("div");
  back.className = "modal-back";
  back.innerHTML = `<div class="modal" role="dialog" aria-modal="true"><div class="modal__head"><h3>${esc(title)}</h3><button class="btn btn--sm" data-close aria-label="Close">✕</button></div><div class="modal__body">${bodyHtml}</div>${footHtml ? `<div class="modal__foot">${footHtml}</div>` : ""}</div>`;
  document.body.appendChild(back);
  const close = () => back.remove();
  back.addEventListener("click", (e) => { if (e.target === back || e.target.closest("[data-close]")) close(); });
  return { el: back, close };
}

export const confirmBox = (msg) => window.confirm(msg);

/** Reads a form element into a plain object (checkbox → bool, number inputs → string kept for backend validation). */
export function formData(form) {
  const out = {};
  form.querySelectorAll("[name]").forEach((el) => {
    if (el.type === "checkbox") out[el.name] = el.checked;
    else if (el.type === "file") return;
    else out[el.name] = el.value;
  });
  return out;
}

export function showError(err) {
  const d = err.details && Object.keys(err.details).length ? ` — ${JSON.stringify(err.details)}` : "";
  toast(`${err.message}${d}`.slice(0, 300), "error");
}

export function pager(data, onPage) {
  const el = document.createElement("div");
  el.className = "pager";
  el.innerHTML = `<span>Page ${data.current_page} of ${data.total_pages} · ${data.count} total</span>
    <button class="btn btn--sm" data-p="${data.current_page - 1}" ${data.current_page <= 1 ? "disabled" : ""}>Prev</button>
    <button class="btn btn--sm" data-p="${data.current_page + 1}" ${data.current_page >= data.total_pages ? "disabled" : ""}>Next</button>`;
  el.addEventListener("click", (e) => { const b = e.target.closest("[data-p]"); if (b && !b.disabled) onPage(Number(b.dataset.p)); });
  return el;
}
