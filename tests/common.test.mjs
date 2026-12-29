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
