import { el, getJSON, notice, outsideLink, showDate, sourceLine } from "/static/shared.js";
import { amountText, deadlineText, eligibilityText } from "/static/grants/common.js";

const box = document.getElementById("grant");

try {
  const grant = await getJSON(`/api/grants/${location.pathname.split("/").pop()}`);
  document.title = `${grant.title} | Aggie Atlas`;
  const fact = (name, value) => [el("dt", {}, name), el("dd", {}, value)];
  box.replaceChildren(
    el("h1", {}, grant.title),
    el("dl", { class: "facts" },
      fact("Agency", grant.agency),
      fact("Deadline", deadlineText(grant.closes_on)),
      fact("Award size", amountText(grant.award_floor, grant.award_ceiling)),
      fact("Opened", grant.opens_on ? showDate(grant.opens_on) : "Not listed"),
      fact("Number", grant.opportunity_number)),
    el("p", {}, outsideLink(grant.source.url, "Official notice on Grants.gov")),
    el("p", { class: "quiet" }, grant.closes_on
      ? "Grants.gov lists a closing day but not an hour. Check the official notice for the exact time and time zone."
      : "Grants.gov lists no closing day. The official notice may explain when to apply, or may be out of date."),
    el("h2", {}, "Who can apply"),
    el("p", {}, `${eligibilityText(grant.public_university)}.`),
    el("div", { class: "card grant-text" }, grant.eligibility || "Not listed. Check the official notice."),
    el("h2", {}, "Description"),
    el("div", { class: "card grant-text" }, grant.description || "Not listed. Check the official notice."),
    sourceLine(grant.source),
  );
} catch (error) {
  box.replaceChildren(el("h1", {}, "Grant not shown"), notice(error.message, "error"));
}
