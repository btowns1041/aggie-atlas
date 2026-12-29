// Pieces shared by the search, professor and link graph pages.
import { el, showDate, sourceLine } from "/common.js";

export function undergradLine(researcher) {
  const words = { yes: "yes, confirmed", no: "no, confirmed" };
  const source = researcher.takes_undergrads_source;
  return el("div", {},
    el("p", {}, `Takes undergrads: ${words[researcher.takes_undergrads] ?? "unknown"}`),
    source ? sourceLine(source) : "");
}

export function paperItem(paper) {
  return el("li", {}, el("strong", {}, paper.title), ` (paper, ${paper.year ?? "year unknown"})`,
    sourceLine(paper.source));
}

export function grantItem(grant) {
  const role = grant.role === "lead" ? "lead researcher" : "co-lead";
  const facts = `Grant ${grant.award_number} from ${grant.funder}, ${role}, `
    + `${showDate(grant.starts_on)} to ${showDate(grant.ends_on)}`;
  return el("li", {}, el("strong", {}, grant.title), el("p", {}, facts), sourceLine(grant.source));
}

export function pageLink(address, text) {
  return el("a", { href: address }, text);
}

export const professorAddress = (id) => `/research-professor.html?id=${encodeURIComponent(id)}`;
export const graphAddress = (type, key) =>
  `/research-graph.html?type=${encodeURIComponent(type)}&id=${encodeURIComponent(key)}`;

// "1 paper", "3 papers"
export const count = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;

// Put a message in the page's status line, which screen readers read aloud.
export function say(text, kind = "") {
  const status = document.getElementById("status");
  status.textContent = text;
  status.className = kind ? `notice ${kind}` : "";
}
