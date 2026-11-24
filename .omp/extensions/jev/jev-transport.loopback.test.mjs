import assert from "node:assert/strict";
import test from "node:test";
import { TypeSafeClient, APIUserAbortError, APITimeoutError, APIError, noul } from "@typesafe-ai/sdk";
import { fetchForJevBun } from "./bun-fetch.js";
import { ATTEMPT_TIMEOUT_MS, SUCCESS_BODY, assertStalled, observe, withLoopback, within } from "./transport-loopback-fixture.mjs";

const isBun = typeof process.versions.bun === "string";
const request = { state: "synthetic loopback only", questions: { judgment: noul("Is this a test?") } };
const clientFor = (baseURL) => new TypeSafeClient({
  baseURL,
  apiKey: "offline-loopback-only-not-a-credential",
  defaultModel: "jev-loopback-only",
  logLevel: "off",
  ...(isBun ? { fetch: fetchForJevBun } : {}),
});
const boundedOptions = (signal) => ({ signal, timeout: ATTEMPT_TIMEOUT_MS, retry: { maxRetries: 0 } });

test("SDK selected transport returns the real loopback response in one attempt", async () => {
  await withLoopback({}, async ({ baseURL, requests }) => {
    const response = await clientFor(baseURL).systemOne(request, boundedOptions());
    assert.deepEqual(response, JSON.parse(SUCCESS_BODY));
    assert.equal(requests(), 1);
  });
});

for (const status of [429, 500]) {
  test(`SDK selected transport preserves typed HTTP ${status} with zero retries`, async () => {
    await withLoopback({ status }, async ({ baseURL, requests }) => {
      const result = await observe(clientFor(baseURL).systemOne(request, boundedOptions()));
      assert.ok(result.error instanceof APIError);
      assert.equal(result.error.status, status);
      assert.equal(requests(), 1);
    });
  });
}

test("SDK selected transport attempt timeout terminates stalled body without parent cancellation or retry", async () => {
  await withLoopback({ stall: true }, async ({ baseURL, headers, peerClosed, requests }) => {
    const parent = new AbortController();
    const pending = observe(clientFor(baseURL).systemOne(request, boundedOptions(parent.signal)));
    try {
      assert.equal(await within(headers, "response headers before SDK timeout"), 200);
      await assertStalled(pending, peerClosed);
      const result = await within(pending, "SDK timeout settlement");
      assert.ok(result.error instanceof APITimeoutError);
      assert.equal(result.error.timeoutMs, ATTEMPT_TIMEOUT_MS);
      assert.equal(parent.signal.aborted, false);
      await within(peerClosed, "peer disconnect before cleanup");
      assert.equal(requests(), 1);
    } finally {
      parent.abort();
    }
  });
});

test("SDK selected transport caller abort terminates stalled body without retry", async () => {
  await withLoopback({ stall: true }, async ({ baseURL, headers, peerClosed, requests }) => {
    const parent = new AbortController();
    // Keep default retry policy to verify that cancellation is not retried.
    const pending = observe(clientFor(baseURL).systemOne(request, { signal: parent.signal, timeout: 10000 }));
    try {
      assert.equal(await within(headers, "response headers before caller abort"), 200);
      await assertStalled(pending, peerClosed);
      parent.abort();
      const result = await within(pending, "SDK caller abort settlement");
      assert.ok(result.error instanceof APIUserAbortError);
      await within(peerClosed, "peer disconnect before cleanup");
      assert.equal(requests(), 1);
    } finally {
      parent.abort();
    }
  });
});
