// The search page.
import { element, getJson, ratingButtons } from "/common.js";
import {
  count, grantItem, graphAddress, group, pageLink, paperItem, professorAddress, say, sourceLine,
  undergradLine,
} from "/research-parts.js";

const form = document.getElementById("search");
const input = document.getElementById("interest");
const tester = document.getElementById("tester");
const results = document.getElementById("results");
let latest = 0; // so a slow old search cannot replace a newer one

function resultCard({ researcher, reason }, position, query) {
  const card = element("li", "", "card");
  const heading = element("h2");
  heading.append(`${position}. `, pageLink(professorAddress(researcher.id), researcher.name));
  const found = [];
  if (reason.papers.length) found.push(count(reason.papers.length, "paper"));
  if (reason.grants.length) found.push(count(reason.grants.length, "grant"));
  card.append(
    heading,
    element("p", researcher.department),
    sourceLine(researcher.source),
    undergradLine(researcher),
    element("h3", `Why this result: ${found.join(" and ")}`),
    group("ul", "reason", ...reason.papers.map(paperItem), ...reason.grants.map(grantItem)),
    pageLink(graphAddress("Researcher", researcher.id), `See links for ${researcher.name}`),
  );

  // The buttons appear after the tester says which they are, so no rating is
  // saved under a guess.
  const place = element("div");
  place.setAttribute("role", "group");
  place.setAttribute("aria-label", `Rate ${researcher.name}`);
  const showButtons = () => {
    const chosen = tester.querySelector("input:checked");
    if (!chosen || place.dataset.tester === chosen.value) return;
    place.dataset.tester = chosen.value;
    place.replaceChildren(ratingButtons({
      testerType: chosen.value, query, resultType: "Researcher", resultId: researcher.id,
    }));
  };
  showButtons();
  tester.addEventListener("change", showButtons);
  card.append(place);
  return card;
}

async function search(query) {
  const turn = ++latest;
  results.replaceChildren();
  tester.hidden = true;
  say("Searching...");
  let answer;
  try {
    answer = await getJson(`/api/research/search?${new URLSearchParams({ q: query })}`);
  } catch (error) {
    if (turn === latest) say(`The search did not work. ${error.message}`, "error");
    return;
  }
  if (turn !== latest) return;
  if (!answer.built) {
    say("Search is not built yet, so there are no results to show.", "warning");
    return;
  }
  const hidden = answer.without_reason
    ? ` ${count(answer.without_reason, "result")} left out for having no paper or grant to show.` : "";
  if (!answer.results.length) {
    say(`No professors found for "${answer.query}".${hidden}`);
    return;
  }
  say(`${count(answer.results.length, "professor")} for "${answer.query}", best first.${hidden}`);
  tester.hidden = false;
  results.append(group("ol", "plain",
    ...answer.results.map((item, index) => resultCard(item, index + 1, answer.query))));
}

// The interest is in the address, so Back and Reload keep the results.
function searchFromAddress() {
  const query = (new URLSearchParams(location.search).get("q") ?? "").trim();
  input.value = query;
  if (query) search(query);
  else {
    latest += 1;
    results.replaceChildren();
    tester.hidden = true;
    say("");
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const query = input.value.trim();
  if (!query) return;
  history.pushState(null, "", `?${new URLSearchParams({ q: query })}`);
  search(query);
});
window.addEventListener("popstate", searchFromAddress);
searchFromAddress();
