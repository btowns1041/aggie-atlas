// Pieces shared by the search, professor and link graph pages.
import { element, link } from "/common.js";

// "2026-12-29" or a full timestamp becomes "Dec 29, 2026".
export function showDate(value) {
  if (!value) return "unknown date";
  // A plain date has no time zone. Reading it as local noon keeps it on its day.
  const date = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value);
  return date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

// An element holding text and other elements in order. Strings stay plain text.
export function group(tag, className, ...children) {
  const node = element(tag, "", className);
  node.append(...children);
  return node;
}

// "Source: OpenAlex, fetched Dec 1, 2026"
export function sourceLine(source) {
  return group("p", "quiet",
    "Source: ", link(source.url, source.name), `, fetched ${showDate(source.fetched_at)}`);
}

export function undergradLine(researcher) {
  const words = { yes: "yes, confirmed", no: "no, confirmed" };
  const line = group("p", "", `Takes undergrads: ${words[researcher.takes_undergrads] ?? "unknown"}`);
  const source = researcher.takes_undergrads_source;
  if (source) {
    line.append(" (", link(source.url, source.name), `, ${showDate(source.fetched_at)})`);
  }
  return line;
}

export function paperItem(paper) {
  return group("li", "", element("strong", paper.title), ` (paper, ${paper.year ?? "year unknown"})`,
    sourceLine(paper.source));
}

export function grantItem(grant) {
  const role = grant.role === "lead" ? "lead researcher" : "co-lead";
  const facts = `Grant ${grant.award_number} from ${grant.funder}, ${role}, `
    + `${showDate(grant.starts_on)} to ${showDate(grant.ends_on)}`;
  return group("li", "", element("strong", grant.title), element("p", facts), sourceLine(grant.source));
}

export function pageLink(address, text) {
  const node = element("a", text);
  node.href = address;
  return node;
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
