// Shared by every page. Text from outside sources goes in as plain text, never
// as HTML, so a paper title cannot run code in the page.

export function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

// A link that opens only normal web addresses.
export function link(url, text) {
  if (!/^https?:\/\//i.test(url)) return element("span", text);
  const node = element("a", text);
  node.href = url;
  node.target = "_blank";
  node.rel = "noopener noreferrer";
  return node;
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
