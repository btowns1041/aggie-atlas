// Pieces that more than one grant page uses.
import { el, showDate } from "/common.js";

export const deadlineText = (day) => (day ? `Closes ${showDate(day)}` : "No deadline listed");

export function amountText(floor, ceiling) {
  const dollars = (amount) => `$${amount.toLocaleString("en-US")}`;
  if (floor && ceiling) return `${dollars(floor)} to ${dollars(ceiling)}`;
  if (ceiling) return `Up to ${dollars(ceiling)}`;
  if (floor) return `At least ${dollars(floor)}`;
  return "Not listed";
}

const ELIGIBILITY = {
  listed: "Public universities are listed as eligible.",
  unrestricted: "Listed as unrestricted, but read the eligibility notes.",
  check: "Public universities are not named, so read the eligibility notes.",
};
export const eligibilityText = (kind) => ELIGIBILITY[kind];

// A card with what a person needs first: title, agency, deadline, amount.
export function grantCard(grant) {
  return el("article", { class: "card" },
    el("h2", { class: "grant-title" },
      el("a", { href: `/grants/detail.html?id=${grant.id}` }, grant.title)),
    el("p", {}, `${grant.agency}. `, el("strong", {}, deadlineText(grant.closes_on))),
    el("p", { class: "quiet" }, `Award size: ${amountText(grant.award_floor, grant.award_ceiling)}. `
      + eligibilityText(grant.public_university)));
}
