import { api } from "../api.js";
import { mediaUrl } from "../config.js";
import { badge, confirmBox, esc, formData, openModal, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Categories & Brands");
let cats = [];

function catForm(c = null) {
  const parents = cats.filter((x) => !x.parent && (!c || x.id !== c.id));
  return `<form id="cform">
    <div class="row"><div class="field"><label>Name</label><input class="input" name="name" value="${esc(c?.name)}" required></div>
    <div class="field"><label>Parent (blank = main category)</label><select class="select" name="parent"><option value="">— Main category —</option>${parents.map((p) => `<option value="${esc(p.id)}" ${c?.parent === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select></div></div>
    <div class="field"><label>Description</label><textarea class="textarea" name="description">${esc(c?.description)}</textarea></div>
    <div class="row"><div class="field"><label>Display order</label><input class="input" type="number" name="display_order" value="${c?.display_order ?? 0}"></div>
    <div class="field"><label>Image</label><input type="file" name="image" accept="image/*">${c?.image_url ? `<img class="thumb" style="margin-top:6px" src="${esc(mediaUrl(c.image_url))}" alt=""><label class="check"><input type="checkbox" name="remove_image"> Remove current image</label>` : ""}</div></div>
    <label class="check"><input type="checkbox" name="is_active" ${!c || c.is_active ? "checked" : ""}> Active</label>
    <label class="check"><input type="checkbox" name="is_featured" ${c?.is_featured ? "checked" : ""}> Featured on homepage</label></form>`;
}

function toForm(form) {
  const fd = new FormData();
  const d = formData(form);
  Object.entries(d).forEach(([k, v]) => { if (k !== "parent" || v) fd.append(k, v); });
  if (!d.parent) fd.append("parent", "");
  const f = form.querySelector('[name="image"]').files[0];
  if (f) fd.append("image", f);
  return fd;
}

function catModal(c = null) {
  const m = openModal(c ? `Edit ${c.name}` : "New category", catForm(c),
    `${c ? '<button class="btn btn--danger" id="del">Delete</button><span style="flex:1"></span>' : ""}<button class="btn" data-close>Cancel</button><button class="btn btn--primary" id="save">Save</button>`);
  m.el.querySelector("#save").onclick = async () => {
    try {
      const form = m.el.querySelector("#cform");
      const fd = toForm(form);
      await api(c ? `/admin/categories/${c.id}/` : "/admin/categories/", { method: c ? "PATCH" : "POST", form: fd });
      toast("Saved."); m.close(); load();
    } catch (e) { showError(e); }
  };
  m.el.querySelector("#del")?.addEventListener("click", async () => {
    if (!confirmBox(`Delete "${c.name}" and its subcategories?`)) return;
    try { await api(`/admin/categories/${c.id}/`, { method: "DELETE" }); toast("Deleted."); m.close(); load(); } catch (e) { showError(e); }
  });
}

function brandModal(b = null) {
  const m = openModal(b ? `Edit ${b.name}` : "New brand", `<form id="bform">
    <div class="row"><div class="field"><label>Name</label><input class="input" name="name" value="${esc(b?.name)}" required></div><div class="field"><label>Origin country</label><input class="input" name="origin_country" value="${esc(b?.origin_country || "South Korea")}"></div></div>
    <div class="field"><label>Story</label><textarea class="textarea" name="story">${esc(b?.story)}</textarea></div>
    <label class="check"><input type="checkbox" name="is_active" ${!b || b.is_active ? "checked" : ""}> Active</label>
    <label class="check"><input type="checkbox" name="is_featured" ${b?.is_featured ? "checked" : ""}> Featured</label></form>`,
    `${b ? '<button class="btn btn--danger" id="del">Delete</button><span style="flex:1"></span>' : ""}<button class="btn" data-close>Cancel</button><button class="btn btn--primary" id="save">Save</button>`);
  m.el.querySelector("#save").onclick = async () => {
    try {
      await api(b ? `/admin/brands/${b.id}/` : "/admin/brands/", { method: b ? "PATCH" : "POST", body: formData(m.el.querySelector("#bform")) });
      toast("Saved."); m.close(); load();
    } catch (e) { showError(e); }
  };
  m.el.querySelector("#del")?.addEventListener("click", async () => {
    if (!confirmBox(`Delete brand "${b.name}"?`)) return;
    try { await api(`/admin/brands/${b.id}/`, { method: "DELETE" }); toast("Deleted."); m.close(); load(); } catch (e) { showError(e); }
  });
}

let brands = [];
async function load() {
  const [c, b] = await Promise.all([api("/admin/categories/"), api("/admin/brands/")]);
  cats = c.categories; brands = b.brands;
  const main = cats.filter((x) => !x.parent);
  document.getElementById("cats").innerHTML = main.map((p) => {
    const subs = cats.filter((x) => x.parent === p.id);
    const row = (x, sub) => `<tr><td>${sub ? "&nbsp;&nbsp;↳ " : "<strong>"}${esc(x.name)}${sub ? "" : "</strong>"}</td><td class="num">${x.product_count}</td><td class="num">${x.display_order}</td><td>${x.is_active ? badge("APPROVED").replace("APPROVED", "Active") : '<span class="badge">Hidden</span>'}</td><td><button class="btn btn--sm" data-ec="${esc(x.id)}">Edit</button></td></tr>`;
    return row(p, false) + subs.map((s) => row(s, true)).join("");
  }).join("") || '<tr><td colspan="5" class="empty">No categories</td></tr>';
  document.getElementById("brands").innerHTML = brands.map((x) => `<tr><td>${esc(x.name)}</td><td>${esc(x.origin_country)}</td><td class="num">${x.product_count}</td><td>${x.is_active ? "Active" : "Hidden"}</td><td><button class="btn btn--sm" data-eb="${esc(x.id)}">Edit</button></td></tr>`).join("") || '<tr><td colspan="5" class="empty">No brands</td></tr>';
}

if (ctx) {
  ctx.root.innerHTML = `<div class="grid two" style="grid-template-columns:1fr 1fr">
    <div class="card"><div class="toolbar"><h2 style="margin:0">Categories</h2><button class="btn btn--primary btn--sm" id="nc">+ Category</button></div><div class="table-wrap"><table><thead><tr><th>Name</th><th class="num">Products</th><th class="num">Order</th><th>Status</th><th></th></tr></thead><tbody id="cats"></tbody></table></div></div>
    <div class="card" style="margin-top:0"><div class="toolbar"><h2 style="margin:0">Brands</h2><button class="btn btn--primary btn--sm" id="nb">+ Brand</button></div><div class="table-wrap"><table><thead><tr><th>Name</th><th>Origin</th><th class="num">Products</th><th>Status</th><th></th></tr></thead><tbody id="brands"></tbody></table></div></div></div>`;
  document.getElementById("nc").onclick = () => catModal();
  document.getElementById("nb").onclick = () => brandModal();
  ctx.root.addEventListener("click", (e) => {
    const c = e.target.closest("[data-ec]"), b = e.target.closest("[data-eb]");
    if (c) catModal(cats.find((x) => x.id === c.dataset.ec));
    if (b) brandModal(brands.find((x) => x.id === b.dataset.eb));
  });
  load().catch(showError);
}
