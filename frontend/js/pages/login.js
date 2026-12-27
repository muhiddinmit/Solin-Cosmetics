/**
 * Solin Cosmetics — Customer Login & Real Google/Kakao OAuth 2.0 Launcher
 */
import { mountGlobalFooter } from "../components/footer.js";
import { mountGlobalHeader } from "../components/navbar.js";
import { showToast } from "../components/toast.js";
import { apiRequest } from "../core/api-client.js";
import { store } from "../core/store.js";

function resolveSafeNext() {
  const raw = new URLSearchParams(window.location.search).get("next") || "/account.html";
  return raw.startsWith("/") && !raw.startsWith("//") ? raw : "/account.html";
}

function showError(msg) {
  const box = document.getElementById("auth-error-box");
  const ok = document.getElementById("auth-success-box");
  if (ok) ok.hidden = true;
  if (box) {
    box.textContent = msg;
    box.hidden = false;
  }
}

function showSuccess(msg) {
  const box = document.getElementById("auth-success-box");
  const err = document.getElementById("auth-error-box");
  if (err) err.hidden = true;
  if (box) {
    box.textContent = msg;
    box.hidden = false;
  }
}

async function startOAuthFlow(provider) {
  const nextPath = resolveSafeNext();
  try {
    const res = await apiRequest(
      `/auth/oauth/${provider}/url/?next=${encodeURIComponent(nextPath)}`
    );
    if (res?.authorization_url) {
      window.location.href = res.authorization_url;
    }
  } catch (err) {
    showError(err.message || `Could not start ${provider} sign-in.`);
  }
}

async function initLoginPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");

  const nextPath = resolveSafeNext();
  const regLink = document.getElementById("goto-register-link");
  if (regLink && nextPath !== "/account.html") {
    regLink.href = `/register.html?next=${encodeURIComponent(nextPath)}`;
  }

  const st = await store.bootstrap();
  if (st.user) {
    window.location.replace(nextPath);
    return;
  }

  document
    .getElementById("google-oauth-btn")
    ?.addEventListener("click", () => startOAuthFlow("google"));
  document
    .getElementById("kakao-oauth-btn")
    ?.addEventListener("click", () => startOAuthFlow("kakao"));

  document.getElementById("toggle-forgot-btn")?.addEventListener("click", () => {
    const panel = document.getElementById("forgot-password-form");
    if (panel) panel.hidden = !panel.hidden;
  });

  document.getElementById("forgot-password-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = document.getElementById("forgot-email")?.value.trim();
    if (!email) return;
    try {
      const res = await apiRequest("/auth/password/forgot/", {
        method: "POST",
        body: { email },
      });
      showSuccess(res.message);
      showToast(res.message, "success");
    } catch (err) {
      showError(err.message || "Could not request password reset.");
    }
  });

  const form = document.getElementById("login-form");
  const btn = document.getElementById("login-submit-btn");
  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Signing In…";
    }
    try {
      const res = await apiRequest("/auth/login/", {
        method: "POST",
        body: {
          email: form.email.value.trim(),
          password: form.password.value,
          remember_me: Boolean(form.remember_me.checked),
        },
      });
      store.setUser(res.user);
      showToast("Welcome back to Solin Cosmetics.", "success");
      window.location.href = nextPath;
    } catch (err) {
      showError(err.message || "Invalid email or password.");
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Sign In";
      }
    }
  });
}

document.addEventListener("DOMContentLoaded", initLoginPage);
