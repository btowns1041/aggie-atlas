import { element, getJson, link } from "/common.js";
import { amountText, box, deadlineText, eligibilityText, notice, showDate, sourceLine }
  from "/grants/shared.js";

const page = document.getElementById("grant");
const id = Number(new URLSearchParams(location.search).get("id"));
const MISSING = "Not listed. Check the official notice.";

function facts(pairs) {
  return box("dl", "facts",
    ...pairs.flatMap(([name, value]) => [element("dt", name), element("dd", value)]));
}

try {
  const grant = await getJson(`/api/grants/${Number.isInteger(id) ? id : 0}`);
  document.title = `${grant.title} | Aggie Atlas`;
  page.replaceChildren(
    element("h1", grant.title),
    facts([
      ["Agency", grant.agency],
      ["Deadline", deadlineText(grant.closes_on)],
      ["Award size", amountText(grant.award_floor, grant.award_ceiling)],
      ["Opened", grant.opens_on ? showDate(grant.opens_on) : "Not listed"],
      ["Number", grant.opportunity_number],
    ]),
    box("p", "", link(grant.source.url, "Official notice on Grants.gov (opens in a new tab)")),
    element("p", grant.closes_on
      ? "Grants.gov lists a closing day but not an hour. Check the official notice for the exact time and time zone."
      : "Grants.gov lists no closing day. The official notice may explain when to apply, or may be out of date.",
    "quiet"),
    element("h2", "Who can apply"),
    element("p", eligibilityText(grant.public_university)),
    element("div", grant.eligibility || MISSING, "card grant-text"),
    element("h2", "Description"),
    element("div", grant.description || MISSING, "card grant-text"),
    sourceLine(grant.source),
  );
} catch (error) {
  const missing = error.status === 404 || error.message.includes("404");
  page.replaceChildren(element("h1", "Grant not shown"), notice(
    missing ? "This grant has closed, was withdrawn, or does not exist." : error.message, "error"));
}
