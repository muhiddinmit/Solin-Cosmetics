/**
 * Solin Cosmetics — Customer Registration & Social OAuth 2.0 Sign-Up Controller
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
  const box = document.getElementById("reg-error-box");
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
    showError(err.message || `Could not start ${provider} sign-up.`);
  }
}

async function initRegisterPage() {
  mountGlobalHeader("#site-header-root");
  mountGlobalFooter("#site-footer-root");

  const nextPath = resolveSafeNext();
  const loginLink = document.getElementById("goto-login-link");
  if (loginLink && nextPath !== "/account.html") {
    loginLink.href = `/login.html?next=${encodeURIComponent(nextPath)}`;
  }

  const st = await store.bootstrap();
  if (st.user) {
    window.location.replace(nextPath);
    return;
  }

  document
    .getElementById("reg-google-btn")
    ?.addEventListener("click", () => startOAuthFlow("google"));
  document
    .getElementById("reg-kakao-btn")
    ?.addEventListener("click", () => startOAuthFlow("kakao"));

  const form = document.getElementById("register-form");
  const btn = document.getElementById("reg-submit-btn");

  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (form.password.value !== form.password_confirm.value) {
      showError("Passwords do not match.");
      return;
    }

    if (btn) {
      btn.disabled = true;
      btn.textContent = "Creating Account…";
    }
    try {
      const res = await apiRequest("/auth/register/", {
        method: "POST",
        body: {
          first_name: form.first_name.value.trim(),
          last_name: form.last_name.value.trim(),
          email: form.email.value.trim(),
          phone_number: form.phone_number.value.trim(),
          password: form.password.value,
          password_confirm: form.password_confirm.value,
          marketing_opt_in: Boolean(form.marketing_opt_in.checked),
          remember_me: true,
        },
      });
      store.setUser(res.user);
      showToast(res.message, "success");
      window.location.href = nextPath;
    } catch (err) {
      showError(err.message || "Could not create your account.");
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Create Account";
      }
    }
  });
}

document.addEventListener("DOMContentLoaded", initRegisterPage);
