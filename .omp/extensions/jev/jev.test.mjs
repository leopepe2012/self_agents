import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { pathToFileURL } from "node:url";
import { fetchForJevBun } from "./bun-fetch.js";

const requireFromExtension = createRequire(new URL("./index.ts", import.meta.url));
const ts = requireFromExtension("typescript");
const z = requireFromExtension("@oh-my-pi/omptype/zod");
const sdk = requireFromExtension("@typesafe-ai/sdk");
const sdkVersion = JSON.parse(await readFile(
  new URL("../package.json", pathToFileURL(requireFromExtension.resolve("@typesafe-ai/sdk"))),
  "utf8",
)).version;

const SINGLE_PARAMS = {
  state: JSON.stringify({ objective: "offline test" }),
  type: "choice",
  instructions: "Should the approved offline check continue?",
  criteria: JSON.stringify({ proceed: null, additional_exploration_useful: null, abstain: null }),
};

function successResponse(answerId = "judgment") {
  return new Response(JSON.stringify({
    model: "jev-offline-test",
    answers: {
      [answerId]: {
        type: "choice",
        choice: "proceed",
        probabilities: { proceed: 0.5, additional_exploration_useful: 0.3, abstain: 0.2 },
        confidence: 0.6,
      },
    },
    usage: null,
  }), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

function errorResponse(status) {
  return new Response(JSON.stringify({ error: { message: "synthetic offline transport response" } }), {
    status,
    headers: { "content-type": "application/json" },
  });
}

async function registerJevTools() {
  const source = await readFile(new URL("./index.ts", import.meta.url), "utf8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  });
  const module = { exports: {} };
  new Function("require", "module", "exports", compiled.outputText)(
    requireFromExtension,
    module,
    module.exports,
  );

  const tools = new Map();
  const warnings = [];
  module.exports.default({
    zod: z,
    registerTool(tool) {
      tools.set(tool.name, tool);
    },
    logger: {
      warn(...details) {
        warnings.push(details);
      },
    },
  });
  return { tools, warnings };
}

async function withOfflineEnvironment(fetchImplementation, run) {
  const originalFetch = globalThis.fetch;
  const originalKey = process.env.TYPESAFE_API_KEY;
  globalThis.fetch = fetchImplementation;
  process.env.TYPESAFE_API_KEY = "offline-test-only-not-a-credential";
  try {
    return await run();
  } finally {
    globalThis.fetch = originalFetch;
    if (originalKey === undefined) delete process.env.TYPESAFE_API_KEY;
    else process.env.TYPESAFE_API_KEY = originalKey;
  }
}

async function withManualTimers(run) {
  const nativeSetTimeout = globalThis.setTimeout;
  const nativeClearTimeout = globalThis.clearTimeout;
  const timers = [];
  globalThis.setTimeout = (callback, delay = 0, ...args) => {
    const timer = { callback, delay, args, cleared: false, fired: false };
    timers.push(timer);
    return timer;
  };
  globalThis.clearTimeout = (timer) => {
    if (timer) timer.cleared = true;
  };
  try {
    return await run(timers);
  } finally {
    globalThis.setTimeout = nativeSetTimeout;
    globalThis.clearTimeout = nativeClearTimeout;
  }
}

async function settleWithManualBackoffs(promise, timers) {
  let settled = false;
  const observed = Promise.resolve(promise).then(
    (value) => {
      settled = true;
      return { value };
    },
    (error) => {
      settled = true;
      return { error };
    },
  );
  for (let turn = 0; turn < 50 && !settled; turn += 1) {
    await new Promise((resolve) => setImmediate(resolve));
    const timer = timers.find((candidate) =>
      !candidate.cleared && !candidate.fired && candidate.delay < 10_000,
    );
    if (timer) {
      timer.fired = true;
      timer.callback(...timer.args);
    }
  }
  assert.equal(settled, true, "manual SDK timer advancement should settle the offline request");
  return observed;
}

function execute(tool, params = SINGLE_PARAMS, signal = new AbortController().signal, ctx = {}) {
  return tool.execute("offline-call", params, signal, () => {}, ctx);
}

function sdkRequest(client, options) {
  return client.systemOne({
    state: { objective: "offline SDK transport test" },
    questions: {
      judgment: sdk.choice("Should the offline transport continue?", {
        proceed: null,
        additional_exploration_useful: null,
        abstain: null,
      }),
    },
  }, options);
}

test("jev_judge rejects invalid timeout budgets before the SDK transport", async () => {
  let calls = 0;
  await withOfflineEnvironment(async () => {
    calls += 1;
    return successResponse();
  }, async () => {
    const { tools } = await registerJevTools();
    const tool = tools.get("jev_judge");
    const invalidBudgets = [0, -1, 1.5, 10_001, "3000", null];
    const results = [];
    for (const request_timeout_ms of invalidBudgets) {
      results.push(await execute(tool, { ...SINGLE_PARAMS, request_timeout_ms }));
    }
    assert.deepEqual(
      {
        transportCalls: calls,
        rejected: results.map((result) => result.isError === true),
      },
      {
        transportCalls: 0,
        rejected: invalidBudgets.map(() => true),
      },
    );
  });
});

// Model a fetch body that honors its request signal. An arbitrary abort-unaware
// stream can still stall the pre-SDK Bun buffer; real transport qualification
// remains separate (FIX-01b).
async function runDelayedBodyCall() {
  const requests = [];
  let bodyTerminated = false;
  let releaseBody = () => {};
  let observed;
  await withOfflineEnvironment(async (_url, init) => {
    requests.push(init);
    if (requests.length > 1) return errorResponse(401);
    const signal = init.signal;
    assert.ok(signal instanceof AbortSignal);
    let abortBody;
    const finishBody = () => {
      if (bodyTerminated) return false;
      bodyTerminated = true;
      signal.removeEventListener("abort", abortBody);
      return true;
    };
    return new Response(new ReadableStream({
      start(controller) {
        abortBody = () => {
          if (finishBody()) controller.error(signal.reason);
        };
        releaseBody = () => {
          if (finishBody()) controller.close();
        };
        if (signal.aborted) abortBody();
        else signal.addEventListener("abort", abortBody, { once: true });
      },
      cancel() {
        finishBody();
      },
    }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }, async () => withManualTimers(async (timers) => {
    const { tools } = await registerJevTools();
    const controller = new AbortController();
    const pending = execute(tools.get("jev_judge"), {
      ...SINGLE_PARAMS,
      request_timeout_ms: 3000,
    }, controller.signal);
    try {
      for (let turn = 0; turn < 50 && requests.length === 0; turn += 1) {
        await new Promise((resolve) => setImmediate(resolve));
      }
      assert.equal(requests.length, 1, "the first request should reach the delayed-body fixture");
      await new Promise((resolve) => setImmediate(resolve));
      const timeout = timers.find((candidate) =>
        !candidate.cleared && !candidate.fired && [3000, 10_000].includes(candidate.delay),
      );
      assert.ok(timeout, "the installed SDK should schedule a per-attempt timeout");
      timeout.fired = true;
      timeout.callback(...timeout.args);
      const { value: result } = await settleWithManualBackoffs(pending, timers);
      observed = {
        requestCount: requests.length,
        bodyTerminated,
        transportAborted: requests[0].signal.aborted,
        result,
        timeoutDelay: timeout.delay,
      };
    } finally {
      // Cleanup after taking the observation must not satisfy its assertions.
      controller.abort(new Error("offline delayed-body fixture cleanup"));
      releaseBody();
      await settleWithManualBackoffs(pending, timers);
    }
  }));
  return observed;
}

test("jev_judge makes one request for a delayed response body under a 3000ms budget", async () => {
  const observed = await runDelayedBodyCall();
  assert.equal(observed.requestCount, 1);
});

test("jev_judge aborts and terminates a timed-out delayed response body", async () => {
  const observed = await runDelayedBodyCall();
  assert.equal(observed.transportAborted, true);
  assert.equal(observed.bodyTerminated, true);
});

test("jev_judge returns an error envelope for a timed-out delayed response body", async () => {
  const observed = await runDelayedBodyCall();
  assert.equal(observed.result.isError, true);
  assert.equal(observed.result.details.ok, false);
});

test("jev_judge applies the requested 3000ms budget to the SDK attempt timeout", async () => {
  const observed = await runDelayedBodyCall();
  assert.equal(observed.timeoutDelay, 3000);
});

for (const status of [429, 500]) {
  test(`jev_judge makes exactly one request and returns an error envelope for HTTP ${status} under a 3000ms budget`, async () => {
    let calls = 0;
    await withOfflineEnvironment(async () => {
      calls += 1;
      return errorResponse(status);
    }, async () => withManualTimers(async (timers) => {
      const { tools } = await registerJevTools();
      const pending = execute(tools.get("jev_judge"), {
        ...SINGLE_PARAMS,
        request_timeout_ms: 3000,
      });
      const { value: result } = await settleWithManualBackoffs(pending, timers);
      assert.equal(calls, 1);
      assert.equal(result.isError, true);
      assert.equal(result.details.ok, false);
    }));
  });
}

async function runSdkHttpError(status, useExtensionTransport) {
  const requests = [];
  return withOfflineEnvironment(async (_url, init) => {
    requests.push(init);
    return errorResponse(status);
  }, async () => withManualTimers(async (timers) => {
    // Match the production client's runtime-dependent fetch selection, while
    // retaining a separate raw SDK diagnostic that deliberately bypasses it.
    const client = new sdk.TypeSafeClient({
      apiKey: "offline-test-only-not-a-credential",
      logLevel: "off",
      fetch: useExtensionTransport && typeof process.versions.bun === "string"
        ? fetchForJevBun
        : globalThis.fetch,
    });
    const pending = sdkRequest(client, { retry: { maxRetries: 0 } })
      .then((value) => ({ value }), (error) => ({ error }));
    const { value: result } = await settleWithManualBackoffs(pending, timers);
    return { error: result.error, requestCount: requests.length };
  }));
}

function assertTypedHttpError(error, status) {
  const expectedType = status === 429 ? sdk.RateLimitError : sdk.InternalServerError;
  assert.ok(error instanceof expectedType, `expected typed SDK HTTP ${status} error`);
  assert.equal(error.status, status);
}

for (const status of [429, 500]) {
  test(`supporting: extension transport preserves HTTP ${status} and exactly one SDK request with maxRetries=0`, async () => {
    const result = await runSdkHttpError(status, true);
    assert.equal(result.requestCount, 1);
    assertTypedHttpError(result.error, status);
  });

  test(`diagnostic: raw SDK HTTP ${status} behavior without the Bun workaround`, async (t) => {
    const result = await runSdkHttpError(status, false);
    assert.equal(result.requestCount, 1);
    if (sdkVersion === "0.7.0" && process.versions.bun === "1.4.1" && result.error instanceof TypeError) {
      // EF-009/010: the raw SDK consumes the Bun response before parsing
      // the HTTP error. This exact known issue is not accepted above.
      assert.ok(result.error instanceof TypeError);
      assert.equal(result.error.message, "Body already used");
      assert.equal(result.error.status ?? null, null);
      t.diagnostic?.("Known raw SDK/Bun body-consumption diagnostic observed");
    } else {
      assertTypedHttpError(result.error, status);
      t.diagnostic?.("Raw SDK returned typed HTTP error on this host");
    }
  });
}

test("jev_judge preserves legacy single and batch retry behavior", async () => {
  const requests = [];
  const responses = [429, 200, 429, 200];
  await withOfflineEnvironment(async (url, init) => {
    requests.push({ url, init });
    const status = responses.shift();
    return status === 200 ? successResponse(requests.length === 4 ? "decision" : "judgment") : errorResponse(status);
  }, async () => withManualTimers(async (timers) => {
    const { tools } = await registerJevTools();
    const single = tools.get("jev_judge");
    const batch = tools.get("jev_judge_batch");
    assert.ok(single);
    assert.ok(batch);

    const singleResult = await settleWithManualBackoffs(execute(single), timers);
    const batchResult = await settleWithManualBackoffs(execute(batch, {
      state: SINGLE_PARAMS.state,
      questions: {
        decision: {
          type: "choice",
          instructions: SINGLE_PARAMS.instructions,
          criteria: SINGLE_PARAMS.criteria,
        },
      },
    }), timers);

    assert.equal(singleResult.value.details.ok, true);
    assert.equal(batchResult.value.details.ok, true);
    assert.equal(requests.length, 4);
    assert.ok(requests.every((request) => request.url.endsWith("/v1/systemone")));
    assert.ok(requests.every((request) => request.init.signal instanceof AbortSignal));
  }));
});

test("jev_judge preserves its error envelope for authentication failure", async () => {
  let calls = 0;
  await withOfflineEnvironment(async () => {
    calls += 1;
    return errorResponse(401);
  }, async () => {
    const { tools } = await registerJevTools();
    const result = await execute(tools.get("jev_judge"));
    assert.equal(calls, 1);
    assert.equal(result.isError, true);
    assert.equal(result.details.ok, false);
    assert.equal(typeof result.details.error, "string");
  });
});

test("registered jev_judge propagates caller cancellation through the SDK transport", async () => {
  let calls = 0;
  let transportSignal;
  let ready;
  const started = new Promise((resolve) => { ready = resolve; });
  await withOfflineEnvironment(async (_url, init) => {
    calls += 1;
    transportSignal = init.signal;
    ready();
    return new Promise((_resolve, reject) => {
      const abort = () => reject(init.signal.reason);
      if (init.signal.aborted) abort();
      else init.signal.addEventListener("abort", abort, { once: true });
    });
  }, async () => {
    const { tools } = await registerJevTools();
    const controller = new AbortController();
    const pending = execute(tools.get("jev_judge"), SINGLE_PARAMS, controller.signal);
    await started;
    controller.abort(new Error("synthetic caller cancellation"));
    const result = await pending;
    assert.equal(calls, 1);
    assert.equal(transportSignal.aborted, true);
    assert.equal(result.isError, true);
    assert.equal(result.details.ok, false);
  });
});

test("installed SDK timeout aborts a pending response-header fetch", async () => {
  const requests = [];
  await withManualTimers(async (timers) => {
    const client = new sdk.TypeSafeClient({
      apiKey: "offline-test-only-not-a-credential",
      logLevel: "off",
      fetch(_url, init) {
        requests.push(init);
        return new Promise((_resolve, reject) => {
          const abort = () => reject(init.signal.reason);
          if (init.signal.aborted) abort();
          else init.signal.addEventListener("abort", abort, { once: true });
        });
      },
    });
    const pending = sdkRequest(client, { timeout: 37, retry: { maxRetries: 0 } })
      .then((value) => ({ value }), (error) => ({ error }));
    await new Promise((resolve) => setImmediate(resolve));
    const timeout = timers.find((candidate) => candidate.delay === 37);
    assert.ok(timeout);
    timeout.fired = true;
    timeout.callback(...timeout.args);
    const { value: result } = await settleWithManualBackoffs(pending, timers);
    assert.ok(result.error instanceof sdk.APITimeoutError);
    assert.equal(requests.length, 1);
    assert.equal(requests[0].signal.aborted, true);
  });
});

test("installed SDK timeout covers response-body buffering", async () => {
  let bodyCancelled = false;
  let transportSignal;
  await withManualTimers(async (timers) => {
    const client = new sdk.TypeSafeClient({
      apiKey: "offline-test-only-not-a-credential",
      logLevel: "off",
      fetch(_url, init) {
        transportSignal = init.signal;
        return Promise.resolve(new Response(new ReadableStream({
          cancel() {
            bodyCancelled = true;
          },
        }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }));
      },
    });
    const pending = sdkRequest(client, { timeout: 41, retry: { maxRetries: 0 } })
      .then((value) => ({ value }), (error) => ({ error }));
    await new Promise((resolve) => setImmediate(resolve));
    const timeout = timers.find((candidate) => candidate.delay === 41);
    assert.ok(timeout);
    timeout.fired = true;
    timeout.callback(...timeout.args);
    const { value: result } = await settleWithManualBackoffs(pending, timers);
    assert.ok(result.error instanceof sdk.APITimeoutError);
    assert.equal(transportSignal.aborted, true);
    assert.equal(bodyCancelled, true);
  });
});

function legacyResponse(judgment) {
  return new Response(JSON.stringify({ model: "jev-offline-test", answers: { judgment }, usage: null }), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

test("jev_judge preserves legacy choice, noul, and score question construction", async () => {
  const bodies = [];
  const judgments = [
    { type: "choice", choice: "pass", probabilities: { pass: 0.7, fail: 0.3 }, confidence: 0.7 },
    { type: "noul", noul: 0.4 },
    { type: "score", score: 0.4, confidence: 0.6, legend: { "0": "low", "1": "high" }, probabilities: { "0": 0.6, "1": 0.4 } },
  ];
  const cases = [
    { type: "choice", criteria: JSON.stringify({ pass: null, fail: null }), expected: { pass: null, fail: null } },
    { type: "noul", criteria: JSON.stringify({ true: "yes", false: "no" }), expected: { true: "yes", false: "no" } },
    { type: "score", criteria: JSON.stringify(["low", "high"]), expected: ["low", "high"] },
  ];
  await withOfflineEnvironment(async (_url, init) => {
    bodies.push(JSON.parse(init.body));
    return legacyResponse(judgments[bodies.length - 1]);
  }, async () => {
    const { tools } = await registerJevTools();
    const single = tools.get("jev_judge");
    for (const [index, item] of cases.entries()) {
      const result = await execute(single, {
        state: JSON.stringify({ objective: "legacy" }),
        type: item.type,
        instructions: `legacy ${item.type}`,
        criteria: item.criteria,
      });
      assert.equal(result.details.ok, true);
      assert.deepEqual(result.details.judgment, judgments[index]);
    }
  });
  assert.deepEqual(
    bodies.map((body) => ({ state: body.state, questionIds: Object.keys(body.questions), question: body.questions.judgment })),
    cases.map((item) => ({
      state: { objective: "legacy" },
      questionIds: ["judgment"],
      question: { type: item.type, instructions: `legacy ${item.type}`, criteria: item.expected },
    })),
  );
});

test("jev_judge preserves legacy invalid-criteria rejection before transport and lazy client creation", async () => {
  let calls = 0;
  const originalKey = process.env.TYPESAFE_API_KEY;
  const originalFetch = globalThis.fetch;
  delete process.env.TYPESAFE_API_KEY;
  globalThis.fetch = async () => {
    calls += 1;
    return successResponse();
  };
  try {
    const { tools, warnings } = await registerJevTools();
    const single = tools.get("jev_judge");
    const invalid = [
      { type: "choice", criteria: JSON.stringify(["pass", "fail"]) },
      { type: "choice", criteria: undefined },
      { type: "score", criteria: JSON.stringify(["only"]) },
      { type: "noul", criteria: JSON.stringify(["x"]) },
      { type: "choice", criteria: "{not json" },
    ];
    const results = [];
    for (const item of invalid) {
      results.push(await execute(single, { ...SINGLE_PARAMS, ...item }));
    }
    const missingKey = await execute(single);
    assert.equal(calls, 0);
    assert.ok(results.every((result) => result.isError === true && result.details.ok === false && typeof result.details.error === "string"));
    assert.equal(missingKey.isError, true);
    assert.equal(missingKey.details.ok, false);
    assert.equal(warnings.length, invalid.length + 1);
  } finally {
    globalThis.fetch = originalFetch;
    if (originalKey === undefined) delete process.env.TYPESAFE_API_KEY;
    else process.env.TYPESAFE_API_KEY = originalKey;
  }
});

test("jev_judge_batch preserves legacy native question IDs and signal-only options", async () => {
  const bodies = [];
  let signal;
  await withOfflineEnvironment(async (_url, init) => {
    bodies.push(JSON.parse(init.body));
    signal = init.signal;
    return new Response(JSON.stringify({
      model: "jev-offline-test",
      answers: {
        first: { type: "noul", noul: 0.4 },
        second: { type: "score", score: 0.4, confidence: 0.6, legend: { "0": "low", "1": "high" }, probabilities: { "0": 0.6, "1": 0.4 } },
      },
      usage: null,
    }), { status: 200, headers: { "content-type": "application/json" } });
  }, async () => {
    const { tools } = await registerJevTools();
    const result = await execute(tools.get("jev_judge_batch"), {
      state: "plain text state",
      questions: {
        first: { type: "noul", instructions: "first" },
        second: { type: "score", instructions: "second", criteria: JSON.stringify(["low", "high"]) },
      },
    });
    assert.equal(result.details.ok, true);
    assert.deepEqual(Object.keys(result.details.judgments), ["first", "second"]);
    const invalid = await execute(tools.get("jev_judge_batch"), { state: "x", questions: {} });
    assert.equal(invalid.isError, true);
    assert.equal(bodies.length, 1);
  });
  assert.equal(bodies[0].state, "plain text state");
  assert.deepEqual(Object.keys(bodies[0].questions), ["first", "second"]);
  assert.deepEqual(bodies[0].questions.first, { type: "noul", instructions: "first" });
  assert.ok(signal instanceof AbortSignal);
});

test("extension factory registers all five tools against the runtime zod facade", async () => {
  const { tools } = await registerJevTools();
  assert.deepEqual(
    [...tools.keys()].sort(),
    ["browser_decide", "jev_image_judge", "jev_image_judge_batch", "jev_judge", "jev_judge_batch"],
  );
});

test("batch discovery example matches the registered native nested argument schema without a provider call", async () => {
  let attemptedFetch = 0;
  await withOfflineEnvironment(async () => {
    attemptedFetch += 1;
    throw new Error("registration and schema inspection must not call fetch");
  }, async () => {
    const { tools } = await registerJevTools();
    const single = tools.get("jev_judge");
    const batch = tools.get("jev_judge_batch");
    const exampleMarker = "Example arguments: ";
    assert.ok(batch.description.includes(exampleMarker));
    const example = JSON.parse(batch.description.split(exampleMarker)[1]);
    assert.deepEqual(batch.parameters.parse(example), example);
    assert.ok(!batch.parameters.safeParse({ state: example.state }).success);
    assert.ok(!batch.parameters.safeParse({
      ...example, questions: JSON.stringify(example.questions),
    }).success);
    assert.ok(batch.parameters.safeParse({
      ...example, questions: {
        ...example.questions,
        suitability: { type: "choice", instructions: "Compare candidates", criteria: '{"a":null,"b":null}' },
        grade: { type: "score", instructions: "Grade evidence", criteria: '["low","high"]' },
      },
    }).success);
    assert.ok(single.parameters.safeParse(SINGLE_PARAMS).success);
    assert.equal(attemptedFetch, 0);
  });
});

const SECRET_ERROR_MARKER = "synthetic-sensitive-context-FIX-03a";

function coreParams(toolName) {
  if (toolName === "jev_judge") return { ...SINGLE_PARAMS, request_timeout_ms: 3000 };
  return {
    state: SINGLE_PARAMS.state,
    questions: {
      judgment: {
        type: SINGLE_PARAMS.type,
        instructions: SINGLE_PARAMS.instructions,
        criteria: SINGLE_PARAMS.criteria,
      },
    },
  };
}

function assertSafeCoreFailure(result, warnings, category) {
  assert.equal(result.isError, true);
  assert.equal(result.details.ok, false);
  assert.deepEqual(Object.keys(result.details).sort(), ["error", "ok"]);
  assert.equal(typeof result.details.error, "string");
  assert.ok(result.details.error.startsWith(category + ": "));
  assert.equal(result.content.length, 1);
  assert.equal(result.content[0].type, "text");
  assert.ok(result.content[0].text.endsWith(result.details.error));
  assert.equal(warnings.length, 1);
  assert.deepEqual(warnings[0][1], { category });
  assert.ok(!JSON.stringify({ result, warnings }).includes(SECRET_ERROR_MARKER));
}

for (const toolName of ["jev_judge", "jev_judge_batch"]) {
  test(`${toolName} sanitizes provider errors and preserves safe status categories`, async () => {
    const cases = [
      [400, "REQUEST_REJECTED"], [401, "AUTHENTICATION_ERROR"],
      [403, "PERMISSION_DENIED"], [422, "REQUEST_REJECTED"],
      [429, "RATE_LIMITED"], [500, "PROVIDER_UNAVAILABLE"],
    ];
    for (const [status, category] of cases) {
      let calls = 0;
      await withOfflineEnvironment(async () => {
        calls += 1;
        return new Response(JSON.stringify({
          error: { message: SECRET_ERROR_MARKER, extra: SECRET_ERROR_MARKER },
        }), {
          status,
          headers: { "content-type": "application/json", "x-typesafe-request-id": SECRET_ERROR_MARKER },
        });
      }, async () => withManualTimers(async (timers) => {
        const { tools, warnings } = await registerJevTools();
        const { value: result } = await settleWithManualBackoffs(
          execute(tools.get(toolName), coreParams(toolName)), timers,
        );
        assertSafeCoreFailure(result, warnings, category);
        // Preserve single bounded and batch default retry behavior.
        assert.equal(calls, toolName === "jev_judge_batch" && status >= 429 ? 3 : 1);
      }));
    }
  });

  test(`${toolName} sanitizes invalid input and missing client configuration before transport`, async () => {
    let calls = 0;
    await withOfflineEnvironment(async () => {
      calls += 1;
      return successResponse();
    }, async () => {
      delete process.env.TYPESAFE_API_KEY;
      const { tools, warnings } = await registerJevTools();
      const params = coreParams(toolName);
      if (toolName === "jev_judge") params.criteria = SECRET_ERROR_MARKER;
      else params.questions.judgment.criteria = SECRET_ERROR_MARKER;
      assertSafeCoreFailure(await execute(tools.get(toolName), params), warnings, "INVALID_INPUT");
      warnings.length = 0;
      assertSafeCoreFailure(
        await execute(tools.get(toolName), coreParams(toolName)),
        warnings, "CLIENT_INITIALIZATION_FAILED",
      );
      assert.equal(calls, 0);
    });
  });

  test(`${toolName} distinguishes parent cancellation from provider failures`, async () => {
    let calls = 0;
    let ready;
    const started = new Promise((resolve) => { ready = resolve; });
    await withOfflineEnvironment(async (_url, init) => {
      calls += 1;
      ready();
      return new Promise((_resolve, reject) => {
        const abort = () => reject(init.signal.reason);
        if (init.signal.aborted) abort();
        else init.signal.addEventListener("abort", abort, { once: true });
      });
    }, async () => {
      const { tools, warnings } = await registerJevTools();
      const controller = new AbortController();
      controller.abort(new Error(SECRET_ERROR_MARKER));
      assertSafeCoreFailure(
        await execute(tools.get(toolName), coreParams(toolName), controller.signal),
        warnings, "ABORTED",
      );
      assert.equal(calls, 0);
      warnings.length = 0;
      const active = new AbortController();
      const pending = execute(tools.get(toolName), coreParams(toolName), active.signal);
      await started;
      active.abort(new Error(SECRET_ERROR_MARKER));
      assertSafeCoreFailure(await pending, warnings, "ABORTED");
      assert.equal(calls, 1);
    });
  });

  test(`${toolName} does not return success after parent cancellation races with transport`, async () => {
    const controller = new AbortController();
    let calls = 0;
    await withOfflineEnvironment(async () => {
      calls += 1;
      controller.abort(new Error(SECRET_ERROR_MARKER));
      return successResponse();
    }, async () => {
      const { tools, warnings } = await registerJevTools();
      assertSafeCoreFailure(
        await execute(tools.get(toolName), coreParams(toolName), controller.signal),
        warnings, "ABORTED",
      );
      assert.equal(calls, 1);
    });
  });

  test(`${toolName} sanitizes connection errors even with SDK debug requested in environment`, async () => {
    const originalLevel = process.env.TYPESAFE_LOG_LEVEL;
    const captured = [];
    const methods = ["debug", "info", "warn", "error"];
    const originals = Object.fromEntries(methods.map((method) => [method, console[method]]));
    let calls = 0;
    try {
      process.env.TYPESAFE_LOG_LEVEL = "debug";
      for (const method of methods) console[method] = (...args) => captured.push(args);
      await withOfflineEnvironment(async () => {
        calls += 1;
        throw new Error(SECRET_ERROR_MARKER);
      }, async () => withManualTimers(async (timers) => {
        const { tools, warnings } = await registerJevTools();
        const params = coreParams(toolName);
        params.state = SECRET_ERROR_MARKER;
        const { value: result } = await settleWithManualBackoffs(
          execute(tools.get(toolName), params), timers,
        );
        assertSafeCoreFailure(result, warnings, "PROVIDER_UNAVAILABLE");
        assert.equal(calls, toolName === "jev_judge" ? 1 : 3);
        assert.equal(captured.length, 0, "the shared SDK client must not emit raw debug/info logs");
      }));
    } finally {
      for (const method of methods) console[method] = originals[method];
      if (originalLevel === undefined) delete process.env.TYPESAFE_LOG_LEVEL;
      else process.env.TYPESAFE_LOG_LEVEL = originalLevel;
    }
  });

  test(`${toolName} rejects a null SDK success payload with a safe invalid-response error`, async () => {
    await withOfflineEnvironment(async () => new Response("null", {
      status: 200, headers: { "content-type": "application/json" },
    }), async () => {
      const { tools, warnings } = await registerJevTools();
      assertSafeCoreFailure(
        await execute(tools.get(toolName), coreParams(toolName)),
        warnings, "INVALID_RESPONSE",
      );
    });
  });
}

test("jev_judge reports an SDK attempt timeout separately from parent cancellation", async () => {
  let calls = 0;
  await withOfflineEnvironment(async (_url, init) => {
    calls += 1;
    return new Promise((_resolve, reject) => {
      const abort = () => reject(new Error(SECRET_ERROR_MARKER));
      if (init.signal.aborted) abort();
      else init.signal.addEventListener("abort", abort, { once: true });
    });
  }, async () => withManualTimers(async (timers) => {
    const { tools, warnings } = await registerJevTools();
    const parent = new AbortController();
    const { value: result } = await settleWithManualBackoffs(
      execute(tools.get("jev_judge"), coreParams("jev_judge"), parent.signal), timers,
    );
    assertSafeCoreFailure(result, warnings, "TIMEOUT");
    assert.equal(parent.signal.aborted, false);
    assert.equal(calls, 1);
  }));
});

function integrityResponse(answers, extra = {}) {
  return {
    model: "jev-offline-test",
    answers,
    usage: { input_tokens: null, output_tokens: 12 },
    ...extra,
  };
}

function jsonResponse(payload) {
  return new Response(JSON.stringify(payload), {
    status: 200, headers: { "content-type": "application/json" },
  });
}

const INTEGRITY_CHOICE = {
  type: "choice", choice: "proceed", confidence: 0.3,
  probabilities: { proceed: 0.4, additional_exploration_useful: 0.4, abstain: 0.2 },
  extra: { raw: "preserved" },
};

for (const toolName of ["jev_judge", "jev_judge_batch"]) {
  test(`${toolName} returns the validated raw judgment, model and usage unchanged`, async () => {
    const response = integrityResponse({ judgment: INTEGRITY_CHOICE });
    let calls = 0;
    await withOfflineEnvironment(async () => {
      calls += 1;
      return jsonResponse(response);
    }, async () => {
      const { tools, warnings } = await registerJevTools();
      const result = await execute(tools.get(toolName), coreParams(toolName));
      const expected = {
        ok: true,
        model: response.model,
        ...(toolName === "jev_judge" ? { judgment: INTEGRITY_CHOICE } : { judgments: response.answers }),
        usage: response.usage,
      };
      assert.deepEqual(result.details, expected);
      assert.deepEqual(JSON.parse(result.content[0].text), expected);
      assert.notEqual(result.isError, true);
      assert.equal(warnings.length, 0);
      assert.equal(calls, 1);
    });
  });

  test(`${toolName} rejects malformed response containers, IDs, primitives and probabilities without retries or raw data`, async () => {
    const invalidResponses = [
      [],
      integrityResponse(null),
      integrityResponse([]),
      integrityResponse({}),
      integrityResponse({ [SECRET_ERROR_MARKER]: INTEGRITY_CHOICE }),
      integrityResponse({ judgment: INTEGRITY_CHOICE, [SECRET_ERROR_MARKER]: INTEGRITY_CHOICE }),
      integrityResponse({ judgment: null }),
      integrityResponse({ judgment: { type: "noul", noul: 0.5 } }),
      integrityResponse({ judgment: { ...INTEGRITY_CHOICE, choice: SECRET_ERROR_MARKER } }),
      integrityResponse({ judgment: { ...INTEGRITY_CHOICE, confidence: SECRET_ERROR_MARKER } }),
      integrityResponse({ judgment: { ...INTEGRITY_CHOICE, probabilities: { proceed: 1 } } }),
      integrityResponse({ judgment: { ...INTEGRITY_CHOICE, probabilities: { proceed: 0.9, additional_exploration_useful: 0.9, abstain: 0.2 } } }),
      integrityResponse({ judgment: INTEGRITY_CHOICE }, { model: "" }),
      integrityResponse({ judgment: INTEGRITY_CHOICE }, { usage: { input_tokens: SECRET_ERROR_MARKER, output_tokens: 1 } }),
    ];
    for (const response of invalidResponses) {
      let calls = 0;
      await withOfflineEnvironment(async () => {
        calls += 1;
        return jsonResponse(response);
      }, async () => {
        const { tools, warnings } = await registerJevTools();
        const result = await execute(tools.get(toolName), coreParams(toolName));
        assertSafeCoreFailure(result, warnings, "INVALID_RESPONSE");
        assert.equal(calls, 1);
      });
    }
  });
}

test("jev_judge_batch rejects one unusable answer atomically while preserving valid heterogeneous batches", async () => {
  const params = {
    state: SINGLE_PARAMS.state,
    questions: {
      ...coreParams("jev_judge_batch").questions,
      presence: { type: "noul", instructions: "Is there evidence?" },
      grade: { type: "score", instructions: "Grade the evidence", criteria: JSON.stringify(["low", "high"]) },
    },
  };
  const answers = {
    judgment: INTEGRITY_CHOICE,
    presence: { type: "noul", noul: 0.4 },
    grade: { type: "score", score: 0.4, confidence: 0.6, legend: { "0": "low", "1": "high" }, probabilities: { "0": 0.6, "1": 0.4 } },
  };
  for (const invalid of [
    { ...answers, presence: { type: "noul", probability: 0.4 } },
    { ...answers, grade: { ...answers.grade, score: "low" } },
    { ...answers, grade: { ...answers.grade, legend: {} } },
    { ...answers, grade: { ...answers.grade, legend: { "0": "high", "1": "low" } } },
  ]) {
    let calls = 0;
    await withOfflineEnvironment(async () => {
      calls += 1;
      return jsonResponse(integrityResponse(invalid));
    }, async () => {
      const { tools, warnings } = await registerJevTools();
      assertSafeCoreFailure(await execute(tools.get("jev_judge_batch"), params), warnings, "INVALID_RESPONSE");
      assert.equal(calls, 1);
    });
  }
  await withOfflineEnvironment(async () => jsonResponse(integrityResponse(answers)), async () => {
    const { tools, warnings } = await registerJevTools();
    const result = await execute(tools.get("jev_judge_batch"), params);
    assert.equal(result.details.ok, true);
    assert.deepEqual(result.details.judgments, answers);
    assert.equal(warnings.length, 0);
  });
});

// CR remediation: cover the registered tool entrypoints, not only the helpers.
for (const toolName of ["jev_judge", "jev_judge_batch"]) {
  test(`${toolName} denies trusted tester context before client or transport`, async () => {
    let calls = 0;
    await withOfflineEnvironment(async () => {
      calls += 1;
      return successResponse();
    }, async () => {
      delete process.env.TYPESAFE_API_KEY;
      const { tools, warnings } = await registerJevTools();
      for (const name of ["tester", " TESTER "]) {
        const result = await execute(tools.get(toolName), coreParams(toolName), undefined, { agent: { name } });
        assertSafeCoreFailure(result, warnings, "ROLE_NOT_AUTHORIZED");
        warnings.length = 0;
      }
      const parent = new AbortController();
      parent.abort();
      assertSafeCoreFailure(await execute(tools.get(toolName), coreParams(toolName), parent.signal, { agent: { name: "tester" } }), warnings, "ABORTED");
      assert.equal(calls, 0);
    });
  });

  test(`${toolName} classifies empty Choice criteria as invalid input before client acquisition`, async () => {
    let calls = 0;
    await withOfflineEnvironment(async () => { calls += 1; return successResponse(); }, async () => {
      delete process.env.TYPESAFE_API_KEY;
      const { tools, warnings } = await registerJevTools();
      const params = coreParams(toolName);
      if (toolName === "jev_judge") params.criteria = "{}";
      else params.questions.judgment.criteria = "{}";
      assertSafeCoreFailure(await execute(tools.get(toolName), params), warnings, "INVALID_INPUT");
      assert.equal(calls, 0);
    });
  });

  test(`${toolName} preserves scalar text and existing structured/quoted state behavior`, async () => {
    const observed = [];
    await withOfflineEnvironment(async (_url, init) => {
      observed.push(JSON.parse(init.body).state);
      return successResponse();
    }, async () => {
      const { tools } = await registerJevTools();
      for (const state of ["42", "true", "false", "null", '"legacy text"', '{"a":1}', '[1,true]', " 42 "]) {
        const result = await execute(tools.get(toolName), { ...coreParams(toolName), state });
        assert.equal(result.details.ok, true);
      }
    });
    assert.deepEqual(observed, ["42", "true", "false", "null", "legacy text", { a: 1 }, [1, true], " 42 "]);
  });
}

test("core and image batch reject reserved raw question IDs even if schema would omit them", async () => {
  let calls = 0;
  const questions = JSON.parse('{"__proto__":{"type":"noul","instructions":"first"},"normal":{"type":"noul","instructions":"second"}}');
  const imageParams = {
    image_base64: "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a/VkAAAAASUVORK5CYII=",
    allow_experimental_images: true,
    questions,
  };
  const answers = { normal: { type: "noul", noul: 0.4 } };
  await withOfflineEnvironment(async () => {
    calls += 1;
    return jsonResponse(integrityResponse(answers));
  }, async () => {
    const { tools, warnings } = await registerJevTools();
    assertSafeCoreFailure(await execute(tools.get("jev_judge_batch"), { state: "synthetic", questions }), warnings, "INVALID_INPUT");
    const imageResult = await execute(tools.get("jev_image_judge_batch"), imageParams);
    assert.equal(imageResult.details.ok, false);
    assert.equal(imageResult.isError, true);
    assert.equal(calls, 0);
    // Positive controls rule out missing configuration or a broken image fixture.
    const validQuestions = { normal: questions.normal };
    const validCore = await execute(tools.get("jev_judge_batch"), { state: "synthetic", questions: validQuestions });
    assert.equal(validCore.details.ok, true);
    assert.deepEqual(validCore.details.judgments, answers);
    const validImage = await execute(tools.get("jev_image_judge_batch"), { ...imageParams, questions: validQuestions });
    assert.equal(validImage.details.ok, true);
    assert.deepEqual(validImage.details.judgments, answers);
    assert.equal(calls, 2);
  });
});

test("batch bounded option rejects invalid values and disables retries when set", async () => {
  let calls = 0;
  await withOfflineEnvironment(async () => { calls += 1; return errorResponse(429); }, async () => withManualTimers(async (timers) => {
    const { tools, warnings } = await registerJevTools();
    const batch = tools.get("jev_judge_batch");
    for (const budget of [0, -1, 1.5, 10001, "3000", null]) {
      assertSafeCoreFailure(await execute(batch, { ...coreParams("jev_judge_batch"), request_timeout_ms: budget }), warnings, "INVALID_INPUT");
      warnings.length = 0;
    }
    assert.equal(calls, 0);
    const { value: result } = await settleWithManualBackoffs(
      execute(batch, { ...coreParams("jev_judge_batch"), request_timeout_ms: 3000 }), timers,
    );
    assertSafeCoreFailure(result, warnings, "RATE_LIMITED");
    assert.equal(calls, 1);
    assert.ok(timers.some(timer => timer.delay === 3000));
  }));
});
