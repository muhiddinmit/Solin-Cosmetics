/**
 * Accessible toast notification component.
 */

let containerEl = null;

function getContainer() {
  if (containerEl && document.body.contains(containerEl)) {
    return containerEl;
  }
  containerEl = document.createElement("div");
  containerEl.className = "toast-container";
  containerEl.setAttribute("aria-live", "polite");
  containerEl.setAttribute("aria-atomic", "true");
  document.body.appendChild(containerEl);
  return containerEl;
}

export function showToast(message, type = "info", durationMs = 3600) {
  const host = getContainer();
  const toast = document.createElement("div");
  toast.className = `toast toast--${type}`;
  toast.setAttribute("role", "status");

  const textSpan = document.createElement("span");
  textSpan.textContent = message;

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.setAttribute("aria-label", "Dismiss notification");
  closeBtn.textContent = "✕";
  closeBtn.style.opacity = "0.75";
  closeBtn.addEventListener("click", () => toast.remove());

  toast.append(textSpan, closeBtn);
  host.appendChild(toast);

  window.setTimeout(() => {
    if (toast.isConnected) {
      toast.remove();
    }
  }, durationMs);
}
