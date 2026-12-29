import { el, getJSON, notice, outsideLink, postJSON, showDate, sourceLine } from "/static/shared.js";
import { grantHeading } from "/static/grants/common.js";

const select = document.getElementById("researcher");
const results = document.getElementById("results");
let newest = 0;

function reason(item) {
  const kind = item.kind === "paper" ? "Paper" : "Past grant";
  return el("li", {}, `${kind}: `, outsideLink(item.source.url, item.title),
    el("span", { class: "quiet" }, ` (${item.source.name}, fetched ${showDate(item.source.fetched_at)})`));
}

function ratingButtons(researcherId, grant) {
  const status = el("span", { role: "status" });
  const buttons = [["good", "Good match"], ["bad", "Bad match"]].map(([rating, text]) =>
    el("button", { type: "button", class: "second", onclick: async () => {
      buttons.forEach((button) => { button.disabled = true; });
      try {
        await postJSON("/api/grants/ratings",
          { researcher_id: researcherId, opportunity_id: grant.id, rating });
        status.textContent = `Saved as ${rating}.`;
      } catch (error) {
        status.textContent = error.message;
        buttons.forEach((button) => { button.disabled = false; });
      }
    } }, text));
  return el("div", { class: "row", role: "group", "aria-label": `Rate ${grant.title}` }, ...buttons, status);
}

async function showMatches() {
  const mine = ++newest;
  const id = Number(select.value);
  if (!id) return results.replaceChildren();
  results.replaceChildren(notice("Loading matches."));
  let data;
  try {
    data = await getJSON(`/api/grants/matches?researcher_id=${id}`);
  } catch (error) {
    if (mine === newest) results.replaceChildren(notice(error.message, "error"));
    return;
  }
  if (mine !== newest) return;
  if (!data.built) {
    results.replaceChildren(notice("Matching is not built yet. "
      + `${data.open_grants} open grants are ready to be matched.`, "warning"));
    return;
  }
  const cards = data.matches.map((grant) => el("article", { class: "card" }, ...grantHeading(grant),
    el("h3", {}, "Why it may fit"), el("ul", {}, grant.reasons.map(reason)),
    sourceLine(grant.source), ratingButtons(id, grant)));
  if (!cards.length) cards.push(notice("No matches with a reason to show."));
  if (data.without_reason) {
    cards.push(notice(`${data.without_reason} matches are hidden because they came without a reason.`, "warning"));
  }
  results.replaceChildren(...cards);
}

select.addEventListener("change", showMatches);
try {
  const people = await getJSON("/api/grants/researchers");
  select.append(...people.map((p) => el("option", { value: p.id }, `${p.name} (${p.department})`)));
  if (!people.length) results.replaceChildren(notice("No professors are loaded yet."));
} catch (error) {
  results.replaceChildren(notice(error.message, "error"));
}
