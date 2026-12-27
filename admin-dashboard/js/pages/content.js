import { api } from "../api.js";
import { mediaUrl } from "../config.js";
import { confirmBox, esc, formData, openModal, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("Website Content");
let hero;

function preview() {
  const f = document.getElementById("hf");
  const op = Number(f.overlay_opacity.value);
  const align = f.text_alignment.value;
  let media = "";
  if (hero.media_type === "VIDEO" && hero.background_video_url) media = `<video class="hero-preview__media" src="${esc(mediaUrl(hero.background_video_url))}" ${hero.video_poster_url ? `poster="${esc(mediaUrl(hero.video_poster_url))}"` : ""} autoplay muted loop playsinline></video>`;
  else if (hero.media_type === "IMAGE" && hero.background_image_url) media = `<img class="hero-preview__media" src="${esc(mediaUrl(hero.background_image_url))}" alt="">`;
  document.getElementById("hp").innerHTML = `${media}<div class="hero-preview__ov" style="opacity:${op}"></div>
    <div class="hero-preview__txt" style="margin:${align === "CENTER" ? "0 auto" : align === "RIGHT" ? "0 0 0 auto" : "0"};text-align:${align.toLowerCase()}">
      <small>${esc(f.eyebrow_text.value)}</small><h4>${esc(f.title.value)}</h4><p>${esc(f.subtitle.value)}</p>
      <p style="margin-top:10px"><span class="badge">${esc(f.primary_cta_label.value)}</span> <span class="badge">${esc(f.secondary_cta_label.value)}</span></p></div>`;
  document.getElementById("opv").textContent = op.toFixed(2);
  document.getElementById("mt").textContent = hero.media_type === "NONE" ? "No media — storefront shows the editorial gradient." : `Active media: ${hero.media_type.toLowerCase()}`;
}

async function renderHero() {
  hero = (await api("/admin/cms/hero/")).hero;
  document.getElementById("pane").innerHTML = `
    <div class="card"><h2>Live preview</h2><div class="hero-preview" id="hp"></div><p class="muted" id="mt" style="margin-top:8px"></p></div>
    <div class="card"><h2>Hero media</h2>
      <div class="row"><div class="field"><label>Background image (replaces current)</label><input type="file" id="img" accept="image/*"></div>
      <div class="field"><label>Background video — MP4/WebM (replaces current)</label><input type="file" id="vid" accept="video/mp4,video/webm"></div>
      <div class="field"><label>Video poster (optional)</label><input type="file" id="poster" accept="image/*"></div></div>
      <button class="btn btn--primary btn--sm" id="up">Upload</button>
      <button class="btn btn--danger btn--sm" id="delimg" ${hero.background_image_url ? "" : "disabled"}>Delete image</button>
      <button class="btn btn--danger btn--sm" id="delvid" ${hero.background_video_url ? "" : "disabled"}>Delete video</button></div>
    <div class="card"><h2>Hero content</h2><form id="hf">
      <div class="row"><div class="field"><label>Eyebrow text</label><input class="input" name="eyebrow_text" value="${esc(hero.eyebrow_text)}"></div>
      <div class="field"><label>Active media type</label><select class="select" name="media_type">${["NONE", "IMAGE", "VIDEO"].map((t) => `<option ${t === hero.media_type ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      <div class="field"><label>Text alignment</label><select class="select" name="text_alignment">${["LEFT", "CENTER", "RIGHT"].map((t) => `<option ${t === hero.text_alignment ? "selected" : ""}>${t}</option>`).join("")}</select></div></div>
      <div class="field"><label>Headline</label><input class="input" name="title" value="${esc(hero.title)}"></div>
      <div class="field"><label>Subtitle</label><textarea class="textarea" name="subtitle">${esc(hero.subtitle)}</textarea></div>
      <div class="field"><label>Overlay opacity: <strong id="opv"></strong></label><input type="range" min="0" max="0.95" step="0.01" name="overlay_opacity" value="${esc(hero.overlay_opacity)}"></div>
      <div class="row"><div class="field"><label>Primary button label</label><input class="input" name="primary_cta_label" value="${esc(hero.primary_cta_label)}"></div><div class="field"><label>Primary button URL</label><input class="input" name="primary_cta_url" value="${esc(hero.primary_cta_url)}"></div>
      <div class="field"><label>Secondary button label</label><input class="input" name="secondary_cta_label" value="${esc(hero.secondary_cta_label)}"></div><div class="field"><label>Secondary button URL</label><input class="input" name="secondary_cta_url" value="${esc(hero.secondary_cta_url)}"></div></div>
      <label class="check"><input type="checkbox" name="is_active" ${hero.is_active ? "checked" : ""}> Show hero on homepage</label>
      <button class="btn btn--primary" type="submit">Save hero</button></form></div>`;
  const f = document.getElementById("hf");
  f.addEventListener("input", preview);
  f.onsubmit = async (e) => { e.preventDefault(); try { await api("/admin/cms/hero/", { method: "PUT", body: formData(f) }); toast("Hero saved. Storefront updated."); renderHero(); } catch (ex) { showError(ex); } };
  document.getElementById("up").onclick = async () => {
    const fd = new FormData();
    const v = document.getElementById("vid").files[0], i = document.getElementById("img").files[0], p = document.getElementById("poster").files[0];
    if (v) fd.append("video", v); else if (i) fd.append("image", i); else return toast("Choose an image or video first.", "error");
    if (p) fd.append("video_poster", p);
    try { await api("/admin/cms/hero/media/", { method: "POST", form: fd }); toast("Media uploaded."); renderHero(); } catch (ex) { showError(ex); }
  };
  const del = (type) => async () => { if (!confirmBox(`Delete hero ${type}?`)) return; try { await api(`/admin/cms/hero/media/?type=${type}`, { method: "DELETE" }); toast("Deleted."); renderHero(); } catch (ex) { showError(ex); } };
  document.getElementById("delimg").onclick = del("image");
  document.getElementById("delvid").onclick = del("video");
  preview();
}

const SETTINGS_FIELDS = [
  ["brand_name", "Brand name"], ["tagline", "Tagline"], ["contact_email", "Contact email"], ["support_phone", "Support phone"],
  ["business_address", "Business address"], ["google_maps_embed_url", "Google Maps embed URL"], ["instagram_url", "Instagram URL"],
  ["kakao_channel_url", "Kakao channel URL"], ["telegram_url", "Telegram URL"], ["youtube_url", "YouTube URL"], ["tiktok_url", "TikTok URL"],
  ["krw_to_uzs_rate", "KRW → UZS display rate"], ["free_shipping_threshold", "Free shipping threshold (KRW)"],
  ["standard_shipping_fee", "Standard shipping (KRW)"], ["express_shipping_fee", "Express shipping (KRW)"],
  ["about_home_title", "Homepage brand-story title"], ["footer_copyright", "Footer copyright"],
];

async function renderSettings() {
  const s = (await api("/admin/cms/settings/")).settings;
  document.getElementById("pane").innerHTML = `<div class="card"><h2>Site settings, contact, socials & footer</h2><form id="sf"><div class="row">
    ${SETTINGS_FIELDS.map(([k, l]) => `<div class="field"><label>${l}</label><input class="input" name="${k}" value="${esc(s[k])}"></div>`).join("")}</div>
    <div class="field"><label>Homepage brand-story summary</label><textarea class="textarea" name="about_home_summary">${esc(s.about_home_summary)}</textarea></div>
    <div class="field"><label>Footer about text</label><textarea class="textarea" name="footer_about_text">${esc(s.footer_about_text)}</textarea></div>
    <div class="field"><label>Business hours (JSON)</label><textarea class="textarea" name="business_hours">${esc(JSON.stringify(s.business_hours || {}, null, 2))}</textarea></div>
    <label class="check"><input type="checkbox" name="show_secondary_currency" ${s.show_secondary_currency ? "checked" : ""}> Show approximate UZS so'm prices</label>
    <button class="btn btn--primary" type="submit">Save settings</button></form></div>`;
  document.getElementById("sf").onsubmit = async (e) => {
    e.preventDefault();
    const d = formData(e.target);
    try { d.business_hours = JSON.parse(d.business_hours || "{}"); } catch { return toast("Business hours must be valid JSON.", "error"); }
    try { await api("/admin/cms/settings/", { method: "PUT", body: d }); toast("Settings saved."); } catch (ex) { showError(ex); }
  };
}

async function renderAbout() {
  const a = (await api("/admin/cms/about/")).about;
  const T = [["hero_headline", "Headline"], ["brand_story", "Brand story"], ["company_introduction", "Company introduction"], ["our_mission", "Our mission"], ["our_vision", "Our vision"], ["quality_and_authenticity", "Quality & authenticity"]];
  document.getElementById("pane").innerHTML = `<div class="card"><h2>About Us page</h2><form id="af">
    ${T.map(([k, l]) => `<div class="field"><label>${l}</label><textarea class="textarea" name="${k}">${esc(a[k])}</textarea></div>`).join("")}
    <div class="field"><label>Our values (JSON list of {title, description})</label><textarea class="textarea" style="min-height:140px" name="our_values">${esc(JSON.stringify(a.our_values || [], null, 2))}</textarea></div>
    <div class="field"><label>Why choose us (JSON list)</label><textarea class="textarea" style="min-height:140px" name="why_choose_us">${esc(JSON.stringify(a.why_choose_us || [], null, 2))}</textarea></div>
    <button class="btn btn--primary" type="submit">Save About page</button></form></div>`;
  document.getElementById("af").onsubmit = async (e) => {
    e.preventDefault();
    const d = formData(e.target);
    try { d.our_values = JSON.parse(d.our_values); d.why_choose_us = JSON.parse(d.why_choose_us); } catch { return toast("Values must be valid JSON.", "error"); }
    try { await api("/admin/cms/about/", { method: "PUT", body: d }); toast("About page saved."); } catch (ex) { showError(ex); }
  };
}

async function renderBanners() {
  const banners = (await api("/admin/cms/banners/")).banners;
  document.getElementById("pane").innerHTML = `<div class="toolbar"><span></span><button class="btn btn--primary" id="nb">+ New banner</button></div><div class="card"><div class="table-wrap"><table><thead><tr><th>Banner</th><th>Link</th><th class="num">Order</th><th>Status</th><th></th></tr></thead><tbody>
    ${banners.map((b) => `<tr><td><strong>${esc(b.title)}</strong><div class="muted">${esc(b.badge_text)} ${esc(b.subtitle)}</div></td><td>${esc(b.cta_label)} → ${esc(b.cta_url)}</td><td class="num">${b.display_order}</td><td>${b.is_active ? "Active" : "Off"}</td><td><button class="btn btn--sm" data-b="${esc(b.id)}">Edit</button></td></tr>`).join("") || '<tr><td colspan="5" class="empty">No banners</td></tr>'}</tbody></table></div></div>`;
  const modal = (b = null) => {
    const m = openModal(b ? "Edit banner" : "New banner", `<form id="bf">
      <div class="field"><label>Title</label><input class="input" name="title" value="${esc(b?.title)}" required></div>
      <div class="field"><label>Subtitle</label><input class="input" name="subtitle" value="${esc(b?.subtitle)}"></div>
      <div class="row"><div class="field"><label>Badge text</label><input class="input" name="badge_text" value="${esc(b?.badge_text)}"></div><div class="field"><label>Button label</label><input class="input" name="cta_label" value="${esc(b?.cta_label || "Shop Offer")}"></div><div class="field"><label>Button URL</label><input class="input" name="cta_url" value="${esc(b?.cta_url || "/catalog.html")}"></div><div class="field"><label>Order</label><input class="input" type="number" name="display_order" value="${b?.display_order ?? 0}"></div></div>
      <div class="field"><label>Image (optional)</label><input type="file" name="image" accept="image/*"></div>
      <label class="check"><input type="checkbox" name="is_active" ${!b || b.is_active ? "checked" : ""}> Active</label></form>`,
      `${b ? '<button class="btn btn--danger" id="del">Delete</button><span style="flex:1"></span>' : ""}<button class="btn" data-close>Cancel</button><button class="btn btn--primary" id="save">Save</button>`);
    m.el.querySelector("#save").onclick = async () => {
      const form = m.el.querySelector("#bf"); const fd = new FormData();
      Object.entries(formData(form)).forEach(([k, v]) => fd.append(k, v));
      const file = form.image.files[0]; if (file) fd.append("image", file);
      try { await api(b ? `/admin/cms/banners/${b.id}/` : "/admin/cms/banners/", { method: b ? "PATCH" : "POST", form: fd }); toast("Saved."); m.close(); renderBanners(); } catch (e) { showError(e); }
    };
    m.el.querySelector("#del")?.addEventListener("click", async () => { if (confirmBox("Delete banner?")) { try { await api(`/admin/cms/banners/${b.id}/`, { method: "DELETE" }); m.close(); renderBanners(); } catch (e) { showError(e); } } });
  };
  document.getElementById("nb").onclick = () => modal();
  document.getElementById("pane").onclick = (e) => { const x = e.target.closest("[data-b]"); if (x) modal(banners.find((b) => b.id === x.dataset.b)); };
}

if (ctx) {
  ctx.root.innerHTML = `<div class="tabs" id="tabs"><button class="tab is-active" data-t="hero">Hero Studio</button><button class="tab" data-t="settings">Site & Footer</button><button class="tab" data-t="about">About Us</button><button class="tab" data-t="banners">Promo Banners</button></div><div id="pane"></div>`;
  const views = { hero: renderHero, settings: renderSettings, about: renderAbout, banners: renderBanners };
  document.getElementById("tabs").onclick = (e) => {
    const t = e.target.closest("[data-t]"); if (!t) return;
    document.querySelectorAll("#tabs .tab").forEach((x) => x.classList.toggle("is-active", x === t));
    views[t.dataset.t]().catch(showError);
  };
  renderHero().catch(showError);
}
