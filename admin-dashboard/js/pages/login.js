import { api, session } from "../api.js";

const form = document.getElementById("login-form");
const err = document.getElementById("login-err");
const btn = document.getElementById("login-btn");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  err.hidden = true;
  btn.disabled = true;
  btn.textContent = "Signing in…";
  try {
    const res = await api("/admin/auth/login/", {
      method: "POST",
      body: { email: form.email.value.trim(), password: form.password.value },
    });
    session.set(res.admin_token, res.user);
    window.location.href = "index.html";
  } catch (ex) {
    err.textContent = ex.message || "Sign-in failed.";
    err.hidden = false;
    btn.disabled = false;
    btn.textContent = "Sign in";
  }
});
