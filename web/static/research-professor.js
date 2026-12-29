// One professor: papers, grants, topics and sources.
import { el, getJson, link, sourceLine } from "/common.js";
import {
  count, grantItem, graphAddress, pageLink, paperItem, say, undergradLine,
} from "/research-parts.js";

const FIRST = 20; // papers shown before "Show all"

function paperSection(papers) {
  const section = el("section", {}, el("h2", {}, `Papers (${papers.length})`));
  if (!papers.length) {
    section.append(el("p", {}, "No confirmed papers yet."));
    return section;
  }
  const list = el("ul", { class: "reason" }, ...papers.slice(0, FIRST).map(paperItem));
  section.append(list);
  if (papers.length > FIRST) {
    const button = el("button", {}, `Showing ${FIRST} of ${papers.length}. Show all`);
    button.type = "button";
    button.addEventListener("click", () => {
      const rest = papers.slice(FIRST).map(paperItem);
      list.append(...rest);
      // Move the keyboard to the first new paper, since the button goes away.
      rest[0].tabIndex = -1;
      rest[0].focus();
      button.remove();
    });
    section.append(button);
  }
  return section;
}

function topicSection(topics) {
  const section = el("section", {}, el("h2", {}, `Topics (${topics.length})`));
  if (!topics.length) section.append(el("p", {}, "No topics yet."));
  else {
    section.append(
      el("p", { class: "quiet" }, "OpenAlex gives each paper its topics."),
      el("ul", { class: "plain" }, ...topics.map((topic) => el("li", { class: "tag" },
        pageLink(graphAddress("Topic", topic.id), topic.name), ` ${count(topic.papers, "paper")}`))),
    );
  }
  return section;
}

async function show() {
  const id = new URLSearchParams(location.search).get("id") ?? "";
  if (!/^\d+$/.test(id)) {
    say("This address has no professor in it. Start from a search.", "error");
    return;
  }
  let data;
  try {
    data = await getJson(`/api/research/researchers/${id}`);
  } catch (error) {
    say(error.status === 404 ? "There is no such professor." : `Could not load this page. ${error.message}`,
      "error");
    return;
  }
  const { researcher, papers, grants, topics } = data;
  document.title = `${researcher.name} | Aggie Atlas`;
  document.getElementById("name").textContent = researcher.name;
  say("");
  const content = document.getElementById("content");
  content.append(
    el("p", {}, researcher.department), sourceLine(researcher.source), undergradLine(researcher));
  if (researcher.profile_url) content.append(el("p", {}, link(researcher.profile_url, "Profile page")));
  content.append(
    el("p", {}, pageLink(graphAddress("Researcher", researcher.id), "See the link graph")),
    topicSection(topics),
    el("section", {}, el("h2", {}, `Grants won (${grants.length})`), grants.length
      ? el("ul", { class: "reason" }, ...grants.map(grantItem)) : el("p", {}, "No confirmed grants yet.")),
    paperSection(papers),
  );
}

show();
