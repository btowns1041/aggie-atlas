// Review one professor's suggested matches and loaded papers.
//
// Matches and papers are both "items": a card with buttons, and a key for each
// button. The rules are on the server, so after every saved choice the page loads
// the professor again instead of guessing what changed.
import { el, getJson, notice, postJson, sourceLine } from "/common.js";

const select = document.getElementById("researcher");
const status = document.getElementById("status");
const content = document.getElementById("content");
const RECORD_TYPES = { openalex: "Author record from OpenAlex", nsf: "Award from NSF" };
const DECISIONS = { confirmed: "confirmed", rejected: "rejected", suggested: "not decided" };
const NOT_LINKED = {
  wrong: "It is not on this professor. Correct brings it back.",
  correct: "It is not on this professor, because no confirmed record lists it.",
};

let newest = 0; // Ignore an answer that arrives after a newer question.
let saving = false; // One choice at a time, so a double press cannot save twice.
let items = [];
const notes = new Map(); // Typed but not saved, so loading again does not lose them.

const amount = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;

const countDone = (list) => list.filter((item) => item.done).length;

// The choice in the list of professors, with progress: "matches 1 of 3, papers 12 of 38"
function showProgress(option, name, department, matches, papers) {
  option.textContent = `${name} (${department}): matches ${matches}, papers ${papers}`;
}

function matchItem(match) {
  const links = `${amount(match.papers_to_remove, "paper")} and ${amount(match.grants_to_remove, "grant")}`;
  const decided = match.status !== "suggested";
  return {
    key: `match-${match.id}`,
    // Folded away until somebody decides. Its own kind, so "next" never goes into it.
    kind: match.other_name && !decided ? "other" : "match",
    name: `Match ${match.id}`,
    done: decided,
    title: match.outside_name,
    source: match.source,
    details: [
      el("p", {}, `${RECORD_TYPES[match.system] ?? match.system}. ${match.automatic ? "Decision" : "Your decision"}: `,
        el("strong", {}, match.automatic ? "accepted automatically" : DECISIONS[match.status]),
        match.automatic ? ". Nobody has looked at it. Confirm it if it is right." : ""),
      el("ul", { class: "evidence" }, match.evidence.map((line) => el("li", {}, line.trim()))),
      sourceLine(match.source),
      el("p", { class: "quiet" }, match.status === "confirmed"
        ? `Reject or Undo removes ${links} from this professor. `
          + "A paper stays if another confirmed record lists it."
        : "This record gives this professor no papers or grants now."),
    ],
    choices: [
      { key: "c", text: "Confirm", body: { status: "confirmed" } },
      { key: "r", text: "Reject", body: { status: "rejected" } },
      ...(decided ? [{ key: "u", text: "Undo", body: { status: "suggested" }, stay: true }] : []),
    ],
    save: (choice) => postJson(`/api/review/matches/${match.id}`, choice.body),
    saved: (choice, answer) => {
      const text = `Match ${match.id} is now ${DECISIONS[choice.body.status]}.`;
      return choice.body.status === "confirmed" ? text : `${text} Removed `
        + `${amount(answer.papers_removed, "paper")} and ${amount(answer.grants_removed, "grant")}.`;
    },
  };
}

function paperItem(paper, researcherId) {
  const noteId = `note-${paper.id}`;
  const note = el("input", { id: noteId, class: "note", type: "text", maxlength: "1000", autocomplete: "off",
    oninput: () => notes.set(paper.id, note.value) });
  note.value = notes.get(paper.id) ?? paper.note ?? "";
  return {
    key: `paper-${paper.id}`,
    kind: "paper",
    name: `Paper ${paper.id}`,
    done: paper.verdict !== null,
    title: paper.title,
    source: paper.source,
    note,
    details: [
      el("p", {}, `${paper.year ?? "Year unknown"}. Your check: `,
        el("strong", {}, paper.verdict ?? "not checked")),
      paper.linked
        ? el("ul", { class: "evidence" },
          el("li", {}, `Name on the paper: ${paper.name_on_paper ?? "not given"}`),
          el("li", {}, `School on the paper: ${paper.school_on_paper ?? "not given"}`))
        : el("p", {}, NOT_LINKED[paper.verdict]),
      el("p", {}, `Topics: ${paper.topics.join(", ") || "not given"}`),
      sourceLine(paper.source),
      el("p", {}, el("label", { for: noteId }, "Note (optional)"), note),
    ],
    choices: [
      { key: "c", text: "Correct", body: { verdict: "correct" } },
      { key: "w", text: "Wrong", body: { verdict: "wrong" } },
    ],
    save: async (choice) => {
      const answer = await postJson(`/api/review/researchers/${researcherId}/papers/${paper.id}`,
        { ...choice.body, note: note.value });
      notes.delete(paper.id);
      return answer;
    },
    saved: (choice, answer) => `Paper ${paper.id} is marked ${choice.body.verdict}.`
      + (answer.linked ? "" : ` ${NOT_LINKED[choice.body.verdict]}`),
  };
}

function card(item) {
  item.node = el("li", { class: "card", id: item.key, tabindex: "-1", "aria-labelledby": `${item.key}-title` },
    el("h3", { id: `${item.key}-title` }, `${item.name}: ${item.title}`),
    item.details,
    el("div", { class: "row" }, item.choices.map((choice) =>
      el("button", { type: "button", onclick: () => choose(item, choice) }, choice.text))));
  item.node.addEventListener("keydown", (event) => press(event, item));
  return item.node;
}

// Select a card and bring its top into view.
function goTo(item) {
  if (!item) return;
  item.node.focus({ preventScroll: true });
  item.node.scrollIntoView({ block: "start" });
}

function press(event, item) {
  if (event.target === item.note) {
    if (event.key === "Escape") goTo(item);
    return;
  }
  // event.repeat: holding a key down must not decide one item after another.
  if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return;
  const key = event.key.toLowerCase();
  const choice = item.choices.find((one) => one.key === key);
  const position = items.indexOf(item);
  if (choice) choose(item, choice);
  else if (key === "j") goTo(items[position + 1]);
  else if (key === "k") goTo(items[position - 1]);
  else if (key === "o") item.node.querySelector("a[target]")?.click();
  else if (key === "n" && item.note) item.note.focus();
  else return;
  event.preventDefault();
}

async function choose(item, choice) {
  if (saving) return;
  saving = true;
  const professor = select.value;
  say("Saving..."); // This can take a while: a choice waits for a running load.
  try {
    let answer;
    try {
      answer = await item.save(choice);
    } catch (error) {
      // 409 is the server refusing, in words that already say nothing was changed.
      say(error.status === 409 ? error.message : `Not saved. ${error.message}`, "error");
      return;
    }
    // The professor may have been changed while this was being saved.
    if (professor !== select.value) return;
    const position = items.indexOf(item);
    const shown = await load();
    const left = items.some((one) => one.kind === item.kind && !one.done);
    say(item.saved(choice, answer) + (shown && !left ? " That was the last one in this list." : ""));
    if (!shown) return;
    const here = items.find((one) => one.key === item.key);
    // Never go on from matches to papers by itself: "c" means something else there.
    const open = (one) => one.kind === item.kind && !one.done;
    const next = items.slice(position + 1).find(open) ?? items.find(open);
    const selected = choice.stay ? here : next;
    if (selected) goTo(selected);
    else status.focus(); // This list is finished.
  } finally {
    saving = false;
  }
}

function say(text, kind = "") {
  status.textContent = text;
  status.className = kind ? `notice ${kind}` : "";
}

function section(title, list, word, empty) {
  const done = countDone(list);
  const jump = el("button", { type: "button", onclick: () => goTo(list.find((item) => !item.done)) },
    `Go to the first one not ${word}`);
  return el("section", {},
    el("h2", {}, `${title}: ${done} of ${list.length} ${word}`),
    list.length ? "" : el("p", {}, empty),
    done < list.length ? jump : "",
    el("ul", { class: "plain" }, list.map(card)));
}

function otherNames(list) {
  if (!list.length) return "";
  return el("details", {},
    el("summary", {}, `${amount(list.length, "record")} with a different name, probably not this professor`),
    el("p", {}, "You can skip these. Open the list if a paper is missing, because a name can be misspelled."),
    el("ul", { class: "plain" }, list.map(card)));
}

function loadHelp(commands) {
  if (!commands.length) return "";
  return el("section", { class: "card" },
    el("h2", {}, "Load what the confirmed records hold"),
    el("p", {}, "Run this in Terminal, in the project folder, then reload this page. "
      + "It uses the internet, and OpenAlex gives only a small free amount each day."),
    commands.map(({ records, command }) => [
      el("p", {}, `To load ${records}:`), el("code", { class: "command" }, command)]).flat());
}

// Returns true when the professor's records are on the page.
async function load() {
  const mine = ++newest;
  const id = select.value;
  if (!id) {
    items = [];
    content.replaceChildren();
    return false;
  }
  let data;
  try {
    data = await getJson(`/api/review/researchers/${id}`);
  } catch (error) {
    if (mine === newest) {
      items = [];
      content.replaceChildren(notice(`Could not load this professor. ${error.message}`, "error"));
    }
    return false;
  }
  if (mine !== newest) return false;
  const found = data.matches.map(matchItem);
  const papers = data.papers.map((paper) => paperItem(paper, id));
  items = [...found, ...papers];
  showProgress(select.selectedOptions[0], data.researcher.name, data.researcher.department,
    `${countDone(found)} of ${found.length}`, `${countDone(papers)} of ${papers.length}`);
  content.replaceChildren(
    section("Matches", found.filter((item) => item.kind === "match"), "decided",
      "No suggested matches for this professor yet."),
    otherNames(found.filter((item) => item.kind === "other")),
    loadHelp(data.load),
    section("Papers", papers, "checked", "No papers are loaded for this professor yet."),
  );
  return true;
}

function showProfessor() {
  say("");
  notes.clear();
  load();
}

select.addEventListener("change", () => {
  history.pushState(null, "", select.value ? `?id=${select.value}` : location.pathname);
  showProfessor();
});

function readAddress() {
  select.value = new URLSearchParams(location.search).get("id") ?? "";
  if (select.selectedIndex < 0) select.value = "";
  showProfessor();
}
window.addEventListener("popstate", readAddress);

try {
  const people = await getJson("/api/review/researchers");
  for (const person of people) {
    const option = el("option", { value: person.researcher_id });
    showProgress(option, person.researcher, person.department,
      `${person.matches_decided} of ${person.matches_total}`,
      `${person.papers_checked} of ${person.papers_total}`);
    select.append(option);
  }
  if (people.length) readAddress();
  else say("No professors are loaded yet.");
} catch (error) {
  say(error.message, "error");
}
