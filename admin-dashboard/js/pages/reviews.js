import { api } from "../api.js";
import { badge, confirmBox, dt, esc, pager, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Review Moderation");
const state = { status: "PENDING", page: 1 };

async function load() {
  const d = await api(`/admin/reviews/?status=${state.status}&page=${state.page}`);
  document.getElementById("list").innerHTML = d.results.map((r) => `<tr data-id="${esc(r.id)}">
    <td><strong>${esc(r.product_name)}</strong><div class="muted">${esc(r.customer_name)} · ${esc(r.customer_email)}</div></td>
    <td>${"★".repeat(r.rating)}${"☆".repeat(5 - r.rating)}${r.is_verified_purchase ? '<div><span class="badge badge--ok">Verified</span></div>' : ""}</td>
    <td style="max-width:380px"><strong>${esc(r.title)}</strong><div class="muted">${esc(r.comment)}</div></td>
    <td>${badge(r.moderation_status)}<div class="muted">${dt(r.created_at)}</div></td>
    <td style="white-space:nowrap"><button class="btn btn--sm" data-d="APPROVE">Approve</button> <button class="btn btn--sm" data-d="REJECT">Reject</button> <button class="btn btn--sm btn--danger" data-del>Delete</button></td></tr>`).join("") || '<tr><td colspan="5" class="empty">Nothing in this queue</td></tr>';
  const host = document.getElementById("pg"); host.innerHTML = "";
  host.appendChild(pager(d, (p) => { state.page = p; load().catch(showError); }));
}

if (ctx) {
  ctx.root.innerHTML = `<div class="toolbar"><select class="select" id="st" style="width:180px"><option value="PENDING">Pending</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option><option value="ALL">All</option></select></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Product / Customer</th><th>Rating</th><th>Review</th><th>Status</th><th></th></tr></thead><tbody id="list"></tbody></table></div><div id="pg"></div></div>`;
  document.getElementById("st").onchange = (e) => { state.status = e.target.value; state.page = 1; load().catch(showError); };
  document.getElementById("list").onclick = async (e) => {
    const tr = e.target.closest("tr[data-id]"); if (!tr) return;
    const id = tr.dataset.id;
    try {
      const dec = e.target.closest("[data-d]");
      if (dec) {
        const note = dec.dataset.d === "REJECT" ? window.prompt("Reason for rejection (optional):") || "" : "";
        await api(`/admin/reviews/${id}/moderate/`, { method: "POST", body: { decision: dec.dataset.d, note } });
        toast(`Review ${dec.dataset.d.toLowerCase()}d.`); load();
      } else if (e.target.closest("[data-del]") && confirmBox("Permanently delete this review?")) {
        await api(`/admin/reviews/${id}/`, { method: "DELETE" }); toast("Review deleted."); load();
      }
    } catch (ex) { showError(ex); }
  };
  load().catch(showError);
}
