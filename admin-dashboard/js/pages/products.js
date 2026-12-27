import { api } from "../api.js";
import { mediaUrl } from "../config.js";
import { badge, confirmBox, esc, formData, krw, openModal, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Products");
let taxonomy = { categories: [], brands: [], ingredients: [], benefits: [] };
let filters = { q: "", is_active: "" };

const opts = (items, sel, label = (i) => i.name) => items.map((i) => `<option value="${esc(i.id)}" ${String(i.id) === String(sel) ? "selected" : ""}>${esc(label(i))}</option>`).join("");

async function load() {
  const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
  const d = await api(`/admin/products/?${qs}`);
  const rows = d.results.map((p) => {
    const img = p.images.find((i) => i.is_primary) || p.images[0];
    return `<tr>
      <td>${img ? `<img class="thumb" src="${esc(mediaUrl(img.image_url))}" alt="">` : '<div class="thumb"></div>'}</td>
      <td><strong>${esc(p.name)}</strong><div class="muted">${esc(p.brand_name)} · ${esc(p.sku_prefix)}</div></td>
      <td>${esc(p.category_name)}</td>
      <td class="num">${krw(p.effective_price)}${p.discount_price ? `<div class="muted"><s>${krw(p.base_price)}</s></div>` : ""}</td>
      <td class="num">${p.total_available_stock}</td>
      <td>${p.is_active ? badge("APPROVED").replace("APPROVED", "Active") : '<span class="badge">Archived</span>'}</td>
      <td><button class="btn btn--sm" data-edit="${esc(p.id)}">Edit</button></td></tr>`;
  }).join("");
  document.getElementById("plist").innerHTML = rows || '<tr><td colspan="7" class="empty">No products</td></tr>';
}

function productForm(p = null) {
  const v = (k, d = "") => esc(p ? (p[k] ?? d) : d);
  return `<form id="pform">
    <div class="row">
      <div class="field"><label>Name</label><input class="input" name="name" value="${v("name")}" required></div>
      <div class="field"><label>SKU prefix</label><input class="input" name="sku_prefix" value="${v("sku_prefix")}" required></div>
    </div>
    <div class="row">
      <div class="field"><label>Brand</label><select class="select" name="brand">${opts(taxonomy.brands, p?.brand)}</select></div>
      <div class="field"><label>Category</label><select class="select" name="category">${opts(taxonomy.categories, p?.category, (c) => (c.parent_name ? `${c.parent_name} › ` : "") + c.name)}</select></div>
    </div>
    <div class="row">
      <div class="field"><label>Base price (KRW)</label><input class="input" type="number" min="1" step="100" name="base_price" value="${v("base_price")}" required></div>
      <div class="field"><label>Discount price (KRW, optional)</label><input class="input" type="number" min="1" step="100" name="discount_price" value="${v("discount_price")}"></div>
      ${p ? "" : `<div class="field"><label>Initial stock</label><input class="input" type="number" min="0" name="initial_stock" value="25"></div>`}
    </div>
    <div class="field"><label>Short description</label><input class="input" name="short_description" value="${v("short_description")}"></div>
    <div class="field"><label>Description</label><textarea class="textarea" name="description" required>${v("description")}</textarea></div>
    <div class="field"><label>Full INCI ingredients</label><textarea class="textarea" name="full_ingredients_text">${v("full_ingredients_text")}</textarea></div>
    <div class="field"><label>Usage instructions</label><textarea class="textarea" name="usage_instructions">${v("usage_instructions")}</textarea></div>
    <div class="row">
      <div class="field"><label>Skin types (comma-separated codes)</label><input class="input" name="suitable_skin_types" value="${esc((p?.suitable_skin_types || []).join(","))}" placeholder="DRY,SENSITIVE"><span class="hint">DRY, OILY, COMBINATION, SENSITIVE, NORMAL, ACNE_PRONE, MATURE</span></div>
      <div class="field"><label>Hair types</label><input class="input" name="suitable_hair_types" value="${esc((p?.suitable_hair_types || []).join(","))}" placeholder="DAMAGED,CURLY"></div>
    </div>
    <div class="row">
      <div class="field"><label>Key ingredients</label><select class="select" multiple size="5" name="ingredient_ids">${taxonomy.ingredients.map((i) => `<option value="${esc(i.id)}" ${p?.ingredient_ids?.includes(String(i.id)) ? "selected" : ""}>${esc(i.name)}</option>`).join("")}</select></div>
      <div class="field"><label>Benefits</label><select class="select" multiple size="5" name="benefit_ids">${taxonomy.benefits.map((i) => `<option value="${esc(i.id)}" ${p?.benefit_ids?.includes(String(i.id)) ? "selected" : ""}>${esc(i.name)}</option>`).join("")}</select></div>
    </div>
    <label class="check"><input type="checkbox" name="is_active" ${!p || p.is_active ? "checked" : ""}> Active (visible on storefront)</label>
    <label class="check"><input type="checkbox" name="is_featured" ${p?.is_featured ? "checked" : ""}> Featured</label>
    <label class="check"><input type="checkbox" name="is_trending" ${p?.is_trending ? "checked" : ""}> Trending</label>
  </form>`;
}

function readProduct(form) {
  const d = formData(form);
  const csv = (s) => s.split(",").map((x) => x.trim().toUpperCase()).filter(Boolean);
  d.suitable_skin_types = csv(d.suitable_skin_types || "");
  d.suitable_hair_types = csv(d.suitable_hair_types || "");
  d.ingredient_ids = [...form.ingredient_ids.selectedOptions].map((o) => o.value);
  d.benefit_ids = [...form.benefit_ids.selectedOptions].map((o) => o.value);
  d.discount_price = d.discount_price === "" ? null : d.discount_price;
  if (d.initial_stock !== undefined) d.initial_stock = Number(d.initial_stock);
  return d;
}

function openCreate() {
  const m = openModal("New product", productForm(), `<button class="btn" data-close>Cancel</button><button class="btn btn--primary" id="save">Create product</button>`);
  m.el.querySelector("#save").onclick = async () => {
    try {
      await api("/admin/products/", { method: "POST", body: readProduct(m.el.querySelector("#pform")) });
      toast("Product created."); m.close(); load();
    } catch (e) { showError(e); }
  };
}

async function openEdit(id) {
  const { product: p } = await api(`/admin/products/${id}/`);
  const m = openModal(`Edit: ${p.name}`, `
    <div class="tabs"><button class="tab is-active" data-t="info">Details</button><button class="tab" data-t="media">Images</button><button class="tab" data-t="var">Variants & stock</button></div>
    <div data-pane="info">${productForm(p)}</div>
    <div data-pane="media" hidden></div>
    <div data-pane="var" hidden></div>`,
    `<button class="btn btn--danger" id="del">Delete</button><span style="flex:1"></span><button class="btn" data-close>Close</button><button class="btn btn--primary" id="save">Save details</button>`);
  const el = m.el;
  el.querySelectorAll(".tab").forEach((t) => (t.onclick = () => {
    el.querySelectorAll(".tab").forEach((x) => x.classList.toggle("is-active", x === t));
    el.querySelectorAll("[data-pane]").forEach((pn) => (pn.hidden = pn.dataset.pane !== t.dataset.t));
  }));

  const renderMedia = (images) => {
    el.querySelector('[data-pane="media"]').innerHTML = `
      <div class="img-grid">${images.map((i) => `<div class="img-tile ${i.is_primary ? "is-primary" : ""}"><img src="${esc(mediaUrl(i.image_url))}" alt=""><div>${i.is_primary ? "Primary" : `<a href="#" data-prim="${esc(i.id)}">Make primary</a>`}</div><a href="#" data-delimg="${esc(i.id)}" style="color:var(--bad)">Delete</a></div>`).join("") || '<div class="empty">No images</div>'}</div>
      <div class="field"><label>Upload images (JPG/PNG/WebP/AVIF/GIF, multiple)</label><input type="file" id="imgs" multiple accept="image/*"><button class="btn btn--sm" id="upimg" style="margin-top:8px">Upload</button></div>`;
  };
  renderMedia(p.images);
  el.querySelector('[data-pane="media"]').addEventListener("click", async (e) => {
    const prim = e.target.closest("[data-prim]"), del = e.target.closest("[data-delimg]");
    try {
      if (prim) { e.preventDefault(); renderMedia((await api(`/admin/products/${id}/images/${prim.dataset.prim}/`, { method: "PATCH", body: { is_primary: true } })).images); }
      else if (del) { e.preventDefault(); if (confirmBox("Delete this image?")) renderMedia((await api(`/admin/products/${id}/images/${del.dataset.delimg}/`, { method: "DELETE" })).images); }
      else if (e.target.id === "upimg") {
        const files = el.querySelector("#imgs").files;
        if (!files.length) return toast("Choose at least one image.", "error");
        const fd = new FormData(); [...files].forEach((f) => fd.append("images", f));
        renderMedia((await api(`/admin/products/${id}/images/`, { method: "POST", form: fd })).images); toast("Uploaded.");
      }
    } catch (ex) { showError(ex); }
  });

  const renderVariants = async () => {
    const { product } = await api(`/admin/products/${id}/`);
    el.querySelector('[data-pane="var"]').innerHTML = `
      <div class="table-wrap"><table><thead><tr><th>SKU</th><th>Name</th><th>Price</th><th>Discount</th><th>On hand</th><th>Reserved</th><th>Low-stock at</th><th></th></tr></thead><tbody>
      ${product.variants.map((v) => `<tr data-vid="${esc(v.id)}"><td>${esc(v.sku)}</td><td><input class="input" name="name" value="${esc(v.name)}"></td><td><input class="input" type="number" name="price" value="${esc(v.price)}"></td><td><input class="input" type="number" name="discount_price" value="${esc(v.discount_price ?? "")}"></td><td><input class="input" type="number" min="0" name="quantity_on_hand" value="${v.quantity_on_hand}"></td><td class="num">${v.quantity_reserved}</td><td><input class="input" type="number" min="0" name="low_stock_threshold" value="${v.low_stock_threshold}"></td><td><button class="btn btn--sm" data-savev>Save</button> <button class="btn btn--sm btn--danger" data-delv>✕</button></td></tr>`).join("")}
      </tbody></table></div>
      <h4 style="margin:16px 0 8px">Add variant</h4>
      <form id="vform" class="row"><div class="field"><label>SKU</label><input class="input" name="sku" required></div><div class="field"><label>Name</label><input class="input" name="name" required></div><div class="field"><label>Price</label><input class="input" type="number" name="price" value="${esc(product.base_price)}"></div><div class="field"><label>Stock</label><input class="input" type="number" name="quantity_on_hand" value="0"></div></form>
      <button class="btn btn--sm" id="addv">Add variant</button>`;
  };
  await renderVariants();
  el.querySelector('[data-pane="var"]').addEventListener("click", async (e) => {
    const tr = e.target.closest("tr[data-vid]");
    try {
      if (e.target.closest("[data-savev]")) {
        const body = {};
        tr.querySelectorAll("input").forEach((i) => (body[i.name] = i.value));
        if (body.discount_price === "") body.discount_price = null;
        await api(`/admin/variants/${tr.dataset.vid}/`, { method: "PATCH", body }); toast("Variant saved."); renderVariants();
      } else if (e.target.closest("[data-delv]")) {
        if (confirmBox("Delete this variant?")) { await api(`/admin/variants/${tr.dataset.vid}/`, { method: "DELETE" }); renderVariants(); }
      } else if (e.target.id === "addv") {
        await api(`/admin/products/${id}/variants/`, { method: "POST", body: formData(el.querySelector("#vform")) }); toast("Variant added."); renderVariants();
      }
    } catch (ex) { showError(ex); }
  });

  el.querySelector("#save").onclick = async () => {
    try { await api(`/admin/products/${id}/`, { method: "PATCH", body: readProduct(el.querySelector("#pform")) }); toast("Saved."); load(); }
    catch (e) { showError(e); }
  };
  el.querySelector("#del").onclick = async () => {
    if (!confirmBox(`Delete "${p.name}"? Products with order history are archived instead.`)) return;
    try { const r = await api(`/admin/products/${id}/`, { method: "DELETE" }); toast(r.archived ? "Archived (has order history)." : "Deleted."); m.close(); load(); }
    catch (e) { showError(e); }
  };
}

if (ctx) {
  taxonomy = await api("/admin/taxonomy/");
  ctx.root.innerHTML = `<div class="toolbar"><div class="toolbar__left"><input class="input" style="width:260px" id="q" placeholder="Search name, SKU, brand…"><select class="select" id="act" style="width:150px"><option value="">All status</option><option value="true">Active</option><option value="false">Archived</option></select></div><button class="btn btn--primary" id="new">+ New product</button></div>
    <div class="card"><div class="table-wrap"><table><thead><tr><th></th><th>Product</th><th>Category</th><th class="num">Price</th><th class="num">Stock</th><th>Status</th><th></th></tr></thead><tbody id="plist"></tbody></table></div></div>`;
  let t;
  document.getElementById("q").oninput = (e) => { clearTimeout(t); t = setTimeout(() => { filters.q = e.target.value.trim(); load().catch(showError); }, 300); };
  document.getElementById("act").onchange = (e) => { filters.is_active = e.target.value; load().catch(showError); };
  document.getElementById("new").onclick = openCreate;
  document.getElementById("plist").onclick = (e) => { const b = e.target.closest("[data-edit]"); if (b) openEdit(b.dataset.edit).catch(showError); };
  load().catch(showError);
}
