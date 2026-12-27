import { api } from "../api.js";
import { dt, esc, krw, openModal, pager, showError, toast, badge } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Customers");
const state = { q: "", role: "", page: 1 };
let rows = [];

async function load() {
  const qs = new URLSearchParams(Object.entries(state).filter(([, v]) => v));
  const d = await api(`/admin/customers/?${qs}`);
  rows = d.results;
  document.getElementById("list").innerHTML = rows.map((u) => `<tr><td>${esc(u.full_name)}<div class="muted">${esc(u.email)}</div></td><td>${badge(u.role)}</td><td>${u.is_active ? '<span class="badge badge--ok">Active</span>' : '<span class="badge badge--bad">Deactivated</span>'}</td><td class="num">${u.order_count}</td><td class="num">${krw(u.total_spent)}</td><td>${dt(u.date_joined)}</td><td><button class="btn btn--sm" data-u="${esc(u.id)}">Manage</button></td></tr>`).join("") || '<tr><td colspan="7" class="empty">No accounts</td></tr>';
  const host = document.getElementById("pg"); host.innerHTML = "";
  host.appendChild(pager(d, (p) => { state.page = p; load().catch(showError); }));
}

function manage(u) {
  const isSuper = ctx.me.user.role === "SUPER_ADMIN";
  const m = openModal(`Account: ${u.email}`, `<form id="f">
    <div class="row"><div class="field"><label>First name</label><input class="input" name="first_name" value="${esc(u.first_name)}"></div><div class="field"><label>Last name</label><input class="input" name="last_name" value="${esc(u.last_name)}"></div><div class="field"><label>Phone</label><input class="input" name="phone_number" value="${esc(u.phone_number)}"></div></div>
    <p class="muted">Skin: ${esc(u.skin_type || "—")} · Hair: ${esc(u.hair_type || "—")} · Email verified: ${u.is_email_verified ? "yes" : "no"}</p>
    ${isSuper ? `<div class="field" style="margin-top:12px"><label>Role (Super Admin only)</label><select class="select" name="role">${["CUSTOMER", "STAFF", "ADMIN", "SUPER_ADMIN"].map((r) => `<option ${r === u.role ? "selected" : ""}>${r}</option>`).join("")}</select></div>` : ""}
    <label class="check"><input type="checkbox" name="is_active" ${u.is_active ? "checked" : ""}> Account active</label></form>`,
    `<button class="btn" data-close>Cancel</button><button class="btn btn--primary" id="save">Save</button>`);
  m.el.querySelector("#save").onclick = async () => {
    const f = m.el.querySelector("#f");
    const body = { first_name: f.first_name.value, last_name: f.last_name.value, phone_number: f.phone_number.value, is_active: f.is_active.checked };
    if (f.role && f.role.value !== u.role) body.role = f.role.value;
    try { await api(`/admin/customers/${u.id}/`, { method: "PATCH", body }); toast("Account updated."); m.close(); load(); } catch (e) { showError(e); }
  };
}

if (ctx) {
  ctx.root.innerHTML = `<div class="toolbar"><div class="toolbar__left"><input class="input" style="width:260px" id="q" placeholder="Search name or email">${ctx.me.user.role === "SUPER_ADMIN" ? `<select class="select" id="role" style="width:170px"><option value="">Customers</option><option>STAFF</option><option>ADMIN</option><option>SUPER_ADMIN</option></select>` : ""}</div></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Account</th><th>Role</th><th>Status</th><th class="num">Orders</th><th class="num">Spent</th><th>Joined</th><th></th></tr></thead><tbody id="list"></tbody></table></div><div id="pg"></div></div>`;
  let t;
  document.getElementById("q").oninput = (e) => { clearTimeout(t); t = setTimeout(() => { state.q = e.target.value.trim(); state.page = 1; load().catch(showError); }, 300); };
  document.getElementById("role")?.addEventListener("change", (e) => { state.role = e.target.value; state.page = 1; load().catch(showError); });
  document.getElementById("list").onclick = (e) => { const b = e.target.closest("[data-u]"); if (b) manage(rows.find((r) => r.id === b.dataset.u)); };
  load().catch(showError);
}
