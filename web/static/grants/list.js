import { el, getJSON, notice } from "/static/shared.js";
import { grantHeading } from "/static/grants/common.js";

const form = document.getElementById("filters");
const results = document.getElementById("results");
const count = document.getElementById("count");
const pages = document.getElementById("pages");
const names = ["title", "agency", "deadline"];
let newest = 0; // Ignore an answer that arrives after a newer question.

function address(page) {
  const query = new URLSearchParams();
  for (const name of names) if (form.elements[name].value) query.set(name, form.elements[name].value);
  if (page > 1) query.set("page", page);
  const text = query.toString();
  return text ? `?${text}` : "";
}

function fillAgencies(agencies, chosen) {
  const select = form.elements.agency;
  // Keep a chosen agency that has no open grants left, so the filter stays visible.
  const all = chosen && !agencies.includes(chosen) ? [chosen, ...agencies] : agencies;
  select.replaceChildren(el("option", { value: "" }, "All agencies"),
    ...all.map((name) => el("option", { value: name }, name)));
  select.value = chosen;
}

async function show() {
  const mine = ++newest;
  const query = new URLSearchParams(location.search);
  form.elements.title.value = query.get("title") ?? "";
  form.elements.deadline.value = query.get("deadline") ?? "";
  fillAgencies([...form.elements.agency.options].slice(1).map((o) => o.value), query.get("agency") ?? "");
  count.textContent = "Loading grants.";
  pages.replaceChildren();
  let data;
  try {
    data = await getJSON(`/api/grants${location.search}`);
  } catch (error) {
    if (mine !== newest) return;
    count.textContent = "";
    results.replaceChildren(notice(error.message, "error"));
    return;
  }
  if (mine !== newest) return;
  fillAgencies(data.agencies, query.get("agency") ?? "");
  const first = (data.page - 1) * data.page_size + 1;
  const last = first + data.grants.length - 1;
  count.textContent = data.grants.length ? `Showing ${first} to ${last} of ${data.total} open grants` : "";
  results.replaceChildren(...(data.grants.length
    ? data.grants.map((grant) => el("article", { class: "card" }, ...grantHeading(grant)))
    : [notice(data.agencies.length ? "No open grants fit these filters."
        : "No open grants are loaded yet. Run: python -m grants.load")]));
  const go = (page, text) => el("button", { type: "button", class: "second", onclick: () => open(page) }, text);
  if (data.page > 1) pages.append(go(data.page - 1, "Previous"));
  if (last < data.total && data.grants.length) pages.append(go(data.page + 1, "Next"));
}

function open(page) {
  history.pushState(null, "", `/grants${address(page)}`);
  show();
  window.scrollTo(0, 0);
}

form.addEventListener("submit", (event) => { event.preventDefault(); open(1); });
document.getElementById("clear").addEventListener("click", () => {
  for (const name of names) form.elements[name].value = "";
  open(1);
});
window.addEventListener("popstate", show);
show();
