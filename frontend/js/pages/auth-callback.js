/**
 * Unified Security Callback Processor:
 * 1. Google OAuth 2.0 (`?provider=google&code=...&state=...`)
 * 2. Kakao OAuth 2.0 (`?provider=kakao&code=...&state=...`)
 * 3. Email Verification (`?action=verify-email&token=...`)
 * 4. Password Reset Confirmation (`?action=reset-password&uid=...&token=...`)
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { escapeHtml } from "../core/dom.js";
import { store } from "../core/store.js";

async function initCallbackPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");
  await store.bootstrap();

  const params = new URLSearchParams(window.location.search);
  const rawState = params.get("state") || "";
  const inferredProvider = rawState.startsWith("google_")
    ? "google"
    : rawState.startsWith("kakao_")
    ? "kakao"
    : "";
  const provider = (params.get("provider") || inferredProvider).toLowerCase();
  const action = (params.get("action") || "").toLowerCase();
  const titleEl = document.getElementById("callback-title");
  const msgEl = document.getElementById("callback-message");
  const area = document.getElementById("callback-dynamic-area");

  // 1 & 2. OAuth 2.0 Callback
  if (provider === "google" || provider === "kakao") {
    const oauthErr = params.get("error");
    const code = params.get("code");
    const state = params.get("state");

    if (oauthErr || !code) {
      titleEl.textContent = "Sign-In Cancelled";
      msgEl.textContent = "Authorization was cancelled or declined by the provider.";
      area.innerHTML = `<a href="/login.html" class="btn btn-primary" style="width:100%;">Return to Sign In</a>`;
      return;
    }

    try {
      const res = await apiRequest(`/auth/oauth/${provider}/callback/`, {
        method: "POST",
        body: { code, state },
      });
      store.setUser(res.user);
      showToast(res.message, "success");
      const nextUrl = res.next && res.next.startsWith("/") ? res.next : "/account.html";
      window.location.replace(nextUrl);
    } catch (err) {
      titleEl.textContent = "Unable to Complete Social Sign-In";
      msgEl.textContent = err.message || "Your authorization code expired or could not be verified.";
      area.innerHTML = `<a href="/login.html" class="btn btn-primary" style="width:100%;">Try Signing In Again</a>`;
    }
    return;
  }

  // 3. Single-Use Email Verification
  if (action === "verify-email") {
    const token = params.get("token") || "";
    try {
      const res = await apiRequest("/auth/email/verify/", {
        method: "POST",
        body: { token },
      });
      titleEl.textContent = "Email Verified";
      msgEl.textContent = res.message;
      area.innerHTML = `<a href="/account.html" class="btn btn-primary" style="width:100%;">Continue to My Account</a>`;
    } catch (err) {
      titleEl.textContent = "Verification Link Expired";
      msgEl.textContent = err.message || "This verification link is invalid or has already been used.";
      area.innerHTML = `<a href="/account.html" class="btn btn-outline" style="width:100%;">Go to Account Settings</a>`;
    }
    return;
  }

  // 4. Password Reset Confirmation Form
  if (action === "reset-password") {
    const uid = params.get("uid") || "";
    const token = params.get("token") || "";
    titleEl.textContent = "Choose a New Password";
    msgEl.textContent = "Enter a strong password of at least 8 characters.";
    area.innerHTML = `
      <div class="auth-alert auth-alert--error" id="reset-err" hidden></div>
      <form id="reset-confirm-form">
        <div class="auth-field">
          <label for="new-pw">New Password</label>
          <input class="auth-input" type="password" id="new-pw" minlength="8" required />
        </div>
        <div class="auth-field">
          <label for="new-pw-confirm">Confirm New Password</label>
          <input class="auth-input" type="password" id="new-pw-confirm" minlength="8" required />
        </div>
        <button type="submit" class="btn btn-primary" style="width:100%;">Save New Password</button>
      </form>
    `;

    area.querySelector("#reset-confirm-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const pw = area.querySelector("#new-pw").value;
      const pwc = area.querySelector("#new-pw-confirm").value;
      const errBox = area.querySelector("#reset-err");
      try {
        const res = await apiRequest("/auth/password/reset/", {
          method: "POST",
          body: { uid, token, new_password: pw, new_password_confirm: pwc },
        });
        titleEl.textContent = "Password Updated";
        msgEl.textContent = res.message;
        area.innerHTML = `<a href="/login.html" class="btn btn-primary" style="width:100%;">Sign In Now</a>`;
      } catch (err) {
        errBox.textContent = escapeHtml(err.message || "Invalid or expired reset link.");
        errBox.hidden = false;
      }
    });
    return;
  }

  titleEl.textContent = "Invalid Verification Link";
  msgEl.textContent = "No active verification parameters were found in this URL.";
  area.innerHTML = `<a href="/index.html" class="btn btn-outline" style="width:100%;">Return Home</a>`;
}

document.addEventListener("DOMContentLoaded", initCallbackPage);
