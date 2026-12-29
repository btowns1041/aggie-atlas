// Tests for web/static/common.js. Started by tests/test_common_js.py.
// Node has no web page, so this small stand-in keeps only what common.js uses.
import assert from "node:assert/strict";
import test from "node:test";

class FakeNode {
  constructor(tag) {
    this.tag = tag;
    this.attributes = {};
    this.children = [];
  }
  append(...children) { this.children.push(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(name, action) { this.attributes[`on${name}`] = action; }
  set textContent(text) { this.children = text ? [text] : []; }
  get textContent() {
    return this.children.map((child) => child.textContent ?? String(child)).join("");
  }
}
globalThis.document = { createElement: (tag) => new FakeNode(tag) };

const common = await import("../web/static/common.js");

function answerWith(status, body) {
  globalThis.fetch = async () => new Response(body, { status });
}

test("an error carries the server's own explanation and its status", async () => {
  answerWith(409, JSON.stringify({ detail: "FAKE name is taken." }));
  await assert.rejects(common.getJson("/x"), { message: "FAKE name is taken.", status: 409 });
});

test("an error without an explanation in words gives the number", async () => {
  // FastAPI sends a list when an input has the wrong shape.
  for (const body of [JSON.stringify({ detail: [{ msg: "x" }] }), "Internal Server Error", "null"]) {
    answerWith(500, body);
    await assert.rejects(common.getJson("/x"),
      { message: "The server answered with error 500", status: 500 });
  }
});

test("a stopped app gives advice instead of the browser's words", async () => {
  globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
  await assert.rejects(common.getJson("/x"),
    { message: "Could not reach the app. Is it still running?" });
});

test("postJson sends JSON, which the server's check asks for", async () => {
  let sent;
  globalThis.fetch = async (url, options) => { sent = { url, ...options }; return new Response("{}"); };
  await common.postJson("/x", { name: "FAKE" });
  assert.equal(sent.method, "POST");
  assert.equal(sent.headers["Content-Type"], "application/json");
  assert.equal(sent.body, '{"name":"FAKE"}');
});

test("a plain date stays on its day in every time zone", () => {
  assert.equal(common.showDate("2027-01-07"), "Jan 7, 2027");
  assert.equal(common.showDate(null), "unknown date");
});

test("every outside link says it opens a new tab", () => {
  const node = common.link("https://example.com/FAKE", "FAKE page");
  assert.equal(node.target, "_blank");
  assert.equal(node.textContent, "FAKE page (opens in a new tab)");
});

test("an address that is not a normal web page becomes plain text", () => {
  for (const url of ["javascript:alert(1)", "data:text/html,x", "/local", null]) {
    const node = common.link(url, "FAKE");
    assert.equal(node.tag, "span");
    assert.equal(node.href, undefined);
    assert.equal(node.textContent, "FAKE");
  }
});

test("a source line names the source and the day it was fetched", () => {
  const line = common.sourceLine(
    { url: "https://example.com", name: "FAKE <b>list</b>", fetched_at: "2026-12-01T12:00:00Z" });
  assert.match(line.textContent,
    /^Source: FAKE <b>list<\/b> \(opens in a new tab\), fetched Dec [12], 2026$/);
});

test("only an error notice interrupts a screen reader", () => {
  assert.equal(common.notice("FAKE", "error").attributes.role, "alert");
  assert.equal(common.notice("FAKE").attributes.role, undefined);
});
