import { el, getJSON, notice, postJSON } from "/static/shared.js";

const FIELDS = ["name", "majors", "topics", "job_page_url", "source_url", "last_checked_on"];
// The checks on the server name the fields as the CSV does. Say it in plain words.
const PLAIN_NAMES = {
  job_page_url: "The job page link",
  source_url: "The link to where this came from",
  last_checked_on: "The date",
  name: "The company name",
  majors: "The list of majors",
  topics: "The list of topics",
};
const form = document.querySelector("#company-form");
const message = document.querySelector("#message");
const topicCheck = document.querySelector("#topic-check");
const save = document.querySelector("#save");
const topics = form.elements.topics;
// The company's number, or null on the page for adding one.
const id = /^\/internships\/(\d+)\/edit$/.exec(location.pathname)?.[1] ?? null;
const address = "/api/internships/companies" + (id ? `/${id}` : "");

function plainWords(problem) {
  const field = FIELDS.find((name) => problem.startsWith(`${name} `));
  return field ? PLAIN_NAMES[field] + problem.slice(field.length) : problem;
}

function showProblems(text) {
  message.replaceChildren(
    el("div", { class: "notice error" }, "Not saved.",
      el("ul", {}, text.split("\n").map((line) => el("li", {}, plainWords(line))))),
  );
  message.focus();
}

function replaceTopic(typed, chosen) {
  const items = topics.value.split(";").map((item) => item.trim()).filter(Boolean);
  const same = (item) => item.split(/\s+/).join(" ").toLowerCase() === typed.toLowerCase();
  topics.value = items.map((item) => (same(item) ? chosen : item)).join("; ");
  topics.focus();
  checkTopics();
}

function unmatchedLine({ typed, suggestions }) {
  if (!suggestions.length) {
    return el("p", {}, `"${typed}" matches no topic on a loaded A&T paper. It can be saved, but leads to no labs.`);
  }
  return el("p", {}, `"${typed}" is not an exact match. Did you mean: `,
    suggestions.map((name) =>
      el("button", { type: "button", class: "second", onclick: () => replaceTopic(typed, name) }, name)));
}

let newestCheck = 0;
async function checkTopics() {
  const check = ++newestCheck;
  if (!topics.value.trim()) return topicCheck.replaceChildren();
  let parts;
  try {
    const wanted = new URLSearchParams({ typed: topics.value });
    const { matched, unmatched } = await getJSON(`/api/internships/topic-check?${wanted}`);
    parts = unmatched.map(unmatchedLine);
    if (matched.length) parts.unshift(el("p", {}, `Matches: ${matched.join("; ")}`));
  } catch (error) {
    parts = [notice(`Could not check the topics. ${error.message}`, "error")];
  }
  // An older, slower answer must not replace a newer one.
  if (check === newestCheck) topicCheck.replaceChildren(...parts);
}

let waiting;
topics.addEventListener("input", () => {
  clearTimeout(waiting);
  waiting = setTimeout(checkTopics, 300);
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  save.disabled = true;
  message.replaceChildren();
  try {
    const saved = await postJSON(address, Object.fromEntries(new FormData(form)));
    location.assign(`/internships/${saved.id}`);
  } catch (error) {
    showProblems(error.message);
    save.disabled = false;
  }
});

async function start() {
  if (!id) return;
  document.querySelector("#heading").textContent = "Edit a company";
  document.querySelector("#back").href = `/internships/${id}`;
  save.disabled = true;
  try {
    const { company } = await getJSON(address);
    form.elements.name.value = company.name;
    for (const name of ["majors", "topics"]) form.elements[name].value = company[name].join("; ");
    form.elements.job_page_url.value = company.job_page_url;
    form.elements.source_url.value = company.source.url;
    form.elements.last_checked_on.value = company.last_checked_on;
    save.disabled = false;
    checkTopics();
  } catch (error) {
    // Save stays off, so an empty form cannot replace a real entry.
    message.replaceChildren(notice(error.message, "error"));
  }
}

start();
