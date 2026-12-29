// Helpers every page uses.
//
// Text from papers, grants and company pages comes from outside, so it is never
// turned into HTML. el() adds strings as plain text: a title containing
// "<script>" shows up as those characters and does nothing. Do not use innerHTML.

// el("p", { class: "note" }, "Some text", el("strong", {}, "more"))
// An attribute whose name starts with "on" must be a function: { onclick: save }
export function el(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else element.setAttribute(name, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child !== null && child !== undefined && child !== false) element.append(child);
  }
  return element;
}

// A link to an outside page. Only http and https become links. Anything else,
// such as "javascript:...", is shown as plain text.
export function outsideLink(url, text) {
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return el("span", {}, text);
  }
  if (!["http:", "https:"].includes(parsed.protocol)) return el("span", {}, text);
  return el(
    "a",
    { href: parsed.href, target: "_blank", rel: "noopener noreferrer" },
    text,
    el("span", { class: "hidden" }, " (opens in a new tab)"),
  );
}

// "2026-12-29" or a full timestamp becomes "Dec 29, 2026".
export function showDate(value) {
  if (!value) return "unknown date";
  // A plain date has no time zone. Reading it as local noon keeps it on its day.
  const date = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value);
  if (Number.isNaN(date.getTime())) return "unknown date";
  return date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

// "Source: OpenAlex, fetched Dec 29, 2026"
export function sourceLine(source) {
  if (!source) return el("p", { class: "source" }, "Source missing");
  return el(
    "p",
    { class: "source" },
    "Source: ",
    outsideLink(source.url, source.name),
    `, fetched ${showDate(source.fetched_at)}`,
  );
}

// Data from our own server. Throws an Error with a message fit to show.
export async function getJSON(address, options) {
  let response;
  try {
    response = await fetch(address, options);
  } catch {
    throw new Error("Could not reach the app. Is it still running?");
  }
  if (response.ok) return response.json();
  const body = await response.json().catch(() => ({}));
  const error = new Error(
    typeof body.detail === "string" ? body.detail : "Something went wrong. Try again.",
  );
  error.status = response.status;
  throw error;
}

export function postJSON(address, data) {
  return getJSON(address, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

// A box for "loading", "nothing found" or an error. kind: "", "warning", "error"
export function notice(text, kind = "") {
  return el("p", { class: `notice ${kind}`, role: kind === "error" ? "alert" : null }, text);
}
