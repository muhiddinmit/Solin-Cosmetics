/**
 * Solin Beauty Concierge — Global Floating AI Chat Widget & Shared Rendering Helpers (Vanilla ES6+)
 * - Auto-mounts across all storefront pages via `mountGlobalFooter` (skips `/ai-assistant.html`).
 * - Strictly escapes HTML before formatting markdown bold/italic/bullets (XSS-safe).
 * - Renders verified PostgreSQL product recommendation cards with dual KRW (~ so'm) pricing
 *   and working 1-click "Add to Bag" functionality.
 */
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import {
  formatApproxUzs,
  formatKrw,
  shouldShowSecondaryCurrency,
} from "../core/formatters.js";
import { store } from "../core/store.js";
import { showToast } from "./toast.js";

const CONV_STORAGE_KEY = "solin_ai_active_conversation_id";

export function getStoredConversationId() {
  try {
    return window.localStorage.getItem(CONV_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

export function setStoredConversationId(convId) {
  try {
    if (convId) {
      window.localStorage.setItem(CONV_STORAGE_KEY, convId);
    } else {
      window.localStorage.removeItem(CONV_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

/**
 * Escapes raw text completely first, then converts safe `**bold**`, `*italic*`,
 * and paragraph breaks into clean HTML.
 */
export function renderSafeChatMarkdown(rawText) {
  const escaped = escapeHtml(String(rawText || ""));
  const formatted = escaped
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>");

  return formatted
    .split(/\n{2,}/)
    .map((block) => `<p>${block.replace(/\n/g, "<br/>")}</p>`)
    .join("");
}

export function renderVerifiedProductCardsHtml(cards = []) {
  if (!cards || !cards.length) return "";
  const showUzs = shouldShowSecondaryCurrency();

  return `
    <div class="ai-rec-cards">
      ${cards
        .map((c) => {
          const uzsText = showUzs
            ? formatApproxUzs(c.effective_price, c.exchange_rate_uzs)
            : "";
          return `
            <article class="ai-rec-card">
              <a href="${escapeHtml(safeUrl(c.product_url))}">
                ${
                  c.primary_image_url
                    ? `<img class="ai-rec-card__img" src="${escapeHtml(safeUrl(c.primary_image_url))}" alt="${escapeHtml(c.name)}" loading="lazy" />`
                    : `<div class="ai-rec-card__img"></div>`
                }
              </a>
              <div style="min-width:0;">
                ${
                  c.reason_badge
                    ? `<span class="ai-rec-card__badge">${escapeHtml(c.reason_badge)}</span>`
                    : ""
                }
                <div class="ai-rec-card__brand">${escapeHtml(c.brand)}</div>
                <a class="ai-rec-card__title" href="${escapeHtml(safeUrl(c.product_url))}">
                  ${escapeHtml(c.name)}
                </a>
                <div class="ai-rec-card__price-row">
                  <strong>${escapeHtml(formatKrw(c.effective_price))}</strong>
                  ${
                    c.has_discount
                      ? `<span style="text-decoration:line-through;color:var(--color-ink-muted);">${escapeHtml(formatKrw(c.base_price))}</span>`
                      : ""
                  }
                  ${
                    uzsText
                      ? `<span style="color:var(--color-ink-muted);font-size:0.68rem;">${escapeHtml(uzsText)}</span>`
                      : ""
                  }
                </div>
                <div class="ai-rec-card__actions">
                  ${
                    c.in_stock && c.default_variant_id
                      ? `<button type="button" class="btn btn-primary btn-sm" data-ai-add-variant="${escapeHtml(c.default_variant_id)}" style="padding:0.3rem 0.65rem;font-size:0.7rem;">
                           + Add to Bag
                         </button>`
                      : `<span class="badge badge--sale">Out of Stock</span>`
                  }
                  <a href="${escapeHtml(safeUrl(c.product_url))}" class="btn btn-outline btn-sm" style="padding:0.3rem 0.6rem;font-size:0.7rem;">
                    Details →
                  </a>
                </div>
              </div>
            </article>
          `;
        })
        .join("")}
    </div>
  `;
}

export async function handleAiCardAddToCartClick(e) {
  const btn = e.target.closest("[data-ai-add-variant]");
  if (!btn) return;
  const variantId = btn.getAttribute("data-ai-add-variant");
  if (!variantId) return;

  const original = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Adding…";
  try {
    const res = await apiRequest("/cart/items/", {
      method: "POST",
      body: { variant_id: variantId, quantity: 1 },
    });
    if (res.cart) store.setCart(res.cart);
    showToast("Added recommended product to your shopping bag.", "success");
  } catch (err) {
    showToast(err.message || "Could not add item to bag.", "error");
  } finally {
    btn.disabled = false;
    btn.textContent = original;
  }
}

function ensureWidgetStylesheet() {
  if (document.querySelector('link[href="/css/chat-widget.css"]')) return;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = "/css/chat-widget.css";
  document.head.appendChild(link);
}

let widgetMounted = false;

export function mountFloatingChatWidget() {
  if (widgetMounted) return;
  if (window.location.pathname.includes("ai-assistant")) return;

  widgetMounted = true;
  ensureWidgetStylesheet();

  const wrapper = document.createElement("div");
  wrapper.id = "solin-floating-ai-root";
  wrapper.innerHTML = `
    <button type="button" class="solin-chat-fab" id="solin-chat-fab" aria-label="Open AI Beauty Concierge" aria-expanded="false">
      <span class="solin-chat-fab__spark" aria-hidden="true">✦</span>
      <span>AI Beauty Concierge</span>
    </button>

    <section class="solin-chat-window" id="solin-chat-window" role="dialog" aria-label="Solin AI Beauty Concierge" aria-hidden="true">
      <header class="solin-chat-head">
        <div>
          <div class="solin-chat-head__sub">Database-Verified RAG</div>
          <div class="solin-chat-head__title">Solin Beauty Concierge</div>
        </div>
        <div class="solin-chat-head__actions">
          <a href="/ai-assistant.html" class="solin-chat-icon-btn" title="Open Full Consultation Studio">Studio ↗</a>
          <button type="button" class="solin-chat-icon-btn" id="solin-chat-clear-btn" title="Clear conversation">Clear</button>
          <button type="button" class="solin-chat-icon-btn" id="solin-chat-close-btn" aria-label="Close chat">✕</button>
        </div>
      </header>

      <div class="solin-chat-messages" id="solin-chat-messages"></div>

      <form class="solin-chat-form" id="solin-chat-form">
        <input
          type="text"
          class="solin-chat-input"
          id="solin-chat-input"
          placeholder="Ask about dry skin, serums, hair care, discounts…"
          maxlength="1500"
          autocomplete="off"
        />
        <button type="submit" class="btn btn-primary btn-sm" id="solin-chat-send-btn">Send</button>
      </form>
      <div class="solin-chat-disclaimer">
        Cosmetic guidance only • Not medical or dermatological diagnosis
      </div>
    </section>
  `;
  document.body.appendChild(wrapper);

  const fab = wrapper.querySelector("#solin-chat-fab");
  const win = wrapper.querySelector("#solin-chat-window");
  const closeBtn = wrapper.querySelector("#solin-chat-close-btn");
  const clearBtn = wrapper.querySelector("#solin-chat-clear-btn");
  const msgContainer = wrapper.querySelector("#solin-chat-messages");
  const form = wrapper.querySelector("#solin-chat-form");
  const input = wrapper.querySelector("#solin-chat-input");
  const sendBtn = wrapper.querySelector("#solin-chat-send-btn");

  let aiConfig = null;
  let activeConversationId = getStoredConversationId();
  let hydratedOnce = false;
  let isSending = false;

  function scrollToBottom() {
    msgContainer.scrollTop = msgContainer.scrollHeight;
  }

  function renderWelcomeState() {
    const welcome =
      aiConfig?.welcome_message ||
      "Welcome to Solin Beauty Concierge. Tell me about your skin or hair goals, and I will curate verified products from our catalog.";
    const starters = aiConfig?.suggested_questions || [
      "Which moisturizer is suitable for dry skin?",
      "Recommend skincare products for sensitive skin.",
      "What products are currently discounted?",
    ];

    msgContainer.innerHTML = `
      <div class="ai-msg ai-msg--assistant">
        <div class="ai-msg__bubble">${renderSafeChatMarkdown(welcome)}</div>
        <div class="ai-chip-list">
          ${starters
            .map(
              (q) =>
                `<button type="button" class="ai-prompt-chip" data-ai-prompt="${escapeHtml(q)}">${escapeHtml(q)}</button>`
            )
            .join("")}
        </div>
      </div>
    `;
  }

  function appendMessageTurn({ role, content, cards = [], followUps = [] }) {
    const div = document.createElement("div");
    div.className = `ai-msg ${role === "USER" ? "ai-msg--user" : "ai-msg--assistant"}`;

    let inner = `<div class="ai-msg__bubble">${
      role === "USER" ? `<p>${escapeHtml(content)}</p>` : renderSafeChatMarkdown(content)
    }</div>`;

    if (role !== "USER" && cards.length) {
      inner += renderVerifiedProductCardsHtml(cards);
    }
    if (role !== "USER" && followUps.length) {
      inner += `
        <div class="ai-chip-list">
          ${followUps
            .map(
              (q) =>
                `<button type="button" class="ai-prompt-chip" data-ai-prompt="${escapeHtml(q)}">${escapeHtml(q)}</button>`
            )
            .join("")}
        </div>
      `;
    }
    div.innerHTML = inner;
    msgContainer.appendChild(div);
    scrollToBottom();
  }

  async function hydrateWidget() {
    if (hydratedOnce) return;
    hydratedOnce = true;

    try {
      aiConfig = await apiRequest("/ai/config/");
      if (aiConfig.is_enabled === false) {
        wrapper.hidden = true;
        return;
      }
    } catch {
      aiConfig = null;
    }

    if (activeConversationId) {
      try {
        const { conversation } = await apiRequest(
          `/ai/conversations/${encodeURIComponent(activeConversationId)}/`
        );
        if (conversation?.messages?.length) {
          msgContainer.innerHTML = "";
          conversation.messages.forEach((m) => {
            appendMessageTurn({
              role: m.role,
              content: m.content,
              cards: m.recommended_cards_snapshot || [],
              followUps: m.follow_up_suggestions || [],
            });
          });
          return;
        }
      } catch {
        activeConversationId = "";
        setStoredConversationId("");
      }
    }
    renderWelcomeState();
  }

  async function submitPrompt(promptText) {
    const text = (promptText || "").trim();
    if (!text || isSending) return;

    isSending = true;
    input.value = "";
    sendBtn.disabled = true;

    appendMessageTurn({ role: "USER", content: text });

    const typingEl = document.createElement("div");
    typingEl.className = "ai-msg ai-msg--assistant";
    typingEl.innerHTML = `<div class="ai-typing-dots" aria-label="Concierge is typing"><span></span><span></span><span></span></div>`;
    msgContainer.appendChild(typingEl);
    scrollToBottom();

    try {
      const body = { message: text };
      if (activeConversationId) body.conversation_id = activeConversationId;

      const res = await apiRequest("/ai/chat/", { method: "POST", body });
      typingEl.remove();

      activeConversationId = res.conversation_id;
      setStoredConversationId(activeConversationId);

      const a = res.assistant_message;
      appendMessageTurn({
        role: "ASSISTANT",
        content: a.content,
        cards: a.all_cards || a.recommended_cards || [],
        followUps: a.follow_up_suggestions || [],
      });
    } catch (err) {
      typingEl.remove();
      appendMessageTurn({
        role: "ASSISTANT",
        content: err.message || "I encountered a temporary connection issue. Please try your question again.",
      });
    } finally {
      isSending = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  function setWindowOpen(open) {
    win.classList.toggle("is-open", open);
    win.setAttribute("aria-hidden", String(!open));
    fab.setAttribute("aria-expanded", String(open));
    if (open) {
      hydrateWidget().then(() => input.focus());
    }
  }

  fab.addEventListener("click", () => {
    setWindowOpen(!win.classList.contains("is-open"));
  });

  closeBtn.addEventListener("click", () => setWindowOpen(false));

  clearBtn.addEventListener("click", async () => {
    if (activeConversationId) {
      try {
        await apiRequest(`/ai/conversations/${encodeURIComponent(activeConversationId)}/`, {
          method: "DELETE",
        });
      } catch {
        // ignore
      }
    }
    activeConversationId = "";
    setStoredConversationId("");
    renderWelcomeState();
    showToast("Conversation cleared.", "info");
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    submitPrompt(input.value);
  });

  msgContainer.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-ai-prompt]");
    if (chip) {
      submitPrompt(chip.getAttribute("data-ai-prompt"));
      return;
    }
    handleAiCardAddToCartClick(e);
  });

  // Hide floating widget immediately if admin disables AI Assistant in store settings
  store.subscribe((st) => {
    if (st.settings?.ai_assistant_enabled === false) {
      wrapper.hidden = true;
      setWindowOpen(false);
    } else {
      wrapper.hidden = false;
    }
  });
}
