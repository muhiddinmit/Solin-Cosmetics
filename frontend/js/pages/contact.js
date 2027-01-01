/**
 * Solin Cosmetics — Contact Us & Inquiry Submission Controller (Vanilla ES6+)
 * Hydrates business information, address, hours, social links, and optional Google Maps
 * from `WebsiteSettings`, and stores inquiries in PostgreSQL via `POST /api/v1/cms/contact/`.
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import { store } from "../core/store.js";

function isSafeHttpsMapEmbed(url) {
  if (!url || typeof url !== "string") return false;
  try {
    const parsed = new URL(url);
    return (
      parsed.protocol === "https:" &&
      (parsed.hostname.endsWith("google.com") || parsed.hostname.endsWith("google.co.kr"))
    );
  } catch {
    return false;
  }
}

function renderBusinessDetails(settings = {}) {
  const box = document.getElementById("contact-business-info");
  if (!box) return;

  const hours = settings.business_hours || {};
  const socials = [
    ["Instagram", settings.instagram_url],
    ["Kakao Channel", settings.kakao_channel_url],
    ["Telegram", settings.telegram_url],
    ["YouTube", settings.youtube_url],
    ["TikTok", settings.tiktok_url],
  ].filter(([, url]) => Boolean(url));

  box.innerHTML = `
    <h2 style="font-family:var(--font-serif);font-size:var(--text-xl);margin-bottom:1.15rem;">
      Atelier &amp; Business Information
    </h2>

    <div class="contact-info-item">
      <div class="contact-info-label">Flagship Address</div>
      <div style="font-size:var(--text-sm);">
        ${escapeHtml(settings.business_address || "42 Dosan-daero, Gangnam-gu, Seoul, Republic of Korea")}
      </div>
    </div>

    <div class="contact-info-item">
      <div class="contact-info-label">Direct Concierge</div>
      <div style="font-size:var(--text-sm);">
        ${
          settings.contact_email
            ? `<div>Email: <a href="mailto:${escapeHtml(settings.contact_email)}" style="color:var(--color-accent);font-weight:600;">${escapeHtml(settings.contact_email)}</a></div>`
            : ""
        }
        ${
          settings.support_phone
            ? `<div style="margin-top:0.25rem;">Phone: <a href="tel:${escapeHtml(settings.support_phone)}">${escapeHtml(settings.support_phone)}</a></div>`
            : ""
        }
      </div>
    </div>

    <div class="contact-info-item">
      <div class="contact-info-label">Business Hours</div>
      <div style="font-size:var(--text-sm);color:var(--color-ink-secondary);line-height:1.65;">
        <div>${escapeHtml(hours.weekdays || "Mon – Fri: 09:30 – 18:30 KST")}</div>
        <div>${escapeHtml(hours.saturday || "Sat: 10:00 – 16:00 KST")}</div>
        <div>${escapeHtml(hours.sunday || "Sun & Public Holidays: Closed")}</div>
      </div>
    </div>

    ${
      socials.length
        ? `<div class="contact-info-item">
            <div class="contact-info-label">Social Channels</div>
            <div style="display:flex;flex-wrap:wrap;gap:0.5rem;margin-top:0.4rem;">
              ${socials
                .map(
                  ([label, url]) =>
                    `<a href="${escapeHtml(safeUrl(url))}" target="_blank" rel="noopener noreferrer" class="btn btn-outline btn-sm">${escapeHtml(label)} ↗</a>`
                )
                .join("")}
            </div>
           </div>`
        : ""
    }

    ${
      isSafeHttpsMapEmbed(settings.google_maps_embed_url)
        ? `<iframe
             class="contact-map-frame"
             src="${escapeHtml(settings.google_maps_embed_url)}"
             loading="lazy"
             referrerpolicy="no-referrer-when-downgrade"
             title="Solin Cosmetics Atelier Map"
           ></iframe>`
        : ""
    }
  `;
}

async function initContactPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  renderBusinessDetails(st.settings || {});

  const form = document.getElementById("contact-inquiry-form");
  if (form && st.user) {
    form.name.value = st.user.full_name || "";
    form.email.value = st.user.email || "";
  }

  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("contact-submit-btn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Sending Message…";
    }

    try {
      const res = await apiRequest("/cms/contact/", {
        method: "POST",
        body: {
          name: form.name.value.trim(),
          email: form.email.value.trim(),
          subject: form.subject.value.trim(),
          message: form.message.value.trim(),
        },
      });
      showToast(res.message, "success");

      const host = document.getElementById("contact-form-box");
      if (host) {
        host.innerHTML = `
          <span class="badge badge--verified" style="margin-bottom:0.75rem;">✓ Inquiry Received</span>
          <h2 style="font-family:var(--font-serif);font-size:var(--text-2xl);">Thank You for Reaching Out</h2>
          <p style="font-size:var(--text-sm);color:var(--color-ink-secondary);margin-top:0.5rem;line-height:1.65;">
            ${escapeHtml(res.message)} Reference ID: <code>${escapeHtml(res.inquiry_id)}</code>.
          </p>
          <div style="display:flex;gap:0.75rem;flex-wrap:wrap;margin-top:1.5rem;">
            <a href="/ai-assistant.html" class="btn btn-primary btn-sm">✦ Ask AI Beauty Concierge Now</a>
            <a href="/catalog.html" class="btn btn-outline btn-sm">Explore Collections</a>
          </div>
        `;
      }
    } catch (err) {
      showToast(err.message || "Could not submit your inquiry.", "error");
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Send Message";
      }
    }
  });
}

document.addEventListener("DOMContentLoaded", initContactPage);
