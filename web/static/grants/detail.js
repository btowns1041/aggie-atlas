import { el, getJson, link, notice, showDate, sourceLine } from "/common.js";
import { amountText, deadlineText, eligibilityText } from "/grants/shared.js";

const page = document.getElementById("grant");
const id = Number(new URLSearchParams(location.search).get("id"));
const MISSING = "Not listed. Check the official notice.";

function facts(pairs) {
  return el("dl", { class: "facts" },
    ...pairs.flatMap(([name, value]) => [el("dt", {}, name), el("dd", {}, value)]));
}

try {
  const grant = await getJson(`/api/grants/${Number.isInteger(id) ? id : 0}`);
  document.title = `${grant.title} | Aggie Atlas`;
  page.replaceChildren(
    el("h1", {}, grant.title),
    facts([
      ["Agency", grant.agency],
      ["Deadline", deadlineText(grant.closes_on)],
      ["Award size", amountText(grant.award_floor, grant.award_ceiling)],
      ["Opened", grant.opens_on ? showDate(grant.opens_on) : "Not listed"],
      ["Number", grant.opportunity_number],
    ]),
    el("p", {}, link(grant.source.url, "Official notice on Grants.gov")),
    el("p", { class: "quiet" }, grant.closes_on
      ? "Grants.gov lists a closing day but not an hour. Check the official notice for the exact time and time zone."
      : "Grants.gov lists no closing day. The official notice may explain when to apply, or may be out of date."),
    el("h2", {}, "Who can apply"),
    el("p", {}, eligibilityText(grant.public_university)),
    el("div", { class: "card grant-text" }, grant.eligibility || MISSING),
    el("h2", {}, "Description"),
    el("div", { class: "card grant-text" }, grant.description || MISSING),
    sourceLine(grant.source),
  );
} catch (error) {
  page.replaceChildren(el("h1", {}, "Grant not shown"), notice(error.message, "error"));
}
