import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFile } from "node:fs/promises";
import test from "node:test";

const requireFromExtension = createRequire(new URL("./index.ts", import.meta.url));
const ts = requireFromExtension("typescript");
const z = requireFromExtension("@oh-my-pi/omptype/zod");
const sdk = requireFromExtension("@typesafe-ai/sdk");

const SINGLE_PARAMS = {
  state: JSON.stringify({ objective: "offline test" }),
  type: "choice",
  instructions: "Should the approved offline check continue?",
  criteria: JSON.stringify({ proceed: null, additional_exploration_useful: null, abstain: null }),
};

function successResponse() {
  return new Response(JSON.stringify({
    model: "jev-offline-test",
    answers: {
      judgment: {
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

function execute(tool, params = SINGLE_PARAMS, signal = new AbortController().signal) {
  return tool.execute("offline-call", params, signal, () => {}, {});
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

async function runDelayedBodyCall() {
  const requests = [];
  let bodyCancelled = false;
  let ready;
  const started = new Promise((resolve) => { ready = resolve; });
  let observed;
  await withOfflineEnvironment(async (_url, init) => {
    requests.push(init);
    if (requests.length > 1) return errorResponse(401);
    const response = new Response(new ReadableStream({
      cancel() {
        bodyCancelled = true;
      },
    }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
    ready();
    return response;
  }, async () => withManualTimers(async (timers) => {
    const { tools } = await registerJevTools();
    const pending = execute(tools.get("jev_judge"), {
      ...SINGLE_PARAMS,
      request_timeout_ms: 3000,
    });
    await started;
    await new Promise((resolve) => setImmediate(resolve));
    const timeout = timers.find((candidate) =>
      !candidate.cleared && !candidate.fired && [3000, 10_000].includes(candidate.delay),
    );
    assert.ok(timeout, "the installed SDK should schedule a per-attempt timeout");
    timeout.fired = true;
    timeout.callback(...timeout.args);
    const { value: result } = await settleWithManualBackoffs(pending, timers);
    observed = { requestCount: requests.length, bodyCancelled, result, timeoutDelay: timeout.delay };
  }));
  return observed;
}

test("jev_judge makes one request for a delayed response body under a 3000ms budget", async () => {
  const observed = await runDelayedBodyCall();
  assert.equal(observed.requestCount, 1);
});

test("jev_judge cancels a timed-out delayed response body", async () => {
  const observed = await runDelayedBodyCall();
  assert.equal(observed.bodyCancelled, true);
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

for (const status of [429, 500]) {
  test(`supporting: installed SDK makes exactly one request for HTTP ${status} with caller-supplied retry.maxRetries=0`, async () => {
    const requests = [];
    await withManualTimers(async (timers) => {
      const client = new sdk.TypeSafeClient({
        apiKey: "offline-test-only-not-a-credential",
        logLevel: "off",
        fetch(_url, init) {
          requests.push(init);
          return Promise.resolve(errorResponse(status));
        },
      });
      const pending = sdkRequest(client, { retry: { maxRetries: 0 } })
        .then((value) => ({ value }), (error) => ({ error }));
      const { value: result } = await settleWithManualBackoffs(pending, timers);
      assert.equal(result.error?.status, status);
      assert.equal(requests.length, 1);
    });
  });
}

test("jev_judge preserves legacy single and batch retry behavior", async () => {
  const requests = [];
  const responses = [429, 200, 429, 200];
  await withOfflineEnvironment(async (url, init) => {
    requests.push({ url, init });
    const status = responses.shift();
    return status === 200 ? successResponse() : errorResponse(status);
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
    { type: "noul", probability: 0.4, true: 0.4, false: 0.6 },
    { type: "score", score: "low", probabilities: { low: 0.6, high: 0.4 } },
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
        first: { type: "noul", probability: 0.4, true: 0.4, false: 0.6 },
        second: { type: "score", score: "low", probabilities: { low: 0.6, high: 0.4 } },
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
