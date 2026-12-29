// The link graph: one record in the middle and everything linked to it.
//
// The picture and the list below it show the same links. The list is for
// keyboards, screen readers and small screens. Choosing a record puts it in the
// middle. Each one is a normal page address, so the Back button works.
import { element, getJson } from "/common.js";
import { graphAddress, group, pageLink, professorAddress, say, sourceLine } from "/research-parts.js";

const WIDTH = 760;
const HEIGHT = 520;
const LABELS_UP_TO = 12; // with more circles the names would overlap

function svg(tag, attributes, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

const shorten = (text, length = 24) => (text.length > length ? `${text.slice(0, length - 1)}…` : text);

function picture(centre, others) {
  const middle = { x: WIDTH / 2, y: HEIGHT / 2 };
  const lines = svg("g", {});
  const circles = svg("g", {});
  others.forEach((other, index) => {
    const angle = (2 * Math.PI * index) / others.length - Math.PI / 2;
    // With many circles, two rings leave more room between neighbours.
    const ring = others.length > 30 && index % 2 ? 0.72 : 1;
    const x = middle.x + 260 * ring * Math.cos(angle);
    const y = middle.y + 215 * ring * Math.sin(angle);
    lines.append(svg("line", { x1: middle.x, y1: middle.y, x2: x, y2: y }));
    // Skipped by the Tab key, because the list has the same links.
    const target = svg("a", { href: graphAddress(other.type, other.key), tabindex: "-1" },
      svg("title", {}, `${other.type_label}: ${other.title}`),
      svg("circle", { cx: x, cy: y, r: 11, class: other.type }));
    if (others.length <= LABELS_UP_TO) {
      target.append(svg("text", { x, y: y + 27, "text-anchor": "middle" }, shorten(other.title)));
    }
    circles.append(target);
  });
  circles.append(
    svg("circle", { cx: middle.x, cy: middle.y, r: 20, class: centre.type }),
    svg("text", { x: middle.x, y: middle.y + 38, "text-anchor": "middle" }, shorten(centre.title, 40)),
  );
  return svg("svg", { id: "picture", viewBox: `0 0 ${WIDTH} ${HEIGHT}`, "aria-hidden": "true" },
    lines, circles);
}

function key(nodes) {
  const labels = new Map(nodes.map((node) => [node.type, node.type_label]));
  return group("p", "row quiet", ...[...labels].map(([type, label]) =>
    group("span", "", element("span", "", `dot ${type}`), label)));
}

function linkList(count, data) {
  const byId = new Map(data.nodes.map((node) => [node.id, node]));
  const others = data.edges
    .filter((edge) => edge.type === count.link)
    .map((edge) => byId.get(edge.source === data.centre ? edge.target : edge.source));
  const amount = count.shown < count.total
    ? `showing ${count.shown} of ${count.total}` : String(count.total);
  return group("section", "",
    element("h2", `${count.type_label}: ${amount}`),
    group("ul", "reason", ...others.map((other) =>
      group("li", "", pageLink(graphAddress(other.type, other.key), other.title)))));
}

async function show() {
  const params = new URLSearchParams(location.search);
  const type = params.get("type") ?? "";
  const id = params.get("id") ?? "";
  if (!type || !/^\d+$/.test(id)) {
    say("This address has no record in it. Start from a search.", "error");
    return;
  }
  let data;
  try {
    data = await getJson(`/api/research/graph/${encodeURIComponent(type)}/${id}`);
  } catch (error) {
    say(error.status === 404 ? "There is no such record." : `Could not load this page. ${error.message}`,
      "error");
    return;
  }
  const centre = data.nodes.find((node) => node.id === data.centre);
  const others = data.nodes.filter((node) => node !== centre);
  document.title = `Links: ${centre.title} | Aggie Atlas`;
  document.getElementById("name").textContent = centre.title;
  const cut = data.counts.filter((count) => count.shown < count.total)
    .map((count) => `${count.shown} of ${count.total} (${count.type_label})`);
  say(cut.length ? `Too many links to show all: ${cut.join(", ")}.` : "", cut.length ? "warning" : "");

  const content = document.getElementById("content");
  content.append(element("p", centre.type_label));
  if (data.source) content.append(sourceLine(data.source));
  if (centre.type === "Researcher") {
    content.append(group("p", "", pageLink(professorAddress(centre.key), "Professor page")));
  }
  if (!others.length) {
    content.append(element("p", "Nothing is linked to this yet."));
    return;
  }
  content.append(picture(centre, others), key(data.nodes), ...data.counts.map((count) => linkList(count, data)));
}

show();
