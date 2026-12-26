/**
 * Currency & display formatters supporting primary KRW pricing
 * alongside approximate Uzbekistan So'm (`~ ... so'm`) dual-currency clarity.
 */
import { store } from "./store.js";

const krwFormatter = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 0,
});

const uzsFormatter = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 0,
});

export function formatKrw(amount) {
  const numeric = Number(amount || 0);
  return `₩${krwFormatter.format(Math.round(numeric))}`;
}

export function formatApproxUzs(amountKrw, customRate = null) {
  const { settings } = store.getState();
  const rate = Number(customRate ?? settings.krw_to_uzs_rate ?? 9.3);
  const rawUzs = Number(amountKrw || 0) * rate;
  const roundedHundred = Math.round(rawUzs / 100) * 100;
  return `~ ${uzsFormatter.format(roundedHundred)} so'm`;
}

export function formatInlinePrice(amountKrw) {
  const { showSecondaryCurrency, settings } = store.getState();
  const krw = formatKrw(amountKrw);
  if (showSecondaryCurrency && settings.show_secondary_currency) {
    return `${krw} (${formatApproxUzs(amountKrw)})`;
  }
  return krw;
}

export function shouldShowSecondaryCurrency() {
  const { showSecondaryCurrency, settings } = store.getState();
  return Boolean(showSecondaryCurrency && settings.show_secondary_currency);
}

export function formatRatingStars(rating) {
  const clamped = Math.max(0, Math.min(5, Math.round(Number(rating || 5))));
  return "★".repeat(clamped) + "☆".repeat(5 - clamped);
}
