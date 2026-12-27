import { api } from "../api.js";
import { badge, dt, esc, openModal, pager, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Inquiries");
const state = { status: "", page: 1 };
let rows = [];

async function load() {
  const qs = new URLSearchParams(Object.entries(state).filter(([, v]) => v));
  const d = await api(`/admin/inquiries/?${qs}`);
  rows = d.results;
  document.getElementById("list").innerHTML = rows.map((m) => `<tr><td><strong>${esc(m.subject)}</strong><div class="muted">${esc(m.name)} · ${esc(m.email)}</div></td><td>${badge(m.status)}</td><td>${dt(m.created_at)}</td><td><button class="btn btn--sm" data-m="${esc(m.id)}">Open</button></td></tr>`).join("") || '<tr><td colspan="4" class="empty">No inquiries</td></tr>';
  document.getElementById("subs").textContent = d.newsletter_subscribers.filter((s) => s.is_active).map((s) => s.email).join(", ") || "No subscribers yet.";
  const host = document.getElementById("pg"); host.innerHTML = "";
  host.appendChild(pager(d, (p) => { state.page = p; load().catch(showError); }));
}

function open(msg) {
  const m = openModal(msg.subject, `<p class="muted">${esc(msg.name)} &lt;${esc(msg.email)}&gt; · ${dt(msg.created_at)}</p><p style="margin:12px 0;white-space:pre-wrap">${esc(msg.message)}</p>
    <div class="row"><div class="field"><label>Status</label><select class="select" id="st">${["NEW", "IN_PROGRESS", "RESOLVED", "ARCHIVED"].map((s) => `<option ${s === msg.status ? "selected" : ""}>${s}</option>`).join("")}</select></div></div>
    <div class="field"><label>Internal notes</label><textarea class="textarea" id="notes">${esc(msg.admin_notes)}</textarea></div>`,
    `<a class="btn" href="mailto:${esc(msg.email)}?subject=${encodeURIComponent("Re: " + msg.subject)}">Reply by email</a><span style="flex:1"></span><button class="btn" data-close>Close</button><button class="btn btn--primary" id="save">Save</button>`);
  m.el.querySelector("#save").onclick = async () => {
    try { await api(`/admin/inquiries/${msg.id}/`, { method: "PATCH", body: { status: m.el.querySelector("#st").value, admin_notes: m.el.querySelector("#notes").value } }); toast("Updated."); m.close(); load(); } catch (e) { showError(e); }
  };
}

if (ctx) {
  ctx.root.innerHTML = `<div class="toolbar"><select class="select" id="fs" style="width:180px"><option value="">All statuses</option><option>NEW</option><option>IN_PROGRESS</option><option>RESOLVED</option><option>ARCHIVED</option></select></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th>Inquiry</th><th>Status</th><th>Received</th><th></th></tr></thead><tbody id="list"></tbody></table></div><div id="pg"></div></div>
    <div class="card"><h2>Newsletter subscribers</h2><p class="muted" id="subs" style="word-break:break-all"></p></div>`;
  document.getElementById("fs").onchange = (e) => { state.status = e.target.value; state.page = 1; load().catch(showError); };
  document.getElementById("list").onclick = (e) => { const b = e.target.closest("[data-m]"); if (b) open(rows.find((r) => r.id === b.dataset.m)); };
  load().catch(showError);
}
