/** Dependency-free SVG charts. */
import { esc } from "./ui.js";

export function lineChart(el, series, { valueKey, labelKey, format = (v) => v }) {
  const W = 640, H = 240, P = { l: 56, r: 14, t: 14, b: 28 };
  const vals = series.map((s) => Number(s[valueKey] || 0));
  const max = Math.max(...vals, 1);
  const x = (i) => P.l + (i * (W - P.l - P.r)) / Math.max(series.length - 1, 1);
  const y = (v) => P.t + (H - P.t - P.b) * (1 - v / max);
  const pts = vals.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  const grid = [0, 0.5, 1].map((f) => {
    const gy = P.t + (H - P.t - P.b) * (1 - f);
    return `<line x1="${P.l}" x2="${W - P.r}" y1="${gy}" y2="${gy}" stroke="#E3E6EC"/><text x="${P.l - 6}" y="${gy + 4}" text-anchor="end" font-size="10" fill="#7C8394">${esc(format(max * f))}</text>`;
  }).join("");
  const labels = series.map((s, i) => (i % 2 === 0 ? `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#7C8394">${esc(String(s[labelKey]).slice(5))}</text>` : "")).join("");
  const dots = vals.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="3" fill="#8A5A3B"><title>${esc(series[i][labelKey])}: ${esc(format(v))}</title></circle>`).join("");
  el.innerHTML = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Revenue trend">${grid}<polyline fill="none" stroke="#8A5A3B" stroke-width="2.5" points="${pts}"/>${dots}${labels}</svg>`;
}
