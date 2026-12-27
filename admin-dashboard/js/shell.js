/** App shell: auth guard (server-verified), role-aware sidebar, topbar. */
import { api, session } from "./api.js";
import { esc } from "./ui.js";

const NAV = [
  ["index.html", "Overview", null],
  ["orders.html", "Orders", null],
  ["products.html", "Products", null],
  ["categories.html", "Categories & Brands", "can_manage_categories"],
  ["customers.html", "Customers", "can_manage_customers"],
  ["reviews.html", "Review Moderation", null],
  ["coupons.html", "Coupons", null],
  ["inquiries.html", "Inquiries", null],
  ["content.html", "Website Content", "can_manage_cms"],
  ["ai-settings.html", "AI Assistant", "can_manage_ai"],
  ["audit-logs.html", "Audit Logs", "can_view_audit_logs"],
];

export async function mountShell(title) {
  if (!session.token) { window.location.replace("login.html"); return null; }
  let me;
  try {
    me = await api("/admin/auth/me/"); // server verifies token + role on every page load
  } catch {
    session.clear();
    window.location.replace("login.html");
    return null;
  }
  const caps = me.capabilities || {};
  const here = location.pathname.split("/").pop() || "index.html";
  const link = (href, label) => `<a href="${href}" class="${here === href ? "is-active" : ""}">${esc(label)}</a>`;
  const allowed = NAV.filter(([, , cap]) => !cap || caps[cap]);

  document.body.innerHTML = `
    <div class="app">
      <aside class="side" id="side">
        <div class="side__brand">SOLIN<small>ADMIN STUDIO</small></div>
        <nav class="side__nav">${allowed.map(([h, l]) => link(h, l)).join("")}</nav>
        <div class="side__sep">Technical</div>
        <nav class="side__nav"><a href="#" id="django-admin-link" target="_blank" rel="noopener">Django Admin ↗</a></nav>
      </aside>
      <div class="main">
        <header class="top">
          <div style="display:flex;gap:10px;align-items:center">
            <button class="btn btn--sm menu-btn" id="menu-btn" aria-label="Menu">☰</button>
            <h1>${esc(title)}</h1>
          </div>
          <div class="top__user"><span>${esc(me.user.full_name)} · <span class="badge badge--info">${esc(me.user.role)}</span></span>
            <button class="btn btn--sm" id="logout-btn">Sign out</button></div>
        </header>
        <main class="content" id="page"></main>
      </div>
    </div>`;

  document.getElementById("menu-btn").onclick = () => document.getElementById("side").classList.toggle("is-open");
  document.getElementById("logout-btn").onclick = async () => {
    try { await api("/admin/auth/logout/", { method: "POST" }); } catch { /* revoke best-effort */ }
    session.clear();
    window.location.href = "login.html";
  };
  const { CONFIG } = await import("./config.js");
  document.getElementById("django-admin-link").href = `${new URL(CONFIG.apiBase, location.origin).origin}/django-admin/`;
  return { me, caps, root: document.getElementById("page") };
}
