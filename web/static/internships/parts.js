// Pieces used by more than one internship page.
import { el, showDate } from "/common.js";

// The company's number from the address, or null when there is none.
export function companyId() {
  const id = new URLSearchParams(location.search).get("id") ?? "";
  return /^\d+$/.test(id) ? id : null;
}

export function checkedLine(company, staleAfterDays) {
  const text = `Last checked ${showDate(company.last_checked_on)}`;
  if (!company.stale) return el("p", { class: "quiet" }, text);
  return el("p", { class: "stale" },
    `Warning: this may be out of date. ${text}, more than ${staleAfterDays} days ago.`);
}

export function tagLine(label, names) {
  return el("p", {}, `${label}: `,
    names.length ? names.map((name) => el("span", { class: "tag" }, name)) : "none entered");
}
