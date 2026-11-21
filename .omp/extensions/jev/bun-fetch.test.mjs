import assert from "node:assert/strict";
import test from "node:test";
import { fetchForJevBun } from "./bun-fetch.js";

test("re-streams a successful response with equivalent status/body", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response('{"ok":true}', {
      status: 200, headers: { "content-type": "application/json" },
    });
    const response = await fetchForJevBun("https://example.invalid");
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("content-type"), "application/json");
    assert.equal(await response.text(), '{"ok":true}');
  } finally { globalThis.fetch = original; }
});
test("preserves error response status and body", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response("rate limited", { status: 429 });
    const response = await fetchForJevBun("https://example.invalid");
    assert.equal(response.status, 429);
    assert.equal(await response.text(), "rate limited");
  } finally { globalThis.fetch = original; }
});
test("rejects response with oversized content-length", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response("x", {
      headers: { "content-length": "9000000" },
    });
    await assert.rejects(() => fetchForJevBun("https://example.invalid"), /size limit/);
  } finally { globalThis.fetch = original; }
});
