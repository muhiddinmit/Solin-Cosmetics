import { api } from "../api.js";
import { badge, dt, esc, krw, openModal, pager, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Orders");
const NEXT = {
  PENDING_PAYMENT: ["CANCELLED"], CONFIRMED: ["PROCESSING", "CANCELLED"], PROCESSING: ["SHIPPED", "CANCELLED"],
  SHIPPED: ["DELIVERED"], DELIVERED: [], CANCELLED: [], REFUNDED: [],
};
const state = { q: new URLSearchParams(location.search).get("q") || "", status: "", payment_status: "", page: 1 };

async function load() {
  const qs = new URLSearchParams({ ...Object.fromEntries(Object.entries(state).filter(([, v]) => v)) });
  const d = await api(`/admin/orders/?${qs}`);
  document.getElementById("olist").innerHTML = d.results.map((o) => `<tr><td><a href="#" data-o="${esc(o.order_number)}">${esc(o.order_number)}</a></td><td>${esc(o.recipient_name)}<div class="muted">${esc(o.customer_email)}</div></td><td>${badge(o.status)}</td><td>${badge(o.payment_status)}</td><td class="num">${krw(o.grand_total)}</td><td>${dt(o.created_at)}</td></tr>`).join("") || '<tr><td colspan="6" class="empty">No orders match</td></tr>';
  const host = document.getElementById("opager"); host.innerHTML = "";
  host.appendChild(pager(d, (p) => { state.page = p; load().catch(showError); }));
}

async function openOrder(num) {
  const { order: o } = await api(`/admin/orders/${encodeURIComponent(num)}/`);
  const next = NEXT[o.status] || [];
  const m = openModal(`Order ${o.order_number}`, `
    <div class="row"><div><div class="muted">Status</div>${badge(o.status)}</div><div><div class="muted">Payment</div>${badge(o.payment_status)}</div><div><div class="muted">Total</div><strong>${krw(o.grand_total)}</strong></div><div><div class="muted">Placed</div>${dt(o.created_at)}</div></div>
    <h4 style="margin:16px 0 6px">Recipient</h4><p>${esc(o.recipient_name)} · ${esc(o.recipient_email)} · ${esc(o.recipient_phone)}</p><p class="muted">${esc(Object.values(o.shipping_address_snapshot || {}).join(", "))}</p>
    <h4 style="margin:16px 0 6px">Items</h4><div class="table-wrap"><table><tbody>${o.items.map((i) => `<tr><td>${esc(i.product_name_snapshot)}<div class="muted">${esc(i.variant_name_snapshot)} · ${esc(i.sku_snapshot)}</div></td><td class="num">${i.quantity} × ${krw(i.effective_unit_price)}</td><td class="num">${krw(i.line_total)}</td></tr>`).join("")}
      <tr><td colspan="2" class="num muted">Subtotal / Discount / Shipping</td><td class="num">${krw(o.subtotal_amount)} / −${krw(o.discount_amount)} / ${krw(o.shipping_fee)}</td></tr></tbody></table></div>
    <h4 style="margin:16px 0 6px">Payments</h4>${o.payments.map((p) => `<p>${esc(p.provider)} · ${badge(p.status)} · ${krw(p.amount)}${Number(p.refunded_amount) ? ` (refunded ${krw(p.refunded_amount)})` : ""}</p>`).join("") || '<p class="muted">No payment records.</p>'}
    <p class="muted" style="margin-top:6px">Gateway refunds are processed once the payment integrations (Phase 8) are live; no refund is simulated here.</p>
    <h4 style="margin:16px 0 6px">Fulfilment</h4>
    <div class="row"><div class="field"><label>Carrier</label><input class="input" id="carrier" value="${esc(o.tracking_carrier)}"></div><div class="field"><label>Tracking number</label><input class="input" id="trk" value="${esc(o.tracking_number)}"></div>
    <div class="field"><label>Move to status</label><select class="select" id="newstatus"><option value="">— keep ${esc(o.status)} —</option>${next.map((s) => `<option>${s}</option>`).join("")}</select></div></div>
    <div class="field"><label>Note (kept in timeline)</label><input class="input" id="note"></div>
    <h4 style="margin:16px 0 6px">Timeline</h4>${o.status_history.map((h) => `<p class="muted">${dt(h.created_at)} · ${esc(h.from_status)} → <strong>${esc(h.to_status)}</strong> · ${esc(h.changed_by_email)} ${esc(h.note)}</p>`).join("") || '<p class="muted">No changes yet.</p>'}`,
    `<button class="btn" data-close>Close</button><button class="btn btn--primary" id="save">Save changes</button>`);
  m.el.querySelector("#save").onclick = async () => {
    const body = { tracking_carrier: m.el.querySelector("#carrier").value, tracking_number: m.el.querySelector("#trk").value, note: m.el.querySelector("#note").value };
    const s = m.el.querySelector("#newstatus").value; if (s) body.status = s;
    try { await api(`/admin/orders/${encodeURIComponent(num)}/`, { method: "PATCH", body }); toast("Order updated."); m.close(); load(); } catch (e) { showError(e); }
  };
}

if (ctx) {
  const sel = (id, label, vals) => `<select class="select" id="${id}" style="width:170px"><option value="">${label}</option>${vals.map((v) => `<option>${v}</option>`).join("")}</select>`;
  ctx.root.innerHTML = `<div class="toolbar"><div class="toolbar__left"><input class="input" style="width:240px" id="q" placeholder="Order #, name, email" value="${esc(state.q)}">${sel("fs", "All statuses", Object.keys(NEXT))}${sel("fp", "All payments", ["UNPAID", "PAID", "FAILED", "PARTIALLY_REFUNDED", "REFUNDED"])}</div></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Order</th><th>Customer</th><th>Status</th><th>Payment</th><th class="num">Total</th><th>Placed</th></tr></thead><tbody id="olist"></tbody></table></div><div id="opager"></div></div>`;
  let t;
  document.getElementById("q").oninput = (e) => { clearTimeout(t); t = setTimeout(() => { state.q = e.target.value.trim(); state.page = 1; load().catch(showError); }, 300); };
  document.getElementById("fs").onchange = (e) => { state.status = e.target.value; state.page = 1; load().catch(showError); };
  document.getElementById("fp").onchange = (e) => { state.payment_status = e.target.value; state.page = 1; load().catch(showError); };
  document.getElementById("olist").onclick = (e) => { const a = e.target.closest("[data-o]"); if (a) { e.preventDefault(); openOrder(a.dataset.o).catch(showError); } };
  load().catch(showError);
}
