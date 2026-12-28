/**
 * Solin Beauty Concierge — Dedicated Full-Page AI Beauty Assistant Studio (Vanilla ES6+)
 * Features:
 * - Natural-language RAG skincare, haircare, makeup, and collagen recommendations
 * - Side-by-side formulation comparison picker & matrix
 * - Authenticated & session conversation history switching + Clear Conversation
 * - Customer beauty profile context badge (skin type, hair type, allergen exclusions)
 */
import {
  getStoredConversationId,
  handleAiCardAddToCartClick,
  renderSafeChatMarkdown,
  renderVerifiedProductCardsHtml,
  setStoredConversationId,
} from "../components/ai-chat-widget.js";
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml, safeUrl } from "../core/dom.js";
import {
  formatApproxUzs,
  formatKrw,
  shouldShowSecondaryCurrency,
} from "../core/formatters.js";
import { store } from "../core/store.js";

let aiConfig = null;
let conversations = [];
let activeConversationId = getStoredConversationId();
let catalogOptions = [];
let isSubmitting = false;

function renderComparisonMatrixHtml(matrix = []) {
  if (!matrix || matrix.length < 2) return "";
  const showUzs = shouldShowSecondaryCurrency();

  return `
    <div class="ai-compare-table-wrap">
      <table class="ai-compare-table">
        <tbody>
          <tr>
            <th>Formulation</th>
            ${matrix
              .map(
                (m) => `
                <td>
                  <a href="${escapeHtml(safeUrl(m.product_url))}" style="font-weight:700;color:var(--color-ink);">
                    ${escapeHtml(m.name)}
                  </a>
                  <div style="color:var(--color-ink-muted);">${escapeHtml(m.brand)}</div>
                </td>`
              )
              .join("")}
          </tr>
          <tr>
            <th>Price</th>
            ${matrix
              .map(
                (m) => `
                <td>
                  <strong>${escapeHtml(formatKrw(m.effective_price))}</strong>
                  ${
                    showUzs
                      ? `<div style="color:var(--color-ink-muted);">${escapeHtml(formatApproxUzs(m.effective_price, m.exchange_rate_uzs))}</div>`
                      : ""
                  }
                </td>`
              )
              .join("")}
          </tr>
          <tr>
            <th>Routine Step</th>
            ${matrix.map((m) => `<td>${escapeHtml(m.routine_step || "—")}</td>`).join("")}
          </tr>
          <tr>
            <th>Key Actives</th>
            ${matrix.map((m) => `<td>${escapeHtml(m.key_ingredients)}</td>`).join("")}
          </tr>
          <tr>
            <th>Benefits</th>
            ${matrix.map((m) => `<td>${escapeHtml(m.benefits)}</td>`).join("")}
          </tr>
          <tr>
            <th>Suitability</th>
            ${matrix.map((m) => `<td>${escapeHtml(m.suitability)}</td>`).join("")}
          </tr>
        </tbody>
      </table>
    </div>
  `;
}

function renderHistoryList() {
  const listEl = document.getElementById("ai-history-list");
  if (!listEl) return;

  if (!conversations.length) {
    listEl.innerHTML = `<p style="font-size:var(--text-xs);color:var(--color-ink-muted);">No saved consultations yet.</p>`;
    return;
  }

  listEl.innerHTML = conversations
    .map(
      (c) => `
      <button
        type="button"
        class="ai-history-item${c.id === activeConversationId ? " is-active" : ""}"
        data-conv-id="${escapeHtml(c.id)}"
      >
        <span class="ai-history-item__title">${escapeHtml(c.title)}</span>
        <span style="color:var(--color-ink-muted);">${Number(c.message_count || 0)}</span>
      </button>
    `
    )
    .join("");
}

function renderWelcomeCanvas() {
  const stream = document.getElementById("ai-studio-messages");
  const titleEl = document.getElementById("ai-active-thread-title");
  if (!stream) return;

  if (titleEl) titleEl.textContent = "New Beauty Consultation";

  const welcome =
    aiConfig?.welcome_message ||
    "Welcome to Solin Beauty Concierge. Share your skin type, hair concerns, or ingredient preferences for database-verified recommendations.";
  const questions = aiConfig?.suggested_questions || [
    "Which moisturizer is suitable for dry skin?",
    "What products are suitable for oily skin?",
    "Recommend skincare products for sensitive skin.",
    "Which shampoo is good for damaged hair?",
    "What collagen products do you have?",
    "What products are currently discounted?",
  ];

  stream.innerHTML = `
    <div class="ai-msg ai-msg--assistant" style="max-width:100%;">
      <div class="ai-msg__bubble">${renderSafeChatMarkdown(welcome)}</div>
      <div style="margin-top:0.4rem;">
        <div style="font-size:var(--text-xs);font-weight:600;color:var(--color-ink-muted);margin-bottom:0.45rem;">
          SUGGESTED CONSULTATION QUESTIONS
        </div>
        <div class="ai-chip-list">
          ${questions
            .map(
              (q) =>
                `<button type="button" class="ai-prompt-chip" data-ai-prompt="${escapeHtml(q)}">${escapeHtml(q)}</button>`
            )
            .join("")}
        </div>
      </div>
    </div>
  `;
}

function appendStudioMessage({
  role,
  content,
  cards = [],
  comparisonMatrix = [],
  followUps = [],
}) {
  const stream = document.getElementById("ai-studio-messages");
  if (!stream) return;

  const wrapper = document.createElement("div");
  wrapper.className = `ai-msg ${role === "USER" ? "ai-msg--user" : "ai-msg--assistant"}`;
  if (role !== "USER") wrapper.style.maxWidth = "100%";

  let html = `<div class="ai-msg__bubble">${
    role === "USER" ? `<p>${escapeHtml(content)}</p>` : renderSafeChatMarkdown(content)
  }</div>`;

  if (role !== "USER" && comparisonMatrix.length >= 2) {
    html += renderComparisonMatrixHtml(comparisonMatrix);
  }
  if (role !== "USER" && cards.length) {
    html += renderVerifiedProductCardsHtml(cards);
  }
  if (role !== "USER" && followUps.length) {
    html += `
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

  wrapper.innerHTML = html;
  stream.appendChild(wrapper);
  stream.scrollTop = stream.scrollHeight;
}

async function loadConversationList() {
  try {
    const res = await apiRequest("/ai/conversations/");
    conversations = res.conversations || [];
    renderHistoryList();
  } catch {
    conversations = [];
    renderHistoryList();
  }
}

async function openConversation(convId) {
  try {
    const { conversation } = await apiRequest(
      `/ai/conversations/${encodeURIComponent(convId)}/`
    );
    activeConversationId = conversation.id;
    setStoredConversationId(activeConversationId);
    renderHistoryList();

    const titleEl = document.getElementById("ai-active-thread-title");
    if (titleEl) titleEl.textContent = conversation.title;

    const stream = document.getElementById("ai-studio-messages");
    if (stream) {
      stream.innerHTML = "";
      (conversation.messages || []).forEach((m) => {
        appendStudioMessage({
          role: m.role,
          content: m.content,
          cards: m.recommended_cards_snapshot || [],
          followUps: m.follow_up_suggestions || [],
        });
      });
    }
  } catch {
    activeConversationId = "";
    setStoredConversationId("");
    renderWelcomeCanvas();
  }
}

async function sendConsultationMessage(messageText, compareProductIds = []) {
  const cleaned = (messageText || "").trim();
  if (!cleaned || isSubmitting) return;

  isSubmitting = true;
  const input = document.getElementById("ai-studio-input");
  const sendBtn = document.getElementById("ai-studio-send-btn");
  const stream = document.getElementById("ai-studio-messages");

  if (input) input.value = "";
  if (sendBtn) sendBtn.disabled = true;

  appendStudioMessage({ role: "USER", content: cleaned });

  const typingEl = document.createElement("div");
  typingEl.className = "ai-msg ai-msg--assistant";
  typingEl.innerHTML = `<div class="ai-typing-dots" aria-label="Concierge is curating recommendations"><span></span><span></span><span></span></div>`;
  stream?.appendChild(typingEl);
  if (stream) stream.scrollTop = stream.scrollHeight;

  try {
    const body = { message: cleaned };
    if (activeConversationId) body.conversation_id = activeConversationId;
    if (compareProductIds.length >= 2) body.compare_product_ids = compareProductIds;

    const res = await apiRequest("/ai/chat/", { method: "POST", body });
    typingEl.remove();

    activeConversationId = res.conversation_id;
    setStoredConversationId(activeConversationId);

    const titleEl = document.getElementById("ai-active-thread-title");
    if (titleEl && res.conversation_title) titleEl.textContent = res.conversation_title;

    const a = res.assistant_message;
    appendStudioMessage({
      role: "ASSISTANT",
      content: a.content,
      cards: a.all_cards || a.recommended_cards || [],
      comparisonMatrix: a.comparison_matrix || [],
      followUps: a.follow_up_suggestions || [],
    });

    await loadConversationList();
  } catch (err) {
    typingEl.remove();
    appendStudioMessage({
      role: "ASSISTANT",
      content: err.message || "Unable to complete consultation right now. Please try again.",
    });
  } finally {
    isSubmitting = false;
    if (sendBtn) sendBtn.disabled = false;
    input?.focus();
  }
}

async function populateComparisonDropdowns() {
  const selA = document.getElementById("compare-prod-a");
  const selB = document.getElementById("compare-prod-b");
  if (!selA || !selB) return;

  try {
    const res = await apiRequest("/catalog/products/?page_size=24");
    catalogOptions = res.results || [];
    const optsHtml = catalogOptions
      .map(
        (p) =>
          `<option value="${escapeHtml(p.id)}" data-name="${escapeHtml(p.name)}">${escapeHtml(
            `${p.brand_name || p.brand?.name || ""} — ${p.name}`
          )}</option>`
      )
      .join("");
    selA.insertAdjacentHTML("beforeend", optsHtml);
    selB.insertAdjacentHTML("beforeend", optsHtml);
  } catch {
    // ignore
  }
}

async function renderCustomerProfileCard(user) {
  const box = document.getElementById("ai-profile-context-box");
  if (!box || !user) return;

  try {
    const res = await apiRequest("/customer/profile/");
    const p = res.profile || {};
    const tags = [
      p.skin_type ? `Skin: ${p.skin_type.replace(/_/g, " ")}` : "",
      p.hair_type ? `Hair: ${p.hair_type.replace(/_/g, " ")}` : "",
      p.ingredient_allergies?.length
        ? `Avoids: ${p.ingredient_allergies.join(", ")}`
        : "",
    ].filter(Boolean);

    box.hidden = false;
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <h2 class="ai-sidebar__subhead">Your Beauty Profile</h2>
        <a href="/account.html" style="font-size:var(--text-xs);color:var(--color-accent);font-weight:600;">Edit</a>
      </div>
      <p style="font-size:var(--text-xs);color:var(--color-ink-secondary);margin-top:0.4rem;">
        ${
          tags.length
            ? escapeHtml(tags.join(" • "))
            : "Set your skin & hair profile in your dashboard for automatic personalization."
        }
      </p>
    `;
  } catch {
    box.hidden = true;
  }
}

async function initAiAssistantPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  const st = await store.bootstrap();

  try {
    aiConfig = await apiRequest("/ai/config/");
  } catch {
    aiConfig = { is_enabled: true };
  }

  if (aiConfig.is_enabled === false) {
    const root = document.getElementById("ai-studio-root");
    if (root) {
      root.innerHTML = `
        <div class="empty-bag-box" style="grid-column:1 / -1;text-align:center;padding:3rem 1.5rem;">
          <h1 style="font-family:var(--font-serif);font-size:var(--text-2xl);">AI Beauty Concierge Offline</h1>
          <p class="section-subtitle" style="margin-inline:auto;margin-top:0.5rem;">
            Our AI consultation studio is temporarily paused for maintenance. Explore our curated collections below.
          </p>
          <a href="/catalog.html" class="btn btn-primary" style="margin-top:1.5rem;">Browse Collections</a>
        </div>
      `;
    }
    return;
  }

  const disclaimerEl = document.getElementById("ai-studio-disclaimer");
  if (disclaimerEl && aiConfig.disclaimer) {
    disclaimerEl.textContent = aiConfig.disclaimer;
  }

  await Promise.all([
    loadConversationList(),
    populateComparisonDropdowns(),
    renderCustomerProfileCard(st.user),
  ]);

  if (activeConversationId) {
    await openConversation(activeConversationId);
  } else {
    renderWelcomeCanvas();
  }

  document.getElementById("ai-studio-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("ai-studio-input");
    sendConsultationMessage(input?.value || "");
  });

  document.getElementById("ai-new-chat-btn")?.addEventListener("click", () => {
    activeConversationId = "";
    setStoredConversationId("");
    renderHistoryList();
    renderWelcomeCanvas();
  });

  document.getElementById("ai-clear-current-btn")?.addEventListener("click", async () => {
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
    await loadConversationList();
    renderWelcomeCanvas();
    showToast("Current conversation cleared.", "info");
  });

  document.getElementById("ai-clear-all-btn")?.addEventListener("click", async () => {
    if (!conversations.length) return;
    if (!window.confirm("Clear all saved AI beauty consultations?")) return;
    try {
      await apiRequest("/ai/conversations/", { method: "DELETE" });
      activeConversationId = "";
      setStoredConversationId("");
      await loadConversationList();
      renderWelcomeCanvas();
      showToast("All consultations cleared.", "success");
    } catch (err) {
      showToast(err.message || "Could not clear conversations.", "error");
    }
  });

  document.getElementById("ai-history-list")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-conv-id]");
    if (btn) openConversation(btn.getAttribute("data-conv-id"));
  });

  document.getElementById("run-compare-btn")?.addEventListener("click", () => {
    const selA = document.getElementById("compare-prod-a");
    const selB = document.getElementById("compare-prod-b");
    const idA = selA?.value || "";
    const idB = selB?.value || "";
    if (!idA || !idB || idA === idB) {
      showToast("Please select two different formulations to compare.", "info");
      return;
    }
    const nameA = selA.options[selA.selectedIndex]?.dataset?.name || "Formulation A";
    const nameB = selB.options[selB.selectedIndex]?.dataset?.name || "Formulation B";
    sendConsultationMessage(`Compare ${nameA} and ${nameB} side-by-side.`, [idA, idB]);
  });

  document.getElementById("ai-studio-messages")?.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-ai-prompt]");
    if (chip) {
      sendConsultationMessage(chip.getAttribute("data-ai-prompt"));
      return;
    }
    handleAiCardAddToCartClick(e);
  });
}

document.addEventListener("DOMContentLoaded", initAiAssistantPage);
