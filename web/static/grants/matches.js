import { el, getJson, notice, ratingButtons, sourceLine } from "/common.js";
import { grantCard } from "/grants/shared.js";

const select = document.getElementById("researcher");
const results = document.getElementById("results");
let newest = 0;

function reason({ kind, title, source }) {
  return el("li", {}, kind === "paper" ? "Paper: " : "Past grant: ", el("strong", {}, title),
    sourceLine(source));
}

function matchCard(grant) {
  const card = grantCard(grant);
  card.append(
    el("h3", {}, "Why it may fit"),
    el("ul", {}, ...grant.reasons.map(reason)),
    sourceLine(grant.source),
    ratingButtons({ testerType: "professor", query: "grant match",
      resultType: "Opportunity", resultId: grant.id }),
  );
  return card;
}

async function showMatches() {
  const mine = ++newest;
  if (!select.value) return results.replaceChildren();
  results.replaceChildren(notice("Loading matches."));
  let data;
  try {
    data = await getJson(`/api/grants/matches?researcher_id=${select.value}`);
  } catch (error) {
    if (mine === newest) results.replaceChildren(notice(error.message, "error"));
    return;
  }
  if (mine !== newest) return;
  if (!data.built) {
    results.replaceChildren(notice(`Matching is not built yet. ${data.open_grants} open grants `
      + "are ready to be matched.", "warning"));
    return;
  }
  const cards = data.matches.map(matchCard);
  if (!cards.length) cards.push(notice("No matches with a reason to show."));
  if (data.without_reason) {
    cards.push(notice(`Hidden because they came without a reason: ${data.without_reason}.`, "warning"));
  }
  results.replaceChildren(...cards);
}

select.addEventListener("change", showMatches);
try {
  const people = await getJson("/api/grants/researchers");
  for (const person of people) {
    select.append(el("option", { value: person.id }, `${person.name} (${person.department})`));
  }
  if (!people.length) results.replaceChildren(notice("No professors are loaded yet."));
} catch (error) {
  results.replaceChildren(notice(error.message, "error"));
}
