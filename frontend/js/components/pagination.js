/**
 * Accessible, reusable pagination component with smart ellipsis.
 */

export function renderPagination(container, { currentPage, totalPages, onPageChange }) {
  if (!container) return;
  container.innerHTML = "";

  if (!totalPages || totalPages <= 1) {
    container.hidden = true;
    return;
  }
  container.hidden = false;

  const nav = document.createElement("nav");
  nav.className = "pagination";
  nav.setAttribute("aria-label", "Catalog Pagination");

  const makeButton = (label, targetPage, { disabled = false, active = false, ariaLabel = "" } = {}) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `pagination__btn${active ? " is-active" : ""}`;
    btn.textContent = label;
    btn.disabled = disabled;
    if (ariaLabel) btn.setAttribute("aria-label", ariaLabel);
    if (active) btn.setAttribute("aria-current", "page");
    if (!disabled && !active) {
      btn.addEventListener("click", () => onPageChange(targetPage));
    }
    return btn;
  };

  nav.appendChild(
    makeButton("← Prev", currentPage - 1, {
      disabled: currentPage <= 1,
      ariaLabel: "Previous page",
    })
  );

  const pages = new Set([1, totalPages, currentPage, currentPage - 1, currentPage + 1]);
  const sorted = [...pages].filter((p) => p >= 1 && p <= totalPages).sort((a, b) => a - b);

  let prev = 0;
  for (const p of sorted) {
    if (prev && p - prev > 1) {
      const dots = document.createElement("span");
      dots.className = "pagination__ellipsis";
      dots.textContent = "…";
      dots.setAttribute("aria-hidden", "true");
      nav.appendChild(dots);
    }
    nav.appendChild(
      makeButton(String(p), p, {
        active: p === currentPage,
        ariaLabel: `Page ${p}`,
      })
    );
    prev = p;
  }

  nav.appendChild(
    makeButton("Next →", currentPage + 1, {
      disabled: currentPage >= totalPages,
      ariaLabel: "Next page",
    })
  );

  container.appendChild(nav);
}
