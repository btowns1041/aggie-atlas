import { el, getJson, link, notice, postJson, sourceLine } from "/common.js";
import { checkedLine, companyId, majorsLine, tagLine } from "./parts.js";

const box = document.querySelector("#company");
const id = companyId();
const address = `/api/internships/companies/${id}`;

function sharedTopic(topic) {
  const papers = topic.paper_count === 1 ? "1 paper" : `${topic.paper_count} papers`;
  const shown = topic.papers.length < topic.paper_count ? ` Showing ${topic.papers.length}.` : "";
  return el(
    "div",
    {},
    el("p", {}, "Shared topic: ", el("strong", {}, topic.name), `, on ${papers}.${shown}`),
    el(
      "ul",
      { class: "papers" },
      topic.papers.map((paper) =>
        el("li", {}, link(paper.url, paper.title), paper.year ? ` (${paper.year})` : ""),
      ),
    ),
  );
}

function lab(professor) {
  const undergrads = { yes: "yes", no: "no" }[professor.takes_undergrads] ?? "unknown";
  return el(
    "li",
    { class: "card" },
    el("h3", {}, professor.profile_url
      ? link(professor.profile_url, professor.name)
      : professor.name),
    el("p", { class: "quiet" }, `${professor.department}. Takes undergrads: ${undergrads}.`),
    professor.shared_topics.map(sharedTopic),
    sourceLine(professor.source),
  );
}

function show({ company, labs, stale_after_days: days }, message) {
  document.title = `${company.name} | Aggie Atlas`;
  const status = el("p", { role: "status" }, message ?? "");
  const button = el("button", { type: "button", onclick: () => markChecked(button, status) },
    "I checked the job page today");
  const linked = new Set(labs.flatMap((item) => item.shared_topics.map((topic) => topic.name)));
  const alone = company.topics.filter((name) => !linked.has(name));
  box.replaceChildren(
    el("h1", {}, company.name),
    checkedLine(company, days),
    el("p", {}, link(company.job_page_url, `${company.name} job page`)),
    el("p", { class: "quiet" }, "Being listed here does not mean this company is hiring."),
    majorsLine(company.majors),
    tagLine("Topics", company.topics),
    sourceLine(company.source),
    el("div", { class: "row" }, button,
      el("a", { href: `/internships/form.html?id=${company.id}` }, "Edit")),
    status,
    el("h2", {}, "A&T labs that share a topic"),
    el("p", { class: "quiet" },
      "Listed by name, not ranked. Sharing a topic does not mean the lab and the company work together."),
    labs.length
      ? el("ul", { class: "plain" }, labs.map(lab))
      : notice("No loaded lab shares a topic with this company."),
    alone.length && labs.length ? el("p", { class: "quiet" }, `No loaded lab for: ${alone.join("; ")}.`) : "",
  );
}

async function markChecked(button, status) {
  button.disabled = true;
  try {
    await postJson(`${address}/checked`, {});
  } catch (error) {
    status.replaceChildren(notice(`Not saved. ${error.message}`, "error"));
    button.disabled = false;
    return;
  }
  await load("Saved. The last checked date is now today.");
}

async function load(message) {
  try {
    show(await getJson(address), message);
  } catch (error) {
    box.replaceChildren(notice(error.message, "error"));
  }
}

load();
