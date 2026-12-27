import { api } from "../api.js";
import { dt, esc, formData, showError, toast } from "../ui.js";
import { mountShell } from "../shell.js";

const ctx = await mountShell("AI Assistant");
if (ctx) {
  try {
    const { config: c, analytics: a } = await api("/admin/ai/settings/");
    ctx.root.innerHTML = `
      <div class="grid kpi">
        <div class="card"><div class="kpi__label">Status</div><div class="kpi__value">${c.is_enabled ? "Enabled" : "Disabled"}</div><div class="kpi__sub">${esc(c.active_provider)} · ${esc(c.model_name)}</div></div>
        <div class="card"><div class="kpi__label">Conversations</div><div class="kpi__value">${a.total_conversations}</div></div>
        <div class="card"><div class="kpi__label">Customer messages</div><div class="kpi__value">${a.user_messages}</div></div>
        <div class="card"><div class="kpi__label">Assistant replies</div><div class="kpi__value">${a.assistant_messages}</div></div>
      </div>
      <div class="card"><h2>Configuration</h2>
        <p class="muted" style="margin-bottom:12px">Provider API keys are read from server environment variables and are never exposed here.</p>
        <form id="f">
          <label class="check"><input type="checkbox" name="is_enabled" ${c.is_enabled ? "checked" : ""}> Chatbot enabled</label>
          <div class="row"><div class="field"><label>Provider</label><select class="select" name="active_provider">${["gemini", "openai", "anthropic"].map((p) => `<option ${p === c.active_provider ? "selected" : ""}>${p}</option>`).join("")}</select></div>
          <div class="field"><label>Model</label><input class="input" name="model_name" value="${esc(c.model_name)}"></div>
          <div class="field"><label>Temperature (0–1)</label><input class="input" type="number" step="0.05" min="0" max="1" name="temperature" value="${esc(c.temperature)}"></div>
          <div class="field"><label>Max tokens</label><input class="input" type="number" min="100" name="max_tokens" value="${esc(c.max_tokens)}"></div></div>
          <div class="field"><label>Welcome message</label><input class="input" name="welcome_message" value="${esc(c.welcome_message)}"></div>
          <div class="field"><label>Suggested questions (one per line)</label><textarea class="textarea" name="suggested_questions">${esc((c.suggested_questions || []).join("\n"))}</textarea></div>
          <div class="field"><label>System instructions</label><textarea class="textarea" style="min-height:160px" name="system_instructions">${esc(c.system_instructions)}</textarea></div>
          <button class="btn btn--primary" type="submit">Save configuration</button></form></div>
      <div class="card"><h2>Most recommended products</h2>${a.top_recommended_products.map((p) => `<p>${esc(p.name)} <span class="muted">· ${esc(p.brand_name)} · ${p.recommendations_count}×</span></p>`).join("") || '<p class="muted">No recommendations recorded yet.</p>'}</div>
      <div class="card"><h2>Recent conversations</h2>${a.recent_conversations.map((v) => `<p>${esc(v.title)} <span class="muted">· ${esc(v.customer)} · ${v.message_count} msgs · ${dt(v.updated_at)}</span></p>`).join("") || '<p class="muted">No conversations yet.</p>'}</div>`;
    document.getElementById("f").onsubmit = async (e) => {
      e.preventDefault();
      const d = formData(e.target);
      d.suggested_questions = d.suggested_questions.split("\n").map((s) => s.trim()).filter(Boolean);
      try { await api("/admin/ai/settings/", { method: "PUT", body: d }); toast("AI configuration saved."); } catch (ex) { showError(ex); }
    };
  } catch (e) { showError(e); }
}
