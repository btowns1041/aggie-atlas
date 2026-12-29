// One professor: papers, grants, topics and sources.
import { element, getJson, link } from "/common.js";
import {
  count, grantItem, graphAddress, group, pageLink, paperItem, say, sourceLine, undergradLine,
} from "/research-parts.js";

const FIRST = 20; // papers shown before "Show all"

function paperSection(papers) {
  const section = group("section", "", element("h2", `Papers (${papers.length})`));
  if (!papers.length) {
    section.append(element("p", "No confirmed papers yet."));
    return section;
  }
  const list = group("ul", "reason", ...papers.slice(0, FIRST).map(paperItem));
  section.append(list);
  if (papers.length > FIRST) {
    const button = element("button", `Showing ${FIRST} of ${papers.length}. Show all`);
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
  const section = group("section", "", element("h2", `Topics (${topics.length})`));
  if (!topics.length) section.append(element("p", "No topics yet."));
  else {
    section.append(
      element("p", "OpenAlex gives each paper its topics.", "quiet"),
      group("ul", "plain", ...topics.map((topic) => group("li", "tag",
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
  content.append(element("p", researcher.department), undergradLine(researcher));
  if (researcher.profile_url) content.append(group("p", "", link(researcher.profile_url, "Profile page")));
  content.append(
    sourceLine(researcher.source),
    group("p", "", pageLink(graphAddress("Researcher", researcher.id), "See the link graph")),
    topicSection(topics),
    group("section", "", element("h2", `Grants won (${grants.length})`), grants.length
      ? group("ul", "reason", ...grants.map(grantItem)) : element("p", "No confirmed grants yet.")),
    paperSection(papers),
  );
}

show();
