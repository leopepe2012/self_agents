import assert from "node:assert/strict";
import { createServer } from "node:http";

export const ATTEMPT_TIMEOUT_MS = 3000;
export const SUCCESS_BODY = JSON.stringify({
  model: "jev-loopback-only",
  answers: { judgment: { type: "noul", noul: 0.4 } },
  usage: { input_tokens: null, output_tokens: null },
});
export const ERROR_BODY = JSON.stringify({ error: { message: "synthetic loopback failure" } });

export async function within(promise, label, ms = 8000) {
  let timer;
  try {
    return await Promise.race([
      promise,
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(`Loopback watchdog: ${label}`)), ms);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

export const observe = (promise) => Promise.resolve(promise).then(
  (value) => ({ value }),
  (error) => ({ error }),
);

// Let post-header buffering begin, then prove the request is still pending
// and the peer has not closed before triggering an abort/deadline.
export async function assertStalled(pending, peerClosed) {
  await new Promise((resolve) => setTimeout(resolve, 25));
  const state = await Promise.race([
    pending.then(() => "settled"),
    peerClosed.then(() => "disconnected"),
    new Promise((resolve) => setImmediate(() => resolve("pending"))),
  ]);
  assert.equal(state, "pending", "the real response body must still be stalled");
}

// Tests in each file run serially. This wrapper delegates to the real native
// fetch, observes receipt of headers and prohibits non-loopback destinations.
// It never substitutes a mock Response or stream.
export async function withLoopback({ status = 200, stall = false } = {}, run) {
  const originalFetch = globalThis.fetch;
  const originalNoProxy = process.env.NO_PROXY;
  const originalLowerNoProxy = process.env.no_proxy;
  const sockets = new Set();
  let requestCount = 0;
  let receivedHeaders;
  let disconnected;
  const headers = new Promise((resolve) => { receivedHeaders = resolve; });
  const peerClosed = new Promise((resolve) => { disconnected = resolve; });
  const body = status === 200 ? SUCCESS_BODY : ERROR_BODY;
  const server = createServer((req, res) => {
    requestCount += 1;
    req.resume();
    if (req.url !== "/v1/systemone") {
      res.writeHead(404).end();
      return;
    }
    res.on("close", () => {
      if (stall && !res.writableFinished) disconnected();
    });
    res.writeHead(status, { "content-type": "application/json", connection: "close" });
    if (stall) {
      res.flushHeaders();
      res.write(body.slice(0, 8));
      // No end(): the client must terminate this incomplete response.
    } else {
      res.end(body);
    }
  });
  server.on("connection", (socket) => {
    sockets.add(socket);
    socket.once("close", () => sockets.delete(socket));
  });

  try {
    await within(new Promise((resolve, reject) => {
      server.once("error", reject);
      server.listen(0, "127.0.0.1", resolve);
    }), "server listen");
    const address = server.address();
    assert.equal(address.address, "127.0.0.1");
    const baseURL = `http://127.0.0.1:${address.port}`;
    const url = `${baseURL}/v1/systemone`;
    // Local-only traffic, including environments configured with HTTP proxies.
    process.env.NO_PROXY = "127.0.0.1";
    process.env.no_proxy = "127.0.0.1";
    globalThis.fetch = async (input, init) => {
      const target = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      assert.equal(target, url, "only the ephemeral loopback endpoint is permitted");
      const response = await originalFetch(input, { ...init, redirect: "error" });
      receivedHeaders(response.status);
      return response;
    };
    await within(run({ baseURL, url, headers, peerClosed, requests: () => requestCount }), "scenario");
  } finally {
    globalThis.fetch = originalFetch;
    if (originalNoProxy === undefined) delete process.env.NO_PROXY;
    else process.env.NO_PROXY = originalNoProxy;
    if (originalLowerNoProxy === undefined) delete process.env.no_proxy;
    else process.env.no_proxy = originalLowerNoProxy;
    for (const socket of sockets) socket.destroy();
    if (server.listening) {
      await within(new Promise((resolve, reject) => {
        server.close((error) => error ? reject(error) : resolve());
      }), "server close", 3000);
    }
  }
}
