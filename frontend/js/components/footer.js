/**
 * Global Storefront Footer hydrated dynamically from WebsiteSettings & Categories.
 */
import { escapeHtml, safeUrl } from "../core/dom.js";
import { store } from "../core/store.js";
import { mountFloatingChatWidget } from "./ai-chat-widget.js";

export function mountGlobalFooter(mountSelector = "#site-footer-root") {
  const host = document.querySelector(mountSelector);
  if (!host) return;

  const renderFooter = (st) => {
    const s = st.settings || {};
    const cats = st.categories || [];
    const hours = s.business_hours || {};

    const socialEntries = [
      ["Instagram", s.instagram_url],
      ["Kakao", s.kakao_channel_url],
      ["Telegram", s.telegram_url],
      ["YouTube", s.youtube_url],
      ["TikTok", s.tiktok_url],
    ].filter(([, url]) => Boolean(url));

    host.innerHTML = `
      <footer class="site-footer">
        <div class="container">
          <div class="site-footer__grid">
            <div>
              <a href="/index.html" class="brand-logo">
                <span class="brand-logo__wordmark" style="color:#FFFFFF;">${escapeHtml(
                  (s.brand_name || "Solin").split(" ")[0]
                )}</span>
                <span class="brand-logo__sub" style="color:var(--color-gold);">SEOUL • CLINICAL BEAUTY</span>
              </a>
              <p class="site-footer__about">
                ${escapeHtml(
                  s.footer_about_text ||
                    "Authentic premium Korean cosmetics, clinical skincare, and personalized AI beauty guidance."
                )}
              </p>
              ${
                socialEntries.length
                  ? `<div class="site-footer__socials">
                      ${socialEntries
                        .map(
                          ([label, url]) =>
                            `<a class="social-chip" href="${escapeHtml(safeUrl(url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)}</a>`
                        )
                        .join("")}
                    </div>`
                  : ""
              }
            </div>

            <div>
              <h2 class="site-footer__heading">Collections</h2>
              <ul class="site-footer__links">
                ${
                  cats.length
                    ? cats
                        .slice(0, 5)
                        .map(
                          (c) =>
                            `<li><a href="/catalog.html?category=${encodeURIComponent(c.slug)}">${escapeHtml(c.name)}</a></li>`
                        )
                        .join("")
                    : `
                      <li><a href="/catalog.html?category=face-care">Face Care</a></li>
                      <li><a href="/catalog.html?category=body-care">Body Care</a></li>
                      <li><a href="/catalog.html?category=makeup">Makeup</a></li>
                      <li><a href="/catalog.html?category=hair-care">Hair Care</a></li>
                      <li><a href="/catalog.html?category=collagen-supplements">Collagen & Supplements</a></li>
                    `
                }
              </ul>
            </div>

            <div>
              <h2 class="site-footer__heading">Client Concierge</h2>
              <ul class="site-footer__links">
                <li><a href="/ai-assistant.html">AI Beauty Assistant</a></li>
                <li><a href="/account.html">Customer Dashboard</a></li>
                <li><a href="/orders.html">Order History & Tracking</a></li>
                <li><a href="/wishlist.html">Saved Wishlist</a></li>
                <li><a href="/reviews.html">Customer Reviews</a></li>
                <li><a href="/about.html">About Our Maison</a></li>
                <li><a href="/contact.html">Contact Us</a></li>
              </ul>
            </div>

            <div>
              <h2 class="site-footer__heading">Seoul Atelier</h2>
              <ul class="site-footer__links">
                ${
                  s.business_address
                    ? `<li class="site-footer__contact-item">${escapeHtml(s.business_address)}</li>`
                    : ""
                }
                ${
                  s.contact_email
                    ? `<li><a href="mailto:${escapeHtml(s.contact_email)}">${escapeHtml(s.contact_email)}</a></li>`
                    : ""
                }
                ${
                  s.support_phone
                    ? `<li><a href="tel:${escapeHtml(s.support_phone)}">${escapeHtml(s.support_phone)}</a></li>`
                    : ""
                }
                ${
                  hours.weekdays
                    ? `<li class="site-footer__contact-item" style="margin-top:0.4rem;">${escapeHtml(hours.weekdays)}</li>`
                    : ""
                }
                ${
                  hours.saturday
                    ? `<li class="site-footer__contact-item">${escapeHtml(hours.saturday)}</li>`
                    : ""
                }
              </ul>
            </div>
          </div>

          <div class="site-footer__bottom">
            <span>${escapeHtml(s.footer_copyright || "© 2026 Solin Cosmetics. All rights reserved.")}</span>
            <span>Secure Checkout • Card • Google Pay • PayPal • KRW (~ UZS so'm)</span>
          </div>
        </div>
      </footer>
    `;
  };

  store.subscribe(renderFooter);
  renderFooter(store.getState());
  mountFloatingChatWidget();
}
