import assert from "node:assert/strict";
import test from "node:test";
import { fetchForJevBun } from "./bun-fetch.js";
import { ATTEMPT_TIMEOUT_MS, ERROR_BODY, SUCCESS_BODY, assertStalled, observe, withLoopback, within } from "./transport-loopback-fixture.mjs";

for (const status of [200, 429, 500]) {
  test(`actual adapter fetch preserves HTTP ${status} and body`, async () => {
    await withLoopback({ status }, async ({ url, headers, requests }) => {
      const response = await fetchForJevBun(url);
      assert.equal(await headers, status);
      assert.equal(response.status, status);
      assert.equal(await response.text(), status === 200 ? SUCCESS_BODY : ERROR_BODY);
      assert.equal(requests(), 1);
    });
  });
}

// Native control distinguishes a host fetch failure from the adapter path.
for (const [name, fetchBody] of [
  ["native control", async (url, init) => (await fetch(url, init)).arrayBuffer()],
  ["Bun adapter", (url, init) => fetchForJevBun(url, init)],
]) {
  test(`${name}: caller abort terminates a stalled real HTTP response body`, async () => {
    await withLoopback({ stall: true }, async ({ url, headers, peerClosed, requests }) => {
      const controller = new AbortController();
      const pending = observe(fetchBody(url, { signal: controller.signal }));
      try {
        assert.equal(await within(headers, "response headers"), 200);
        await assertStalled(pending, peerClosed);
        controller.abort();
        const result = await within(pending, "abort settlement");
        assert.ok(result.error, "a cancelled body must not resolve successfully");
        assert.equal(controller.signal.aborted, true);
        await within(peerClosed, "peer disconnect before cleanup");
        assert.equal(requests(), 1);
      } finally {
        controller.abort();
      }
    });
  });
}

test("Bun adapter: real deadline signal terminates stalled body", async () => {
  await withLoopback({ stall: true }, async ({ url, headers, peerClosed, requests }) => {
    const controller = new AbortController();
    const pending = observe(fetchForJevBun(url, { signal: controller.signal }));
    let timer;
    try {
      assert.equal(await within(headers, "response headers"), 200);
      await assertStalled(pending, peerClosed);
      // Start the deadline after observing real response headers, isolating body buffering.
      timer = setTimeout(() => controller.abort(), ATTEMPT_TIMEOUT_MS);
      const result = await within(pending, "deadline settlement");
      assert.ok(result.error, "deadline must reject rather than return a response");
      assert.equal(controller.signal.aborted, true);
      await within(peerClosed, "peer disconnect before cleanup");
      assert.equal(requests(), 1);
    } finally {
      clearTimeout(timer);
      controller.abort();
    }
  });
});
