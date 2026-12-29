import { el, getJSON, notice, outsideLink, sourceLine } from "/static/shared.js";
import { checkedLine, tagLine } from "./parts.js";

const list = document.querySelector("#companies");
const count = document.querySelector("#count");
const asked = new URLSearchParams(location.search);

function card(company, staleAfterDays) {
  return el(
    "li",
    { class: "card" },
    el("h2", {}, el("a", { href: `/internships/${company.id}` }, company.name)),
    checkedLine(company, staleAfterDays),
    tagLine("Majors", company.majors),
    tagLine("Topics", company.topics),
    el("p", {}, outsideLink(company.job_page_url, `${company.name} job page`)),
    sourceLine(company.source),
  );
}

function fill(select, choices, chosen) {
  for (const choice of choices) select.append(el("option", { value: choice.id }, choice.name));
  if (chosen && choices.some((choice) => String(choice.id) === chosen)) select.value = chosen;
}

async function load() {
  const wanted = new URLSearchParams();
  for (const name of ["major_id", "topic_id"]) {
    if (asked.get(name)) wanted.set(name, asked.get(name));
  }
  const data = await getJSON(`/api/internships/companies?${wanted}`);
  fill(document.querySelector("#major"), data.choices.majors, asked.get("major_id"));
  fill(document.querySelector("#topic"), data.choices.topics, asked.get("topic_id"));
  const total = data.companies.length;
  if (total) count.textContent = total === 1 ? "1 company" : `${total} companies`;
  else if (wanted.size) count.textContent = "No companies fit these filters.";
  else count.textContent = "No companies have been added yet.";
  list.replaceChildren(...data.companies.map((company) => card(company, data.stale_after_days)));
}

load().catch((error) => count.replaceChildren(notice(error.message, "error")));
