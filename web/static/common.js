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

export async function getJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const error = new Error(`The server answered with error ${response.status}`);
    error.status = response.status; // so a page can tell "not found" from a crash
    throw error;
  }
  return response.json();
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
        await getJson("/api/ratings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            tester_type: testerType, query, result_type: resultType, result_id: resultId, rating,
          }),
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
