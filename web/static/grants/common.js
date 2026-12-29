import { el, showDate } from "/static/shared.js";

export const deadlineText = (day) => (day ? `Closes ${showDate(day)}` : "No deadline listed");

export function amountText(floor, ceiling) {
  const dollars = (n) => `$${n.toLocaleString("en-US")}`;
  if (floor && ceiling) return `${dollars(floor)} to ${dollars(ceiling)}`;
  if (ceiling) return `Up to ${dollars(ceiling)}`;
  if (floor) return `At least ${dollars(floor)}`;
  return "Not listed";
}

const ELIGIBILITY = {
  listed: "Public universities are listed as eligible",
  unrestricted: "Listed as unrestricted, but read the eligibility notes",
  check: "Public universities are not named, so read the eligibility notes",
};
export const eligibilityText = (kind) => ELIGIBILITY[kind];

export function grantHeading(grant, level = "h2") {
  return [
    el(level, {}, el("a", { href: `/grants/${grant.id}` }, grant.title)),
    el("p", {}, `${grant.agency}. `, el("strong", {}, deadlineText(grant.closes_on))),
    el("p", { class: "quiet" },
      `Award size: ${amountText(grant.award_floor, grant.award_ceiling)}. `,
      `${eligibilityText(grant.public_university)}.`),
  ];
}
