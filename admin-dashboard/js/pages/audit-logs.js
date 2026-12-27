import { api } from "../api.js";
import { dt, esc, pager, showError } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Audit Logs");
const state = { module: "", page: 1 };

async function load() {
  const qs = new URLSearchParams(Object.entries(state).filter(([, v]) => v));
  const d = await api(`/admin/audit-logs/?${qs}`);
  document.getElementById("list").innerHTML = d.results.map((l) => `<tr><td>${dt(l.created_at)}</td><td>${esc(l.actor_email)}<div class="muted">${esc(l.actor_role_snapshot)}</div></td><td><span class="badge">${esc(l.action)}</span></td><td>${esc(l.target_module)}</td><td>${esc(l.summary)}</td><td class="muted">${esc(l.ip_address || "")}</td></tr>`).join("") || '<tr><td colspan="6" class="empty">No activity</td></tr>';
  const host = document.getElementById("pg"); host.innerHTML = "";
  host.appendChild(pager(d, (p) => { state.page = p; load().catch(showError); }));
}

if (ctx) {
  ctx.root.innerHTML = `<div class="toolbar"><select class="select" id="m" style="width:200px"><option value="">All modules</option>${["AUTH", "PRODUCTS", "CATEGORIES", "BRANDS", "ORDERS", "CUSTOMERS", "COUPONS", "INQUIRIES", "REVIEWS", "HERO", "CMS", "AI"].map((m) => `<option>${m}</option>`).join("")}</select></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>When</th><th>Administrator</th><th>Action</th><th>Module</th><th>Summary</th><th>IP</th></tr></thead><tbody id="list"></tbody></table></div><div id="pg"></div></div>`;
  document.getElementById("m").onchange = (e) => { state.module = e.target.value; state.page = 1; load().catch(showError); };
  load().catch(showError);
}
