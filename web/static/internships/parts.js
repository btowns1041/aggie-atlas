// Pieces used by more than one internship page. Text always goes in as plain
// text, never as HTML, so a company name cannot run code in the page.
import { link } from "/common.js";

// el("p", { class: "quiet" }, "Some text", el("strong", {}, "more"))
// An attribute whose name starts with "on" is a function: { onclick: save }
export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value);
  }
  node.append(...children.flat());
  return node;
}

export function notice(text, kind = "") {
  return el("p", { class: `notice ${kind}`, ...(kind === "error" && { role: "alert" }) }, text);
}

export function outsideLink(url, text) {
  const node = link(url, text);
  if (node.href) node.append(el("span", { class: "spoken" }, " (opens in a new tab)"));
  return node;
}

// The company's number from the address, or null when there is none.
export function companyId() {
  const id = new URLSearchParams(location.search).get("id") ?? "";
  return /^\d+$/.test(id) ? id : null;
}

// "2026-12-29" or a full time becomes "Dec 29, 2026".
function showDate(value) {
  // A plain date has no time zone. Reading it as local noon keeps it on its day.
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

export function sourceLine(source) {
  return el("p", { class: "quiet" }, "Source: ", outsideLink(source.url, source.name),
    `, read ${showDate(source.fetched_at)}`);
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

// Like getJson in common.js, but an error carries the server's explanation, so
// the form can say which box to fix.
export async function getData(address, options) {
  let response;
  try {
    response = await fetch(address, options);
  } catch {
    throw new Error("Could not reach the app. Is it still running?");
  }
  if (response.ok) return response.json();
  const { detail } = await response.json().catch(() => ({}));
  throw new Error(typeof detail === "string"
    ? detail
    : `The server answered with error ${response.status}`);
}

export function postData(address, data) {
  return getData(address, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}
