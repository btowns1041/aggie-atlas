import { element, getJson } from "/common.js";
import { grantCard, notice } from "/grants/shared.js";

const form = document.getElementById("filters");
const results = document.getElementById("results");
const count = document.getElementById("count");
const pages = document.getElementById("pages");
const names = ["title", "agency", "deadline"];
let agencies = [];
let newest = 0; // Ignore an answer that arrives after a newer question.

function fillAgencies(chosen) {
  // Keep a chosen agency with no open grants left, so the filter stays visible.
  const all = chosen && !agencies.includes(chosen) ? [chosen, ...agencies] : agencies;
  const options = ["", ...all].map((name) => {
    const option = element("option", name || "All agencies");
    option.value = name;
    return option;
  });
  form.elements.agency.replaceChildren(...options);
  form.elements.agency.value = chosen;
}

// The address holds the filters, so Back works and a search can be shared.
function open(page) {
  const query = new URLSearchParams();
  for (const name of names) if (form.elements[name].value) query.set(name, form.elements[name].value);
  if (page > 1) query.set("page", page);
  history.pushState(null, "", `/grants/${query.size ? `?${query}` : ""}`);
  show();
  window.scrollTo(0, 0);
}

function pageButton(page, text) {
  const button = element("button", text);
  button.type = "button";
  button.addEventListener("click", () => open(page));
  return button;
}

async function show() {
  const mine = ++newest;
  const query = new URLSearchParams(location.search);
  form.elements.title.value = query.get("title") ?? "";
  form.elements.deadline.value = query.get("deadline") ?? "";
  fillAgencies(query.get("agency") ?? "");
  count.textContent = "Loading grants.";
  pages.replaceChildren();
  let data;
  try {
    data = await getJson(`/api/grants${location.search}`);
  } catch (error) {
    if (mine !== newest) return;
    count.textContent = "";
    results.replaceChildren(notice(error.message, "error"));
    return;
  }
  if (mine !== newest) return;
  agencies = data.agencies;
  fillAgencies(query.get("agency") ?? "");
  if (!data.grants.length) {
    count.textContent = "";
    results.replaceChildren(notice(agencies.length ? "No open grants fit these filters."
      : "No open grants are loaded yet. Run: python -m grants.load"));
    return;
  }
  const first = (data.page - 1) * data.page_size + 1;
  const last = first + data.grants.length - 1;
  count.textContent = `Showing ${first} to ${last} of ${data.total} open grants`;
  results.replaceChildren(...data.grants.map(grantCard));
  if (data.page > 1) pages.append(pageButton(data.page - 1, "Previous"));
  if (last < data.total) pages.append(pageButton(data.page + 1, "Next"));
}

form.addEventListener("submit", (event) => { event.preventDefault(); open(1); });
document.getElementById("clear").addEventListener("click", () => {
  for (const name of names) form.elements[name].value = "";
  open(1);
});
window.addEventListener("popstate", show);
show();
