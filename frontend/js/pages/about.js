/**
 * Solin Cosmetics — CMS-Driven About Us Controller (Vanilla ES6+)
 * Hydrates all 7 required sections dynamically from `/api/v1/cms/about/`
 * (editable live by administrators in `admin-dashboard/content.html`).
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import { store } from "../core/store.js";

function renderAboutSections(about = {}) {
  const root = document.getElementById("about-page-root");
  if (!root) return;

  const values = Array.isArray(about.our_values) ? about.our_values : [];
  const whyUs = Array.isArray(about.why_choose_us) ? about.why_choose_us : [];

  root.innerHTML = `
    <!-- Hero & Company Introduction -->
    <section class="editorial-hero">
      <div class="container">
        <span class="eyebrow">Seoul Botanical Atelier</span>
        <h1 class="editorial-hero__title">${escapeHtml(about.hero_headline || "Crafted at the Intersection of Nature & Dermatology")}</h1>
        <p class="editorial-prose" style="max-width:68ch;margin-top:1rem;">
          ${escapeHtml(about.company_introduction || "")}
        </p>
      </div>
    </section>

    <!-- 1. Brand Story -->
    <section class="editorial-section">
      <div class="container editorial-split">
        <div>
          <span class="eyebrow">01 • Brand Story</span>
          <h2 class="section-title" style="margin-bottom:1rem;">Origins of Quiet Radiance</h2>
          <p class="editorial-prose">${escapeHtml(about.brand_story || "")}</p>
        </div>

        <div class="editorial-media-box">
          ${
            about.brand_story_image_url
              ? `<img src="${escapeHtml(safeUrl(about.brand_story_image_url))}" alt="Solin Cosmetics Brand Story" />`
              : `<span style="color:var(--color-gold);letter-spacing:0.16em;font-size:var(--text-xs);text-transform:uppercase;">Solin Formulation Philosophy</span>
                 <p style="font-family:var(--font-serif);font-size:1.75rem;line-height:1.3;margin-top:0.65rem;">
                   "Every drop is balanced for skin barrier harmony, clinical clarity, and verified purity."
                 </p>`
          }
        </div>
      </div>
    </section>

    <!-- 2. Our Mission & Our Vision -->
    <section class="editorial-section" style="background:var(--color-surface-soft);">
      <div class="container">
        <div class="editorial-pillars-grid" style="margin-top:0;">
          <article class="pillar-card">
            <span class="eyebrow">02 • Our Mission</span>
            <h2 class="pillar-card__title" style="margin-top:0.35rem;">Empowering Conscious Rituals</h2>
            <p class="pillar-card__desc">${escapeHtml(about.our_mission || "")}</p>
          </article>

          <article class="pillar-card">
            <span class="eyebrow">03 • Our Vision</span>
            <h2 class="pillar-card__title" style="margin-top:0.35rem;">Global Science-Led Beauty</h2>
            <p class="pillar-card__desc">${escapeHtml(about.our_vision || "")}</p>
          </article>
        </div>
      </div>
    </section>

    <!-- 3. Our Values -->
    <section class="editorial-section">
      <div class="container">
        <span class="eyebrow">04 • Our Values</span>
        <h2 class="section-title">Principles That Guide Every Formulation</h2>
        <div class="editorial-pillars-grid">
          ${values
            .map(
              (v) => `
              <article class="pillar-card">
                <h3 class="pillar-card__title">${escapeHtml(v.title || "")}</h3>
                <p class="pillar-card__desc">${escapeHtml(v.description || "")}</p>
              </article>`
            )
            .join("")}
        </div>
      </div>
    </section>

    <!-- 4. Why Choose Us? -->
    <section class="editorial-section" style="background:var(--color-surface-soft);">
      <div class="container">
        <span class="eyebrow">05 • Why Choose Solin?</span>
        <h2 class="section-title">The Solin Marketplace Difference</h2>
        <div class="editorial-pillars-grid">
          ${whyUs
            .map(
              (w) => `
              <article class="pillar-card">
                <h3 class="pillar-card__title">${escapeHtml(w.title || "")}</h3>
                <p class="pillar-card__desc">${escapeHtml(w.description || "")}</p>
              </article>`
            )
            .join("")}
        </div>
      </div>
    </section>

    <!-- 5. Quality and Authenticity -->
    <section class="editorial-section">
      <div class="container">
        <div class="pillar-card" style="padding:2.5rem;background:var(--color-surface-dark);color:var(--color-ink-inverse);">
          <span class="eyebrow" style="color:var(--color-gold);">06 • Quality &amp; Authenticity Guarantee</span>
          <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);margin:0.4rem 0 0.85rem;">
            100% Direct Laboratory Sourcing &amp; Batch Verification
          </h2>
          <p style="max-width:74ch;line-height:1.8;color:var(--color-ink-inverse-muted);">
            ${escapeHtml(about.quality_and_authenticity || "")}
          </p>
          <div style="display:flex;gap:0.85rem;flex-wrap:wrap;margin-top:1.75rem;">
            <a href="/catalog.html" class="btn btn-primary">Explore Collections</a>
            <a href="/ai-assistant.html" class="btn btn-outline" style="color:#fff;border-color:rgba(255,255,255,0.35);">
              ✦ Consult AI Beauty Concierge
            </a>
          </div>
        </div>
      </div>
    </section>
  `;
}

async function initAboutPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  await store.bootstrap();

  try {
    const res = await apiRequest("/cms/about/");
    renderAboutSections(res.about || {});
  } catch {
    renderAboutSections({});
  }
}

document.addEventListener("DOMContentLoaded", initAboutPage);
