import { api } from "../api.js";
import { confirmBox, dt, esc, formData, krw, openModal, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Coupons");
let coupons = [];
const toLocal = (s) => (s ? new Date(s).toISOString().slice(0, 16) : "");

async function load() {
  coupons = (await api("/admin/coupons/")).coupons;
  document.getElementById("list").innerHTML = coupons.map((c) => `<tr><td><strong>${esc(c.code)}</strong><div class="muted">${esc(c.description)}</div></td><td>${c.discount_type === "PERCENTAGE" ? `${esc(c.discount_value)}%` : krw(c.discount_value)}</td><td class="num">${krw(c.min_order_amount)}</td><td>${dt(c.valid_until)}</td><td class="num">${c.times_used}${c.usage_limit_total ? ` / ${c.usage_limit_total}` : ""}</td><td>${c.is_active ? '<span class="badge badge--ok">Active</span>' : '<span class="badge">Off</span>'}</td><td><button class="btn btn--sm" data-e="${esc(c.id)}">Edit</button></td></tr>`).join("") || '<tr><td colspan="7" class="empty">No coupons</td></tr>';
}

function modal(c = null) {
  const m = openModal(c ? `Edit ${c.code}` : "New coupon", `<form id="f">
    <div class="row"><div class="field"><label>Code</label><input class="input" name="code" value="${esc(c?.code)}" required></div><div class="field"><label>Type</label><select class="select" name="discount_type"><option value="PERCENTAGE" ${c?.discount_type === "PERCENTAGE" ? "selected" : ""}>Percentage</option><option value="FIXED_AMOUNT" ${c?.discount_type === "FIXED_AMOUNT" ? "selected" : ""}>Fixed amount (KRW)</option></select></div><div class="field"><label>Value</label><input class="input" type="number" step="0.01" name="discount_value" value="${esc(c?.discount_value)}" required></div></div>
    <div class="field"><label>Description</label><input class="input" name="description" value="${esc(c?.description)}"></div>
    <div class="row"><div class="field"><label>Min order (KRW)</label><input class="input" type="number" name="min_order_amount" value="${esc(c?.min_order_amount ?? 0)}"></div><div class="field"><label>Max discount (KRW, optional)</label><input class="input" type="number" name="max_discount_amount" value="${esc(c?.max_discount_amount ?? "")}"></div></div>
    <div class="row"><div class="field"><label>Valid from</label><input class="input" type="datetime-local" name="valid_from" value="${toLocal(c?.valid_from || new Date())}"></div><div class="field"><label>Valid until</label><input class="input" type="datetime-local" name="valid_until" value="${toLocal(c?.valid_until)}" required></div></div>
    <div class="row"><div class="field"><label>Total usage limit (optional)</label><input class="input" type="number" name="usage_limit_total" value="${esc(c?.usage_limit_total ?? "")}"></div><div class="field"><label>Per-customer limit</label><input class="input" type="number" name="usage_limit_per_user" value="${esc(c?.usage_limit_per_user ?? 1)}"></div></div>
    <label class="check"><input type="checkbox" name="is_active" ${!c || c.is_active ? "checked" : ""}> Active</label></form>`,
    `${c ? '<button class="btn btn--danger" id="del">Delete</button><span style="flex:1"></span>' : ""}<button class="btn" data-close>Cancel</button><button class="btn btn--primary" id="save">Save</button>`);
  m.el.querySelector("#save").onclick = async () => {
    const d = formData(m.el.querySelector("#f"));
    ["max_discount_amount", "usage_limit_total"].forEach((k) => { if (d[k] === "") d[k] = null; });
    ["valid_from", "valid_until"].forEach((k) => { if (d[k]) d[k] = new Date(d[k]).toISOString(); });
    try { await api(c ? `/admin/coupons/${c.id}/` : "/admin/coupons/", { method: c ? "PATCH" : "POST", body: d }); toast("Saved."); m.close(); load(); } catch (e) { showError(e); }
  };
  m.el.querySelector("#del")?.addEventListener("click", async () => {
    if (!confirmBox(`Delete coupon ${c.code}?`)) return;
    try { await api(`/admin/coupons/${c.id}/`, { method: "DELETE" }); toast("Deleted."); m.close(); load(); } catch (e) { showError(e); }
  });
}

if (ctx) {
  ctx.root.innerHTML = `<div class="toolbar"><span></span><button class="btn btn--primary" id="new">+ New coupon</button></div><div class="card"><div class="table-wrap"><table><thead><tr><th>Code</th><th>Discount</th><th class="num">Min order</th><th>Expires</th><th class="num">Used</th><th>Status</th><th></th></tr></thead><tbody id="list"></tbody></table></div></div>`;
  document.getElementById("new").onclick = () => modal();
  document.getElementById("list").onclick = (e) => { const b = e.target.closest("[data-e]"); if (b) modal(coupons.find((c) => c.id === b.dataset.e)); };
  load().catch(showError);
}
