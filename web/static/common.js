// Shared by every page. Text from outside sources goes in as plain text, never
// as HTML, so a paper title cannot run code in the page.

export function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Build an element: el("p", { class: "quiet" }, "Some text", el("strong", {}, "more"))
// Text goes in as plain text. An attribute that starts with "on" is a function:
// { onclick: save }. For an address from outside, use link, which checks it.
export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value);
  }
  node.append(...children.flat());
  return node;
}

// A link to another website. Anything but a normal web address stays plain text.
export function link(url, text) {
  if (!/^https?:\/\//i.test(url)) return el("span", {}, text);
  const node = el("a", {}, text, el("span", { class: "spoken" }, " (opens in a new tab)"));
  node.href = url;
  node.target = "_blank";
  node.rel = "noopener noreferrer";
  return node;
}

// "2026-12-29" or a full time becomes "Dec 29, 2026".
export function showDate(value) {
  if (!value) return "unknown date";
  // A plain date has no time zone. Reading it as local noon keeps it on its day.
  const date = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00` : value);
  return date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

// Where a fact came from: "Source: OpenAlex, fetched Dec 1, 2026"
export function sourceLine(source) {
  return el("p", { class: "quiet" }, "Source: ", link(source.url, source.name),
    `, fetched ${showDate(source.fetched_at)}`);
}

// A message in a box. kind: "", "warning" or "error". Errors are read aloud at once.
export function notice(text, kind = "") {
  return el("p", { class: `notice ${kind}`, ...(kind === "error" && { role: "alert" }) }, text);
}

// Ask the server for data. An error's message is ready to show: the server's own
// explanation if it gave one. error.status tells "not found" (404) from a crash.
export async function getJson(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Could not reach the app. Is it still running?");
  }
  if (response.ok) return response.json();
  const answer = await response.json().catch(() => null);
  const error = new Error(typeof answer?.detail === "string"
    ? answer.detail : `The server answered with error ${response.status}`);
  error.status = response.status;
  throw error;
}

// Send a change. It is saved only if this gives no error.
export function postJson(url, data) {
  return getJson(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

// Good and Bad buttons for one result. resultType: Researcher, Opportunity, Company.
export function ratingButtons({ testerType, query, resultType, resultId }) {
  const box = element("div", "", "rating");
  const message = element("span");
  message.setAttribute("role", "status");
  const buttons = ["good", "bad"].map((rating) => {
    const button = element("button", rating === "good" ? "Good match" : "Bad match");
    button.type = "button";
    button.addEventListener("click", async () => {
      buttons.forEach((item) => { item.disabled = true; });
      try {
        await postJson("/api/ratings", {
          tester_type: testerType, query, result_type: resultType, result_id: resultId, rating,
        });
        message.textContent = "Saved. Thank you.";
        // The buttons are off now, so keep the keyboard's place here.
        message.tabIndex = -1;
        message.focus();
      } catch (error) {
        message.textContent = `Not saved. ${error.message}`;
        buttons.forEach((item) => { item.disabled = false; });
      }
    });
    return button;
  });
  box.append(...buttons, message);
  return box;
}
