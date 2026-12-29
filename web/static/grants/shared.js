// Pieces that more than one grant page uses.
import { element, link } from "/common.js";

// An element holding other elements and text. Text is added as plain text.
export function box(tag, className, ...children) {
  const node = element(tag, "", className);
  node.append(...children);
  return node;
}

// "2027-01-07" has no time zone. Noon keeps it on the same day everywhere.
export function showDate(value) {
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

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

export function sourceLine(source) {
  return box("p", "quiet", "Source: ", link(source.url, source.name),
    `, fetched ${showDate(source.fetched_at)}`);
}

// A card with what a person needs first: title, agency, deadline, amount.
export function grantCard(grant) {
  const title = element("a", grant.title);
  title.href = `/grants/detail.html?id=${grant.id}`;
  return box("article", "card",
    box("h2", "grant-title", title),
    box("p", "", `${grant.agency}. `, element("strong", deadlineText(grant.closes_on))),
    element("p", `Award size: ${amountText(grant.award_floor, grant.award_ceiling)}. `
      + eligibilityText(grant.public_university), "quiet"));
}

export function notice(text, kind = "") {
  const node = element("p", text, `card notice ${kind}`);
  if (kind === "error") node.setAttribute("role", "alert");
  return node;
}
