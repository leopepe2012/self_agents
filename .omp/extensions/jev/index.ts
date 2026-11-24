import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import { evaluateBrowserDecision } from "./browser-decision-gate.js";
import { decodeJevImage } from "./image-input.js";
import { fetchForJevBun } from "./bun-fetch.js";
import { isValidCoreResponse } from "./response-integrity.js";
import {
  box,
  choice,
  image,
  noul,
  score,
  TypeSafeClient,
  APIError,
  APIConnectionError,
  APITimeoutError,
  APIUserAbortError,
  type ChoiceCriteria,
  type ChoiceResponse,
  type BoxResponse,
  type EntryType,
  type NoulQuestion,
  type NoulResponse,
  type Question,
  type ScoreCriteria,
  type ScoreResponse,
  type Usage,
} from "@typesafe-ai/sdk";

type JevJudgment =
  | NoulResponse
  | ScoreResponse<ScoreCriteria>
  | ChoiceResponse<ChoiceCriteria>
  | BoxResponse;

type JevToolDetails =
  | {
      ok: true;
      model: string;
      judgment: JevJudgment;
      usage: Usage;
    }
  | {
      ok: false;
      error: string;
    };

type JevBatchToolDetails =
  | {
      ok: true;
      model: string;
      judgments: Record<string, JevJudgment>;
      usage: Usage;
    }
  | {
      ok: false;
      error: string;
    };

type JevToolResult = {
  content: Array<{ type: "text"; text: string }>;
  details: JevToolDetails;
  isError?: boolean;
};

type JevBatchToolResult = {
  content: Array<{ type: "text"; text: string }>;
  details: JevBatchToolDetails;
  isError?: boolean;
};

type JevQuestionInput = {
  type: "choice" | "noul" | "score";
  instructions: string;
  criteria?: string;
};

class JevClientInitializationError extends Error {}
class JevInvalidResponseError extends Error {}
class JevRoleDeniedError extends Error {}

const CORE_ERROR_MESSAGES = {
  ABORTED: "Jev request cancelled by caller.",
  TIMEOUT: "Jev request timed out.",
  INVALID_INPUT: "Invalid Jev input; check the tool parameter contract.",
  ROLE_NOT_AUTHORIZED: "This role may not use generic Jev judgments.",
  CLIENT_INITIALIZATION_FAILED: "Jev client could not be initialized; check SDK configuration and credentials.",
  AUTHENTICATION_ERROR: "Jev authentication failed; check credentials.",
  PERMISSION_DENIED: "Jev access denied; check account permissions.",
  RATE_LIMITED: "Jev rate limit exceeded.",
  REQUEST_REJECTED: "Jev provider rejected the request.",
  PROVIDER_UNAVAILABLE: "Jev provider request could not be completed.",
  INVALID_RESPONSE: "Jev returned an unusable judgment response.",
  UNKNOWN_ERROR: "Jev judgment failed for an unclassified reason.",
} as const;

type CoreErrorCategory = keyof typeof CORE_ERROR_MESSAGES;

function classifyCoreError(
  error: unknown,
  signal: AbortSignal | undefined,
  validatingInput: boolean,
): CoreErrorCategory {
  // Cancellation takes precedence over other failures; callers must not
  // treat an aborted parent as a recoverable provider failure.
  if (signal?.aborted || error instanceof APIUserAbortError) return "ABORTED";
  if (error instanceof JevRoleDeniedError) return "ROLE_NOT_AUTHORIZED";
  if (validatingInput) return "INVALID_INPUT";
  if (error instanceof JevClientInitializationError) return "CLIENT_INITIALIZATION_FAILED";
  if (error instanceof JevInvalidResponseError) return "INVALID_RESPONSE";
  if (error instanceof APITimeoutError) return "TIMEOUT";
  if (error instanceof APIConnectionError) return "PROVIDER_UNAVAILABLE";
  if (error instanceof APIError) {
    if (error.status === 401) return "AUTHENTICATION_ERROR";
    if (error.status === 403) return "PERMISSION_DENIED";
    if (error.status === 429) return "RATE_LIMITED";
    if (error.status >= 500 && error.status <= 599) return "PROVIDER_UNAVAILABLE";
    if (error.status >= 400 && error.status <= 499) return "REQUEST_REJECTED";
  }
  return "UNKNOWN_ERROR";
}

function coreFailure(
  pi: ExtensionAPI,
  label: "Jev judgment failed" | "Jev batch judgment failed",
  error: unknown,
  signal: AbortSignal | undefined,
  validatingInput: boolean,
): {
  content: Array<{ type: "text"; text: string }>;
  isError: true;
  details: { ok: false; error: string };
} {
  const category = classifyCoreError(error, signal, validatingInput);
  // Never stringify exceptions, causes, response bodies or arbitrary input.
  // The existing details.error string carries a fixed category and message.
  const message = category + ": " + CORE_ERROR_MESSAGES[category];
  pi.logger.warn(label, { category });
  return {
    content: [{ type: "text", text: label + ": " + message }],
    isError: true,
    details: { ok: false, error: message },
  };
}

let client: TypeSafeClient | undefined;

function getClient(): TypeSafeClient {
  try {
    // SDK debug logs include payloads/error bodies; info can include raw causes.
    // Keep the shared extension client silent even if the environment enables them.
    // SDK 0.7.0 also needs re-streamed fetch on Bun.
    client ??= new TypeSafeClient({
      logLevel: "off",
      ...(typeof process.versions?.bun === "string" ? { fetch: fetchForJevBun } : {}),
    });
    return client;
  } catch {
    // Initialization errors can include environment/configuration values.
    throw new JevClientInitializationError();
  }
}

function parseEntry(value: string): NonNullable<EntryType> {
  const trimmed = value.trim();
  if (!trimmed) return "";
  try {
    const parsed: unknown = JSON.parse(trimmed);
    // Preserve legacy JSON-quoted text and structured object/array inputs.
    // Numeric, boolean and null JSON literals are raw text, not SDK EntryType scalars.
    return typeof parsed === "string" || (typeof parsed === "object" && parsed !== null)
      ? parsed as NonNullable<EntryType>
      : value;
  } catch {
    return value;
  }
}

function parseCriteria(value: string | undefined): unknown {
  if (value === undefined || value.trim() === "") return undefined;
  try {
    return JSON.parse(value);
  } catch (error) {
    throw new Error(
      `criteria must be valid JSON: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
}

function buildQuestion(
  type: "choice" | "noul" | "score",
  instructions: string,
  criteriaJson: string | undefined,
): Question {
  const criteria = parseCriteria(criteriaJson);

  if (type === "choice") {
    if (
      criteria === undefined ||
      criteria === null ||
      Array.isArray(criteria) ||
      typeof criteria !== "object" ||
      Object.keys(criteria).length === 0
    ) {
      throw new Error(
        'choice requires criteria as a JSON object, e.g. {"pass":null,"fail":null}',
      );
    }
    return choice(instructions, criteria as ChoiceCriteria);
  }

  if (type === "score") {
    if (!Array.isArray(criteria) || criteria.length < 2) {
      throw new Error(
        'score requires criteria as a JSON array with at least two ordered entries, e.g. ["low","high"]',
      );
    }
    return score(instructions, criteria as unknown as ScoreCriteria);
  }

  if (criteria === undefined || criteria === null) {
    return noul(instructions);
  }
  if (Array.isArray(criteria) || typeof criteria !== "object") {
    throw new Error(
      'noul criteria must be a JSON object with optional "true" and "false" descriptions',
    );
  }
  return noul(instructions, criteria as NoulQuestion["criteria"]);
}

// Check raw own IDs before the Zod facade can omit a special property.
function originalQuestionIds(params: unknown): string[] {
  if (typeof params !== "object" || params === null || !Object.hasOwn(params, "questions"))
    throw new Error("questions must be a non-empty object");
  const questions = (params as { questions: unknown }).questions;
  if (typeof questions !== "object" || questions === null || Array.isArray(questions))
    throw new Error("questions must be a non-empty object");
  const ids = Object.keys(questions);
  if (ids.length === 0 || ids.some(id => !id.trim() || id === "__proto__"))
    throw new Error("Invalid or reserved question ID");
  return ids;
}

function assertQuestionIds(ids: string[], mapped: Record<string, unknown>): void {
  if (Object.keys(mapped).length !== ids.length || ids.some(id => !Object.hasOwn(mapped, id)))
    throw new Error("Question IDs changed during input processing");
}

function buildQuestionMap(questions: Record<string, JevQuestionInput>): Record<string, Question> {
  const entries = Object.entries(questions);
  if (entries.length === 0) {
    throw new Error("questions must be a non-empty object");
  }

  return Object.fromEntries(entries.map(([questionId, question]) => {
    if (!questionId.trim() || questionId === "__proto__")
      throw new Error("Invalid or reserved question ID");
    return [questionId, buildQuestion(question.type, question.instructions, question.criteria)];
  }));
}

export default function jevExtension(pi: ExtensionAPI) {
  const z = pi.zod;

  const parameterSchema = z.object({
    state: z
      .string()
      .describe(
        "State to evaluate. Pass raw text, or a JSON-encoded object/array for structured state.",
      ),
    type: z.enum(["choice", "noul", "score"]).describe("TypeSafe judgment primitive."),
    instructions: z.string().describe("One narrow judgment for Jev to answer."),
    criteria: z
      .string()
      .optional()
      .describe(
        'JSON criteria. choice: object of labels; score: ordered array; noul: optional {"true":...,"false":...}.',
      ),
    model: z
      .string()
      .optional()
      .describe(
        "Optional TypeSafe model override. Defaults to the SDK model (currently jev-latest).",
      ),
    request_timeout_ms: z
      .number()
      .int()
      .min(1)
      .max(10_000)
      .optional()
      .describe(
        "Optional per-invocation SDK attempt timeout in ms (integer 1..10000). When set, SDK retries are disabled for this call; omit to keep the SDK defaults.",
      ),
  });

  const batchQuestionSchema = z.object({
    type: z.enum(["choice", "noul", "score"]).describe("TypeSafe judgment primitive."),
    instructions: z.string().describe("One narrow judgment for Jev to answer."),
    criteria: z
      .string()
      .optional()
      .describe(
        'JSON criteria. choice: object of labels; score: ordered array; noul: optional {"true":...,"false":...}.',
      ),
  });

  const batchParameterSchema = z.object({
    state: z
      .string()
      .describe(
        "Shared state to evaluate. Pass raw text, or a JSON-encoded object/array for structured state.",
      ),
    questions: z
      .record(z.string(), batchQuestionSchema)
      .describe(
        "Required native object keyed by question ID. Each entry has type, instructions and optional JSON-encoded criteria. IDs are preserved in the response.",
      ),
    model: z
      .string()
      .optional()
      .describe(
        "Optional TypeSafe model override. Defaults to the SDK model (currently jev-latest).",
      ),
    request_timeout_ms: z.number().int().min(1).max(10_000).optional()
      .describe("Optional per-attempt timeout in ms (integer 1..10000); when supplied, disable SDK retries. Omit for SDK defaults."),
  });

  pi.registerTool({
    name: "jev_judge",
    label: "Jev Judge",
    description:
      "Use TypeSafe Jev for one bounded semantic judgment that can materially inform the next action, when role and data transfer are authorized. " +
      "Skip exact, trivial or already-resolved decisions; gather missing evidence first. " +
      "Use choice for mutually exclusive labels, noul for yes/no probability, or score for an ordered rubric. " +
      "Send only relevant sanitized evidence; evaluate the result against evidence and policy, not as proof or authority.",
    parameters: parameterSchema,
    async execute(
      _toolCallId,
      params,
      signal,
      _onUpdate,
      ctx,
    ): Promise<JevToolResult> {
      let validatingInput = true;
      try {
        if (signal?.aborted) throw new APIUserAbortError();
        // Use host context, not caller-supplied role/purpose labels. Tester owns
        // verification, not semantic selection. Unknown roles are not grants.
        if (String(ctx?.agent?.name ?? "").trim().toLowerCase() === "tester")
          throw new JevRoleDeniedError();
        const input = parameterSchema.parse(params);
        const question = buildQuestion(input.type, input.instructions, input.criteria);
        validatingInput = false;
        const response = await getClient().systemOne(
          {
            state: parseEntry(input.state),
            questions: { judgment: question },
            ...(input.model ? { model: input.model } : {}),
          },
          // The SDK timeout applies per attempt and defaults to 2 retries, so a bounded call must also disable retries.
          input.request_timeout_ms === undefined
            ? { signal }
            : { signal, timeout: input.request_timeout_ms, retry: { maxRetries: 0 } },
        );

        // A successful response racing with parent cancellation is not usable.
        if (signal?.aborted) throw new APIUserAbortError();

        if (!isValidCoreResponse(response, { judgment: question })) throw new JevInvalidResponseError();

        const payload: JevToolDetails = {
          ok: true,
          model: response.model,
          judgment: response.answers.judgment,
          usage: response.usage,
        };

        return {
          content: [{ type: "text", text: JSON.stringify(payload, null, 2) }],
          details: payload,
        };
      } catch (error) {
        return coreFailure(pi, "Jev judgment failed", error, signal, validatingInput);
      }
    },
  });

  pi.registerTool({
    name: "jev_judge_batch",
    label: "Jev Judge Batch",
    description:
      "Batch useful independent semantic judgments over shared, authorized, sanitized evidence. Skip exact or resolved questions; do not batch dependent reasoning. " +
      "questions is a native object keyed by ID; each entry has type (choice/noul/score), instructions and optional JSON-string criteria (label map/yes-no descriptions/ordered array). " +
      "Optional request_timeout_ms bounds one SDK attempt with retries disabled; omit for SDK defaults. " +
      "Interpret results against evidence and role policy; no execution authority. " +
      'Example arguments: {"state":"<approved evidence>","questions":{"q":{"type":"noul","instructions":"<bounded yes/no question>"}}}',
    parameters: batchParameterSchema,
    async execute(
      _toolCallId,
      params,
      signal,
      _onUpdate,
      ctx,
    ): Promise<JevBatchToolResult> {
      let validatingInput = true;
      try {
        if (signal?.aborted) throw new APIUserAbortError();
        // Use host context, not caller-supplied role/purpose labels. Tester owns
        // verification, not semantic selection. Unknown roles are not grants.
        if (String(ctx?.agent?.name ?? "").trim().toLowerCase() === "tester")
          throw new JevRoleDeniedError();
        const originalIds = originalQuestionIds(params);
        const input = batchParameterSchema.parse(params);
        assertQuestionIds(originalIds, input.questions);
        const questions = buildQuestionMap(input.questions);
        assertQuestionIds(originalIds, questions);
        validatingInput = false;
        const response = await getClient().systemOne(
          {
            state: parseEntry(input.state),
            questions,
            ...(input.model ? { model: input.model } : {}),
          },
          input.request_timeout_ms === undefined
            ? { signal }
            : { signal, timeout: input.request_timeout_ms, retry: { maxRetries: 0 } },
        );

        // A successful response racing with parent cancellation is not usable.
        if (signal?.aborted) throw new APIUserAbortError();

        if (!isValidCoreResponse(response, questions)) throw new JevInvalidResponseError();

        const payload: JevBatchToolDetails = {
          ok: true,
          model: response.model,
          judgments: response.answers,
          usage: response.usage,
        };

        return {
          content: [{ type: "text", text: JSON.stringify(payload, null, 2) }],
          details: payload,
        };
      } catch (error) {
        return coreFailure(pi, "Jev batch judgment failed", error, signal, validatingInput);
      }
    },
  });


  // Experimental vision remains a separate opt-in path; text-only callers are unaffected.
  const imageParameterSchema = z.object({
    state: z.string().max(8_000).optional().describe("Optional sanitized text or JSON context."),
    image_base64: z.string().min(1).max(4_000_000)
      .describe("Permitted PNG/JPEG as raw base64; not a URL, path or data URI. Maximum 3 MB decoded."),
    type: z.enum(["choice", "noul", "score", "box"]),
    instructions: z.string().min(1).max(1_000),
    criteria: z.string().max(4_000).optional(),
    allow_experimental_images: z.literal(true)
      .describe("Explicit user-authorized, non-sensitive image-transfer opt-in."),
    request_timeout_ms: z.number().int().min(1).max(10_000).optional(),
  });

  pi.registerTool({
    name: "jev_image_judge",
    label: "Jev Image Judge (Experimental)",
    description: "Optional TypeSafe Jev 1.14 image input + box. Requires permitted PNG/JPEG bytes and explicit opt-in. Never captures screenshots, clicks, changes workflow state, or grants permissions.",
    parameters: imageParameterSchema,
    async execute(_toolCallId, params, signal, _onUpdate, _ctx): Promise<JevToolResult> {
      try {
        const input = imageParameterSchema.parse(params);
        if (input.type === "box" && input.criteria !== undefined)
          throw new Error("box does not accept criteria");
        const bytes = decodeJevImage(input.image_base64);
        const question = input.type === "box"
          ? box(input.instructions)
          : buildQuestion(input.type, input.instructions, input.criteria);
        const response = await getClient().systemOne(
          {
            state: {
              ...(input.state ? { context: parseEntry(input.state) } : {}),
              image: image(bytes),
            },
            questions: { judgment: question },
            model: "jev-preview",
          },
          {
            signal,
            headers: { "TypeSafe-Danger-Zone-Images": "true" },
            timeout: input.request_timeout_ms ?? 10_000,
            retry: { maxRetries: 0 },
          },
        );
        const payload: JevToolDetails = {
          ok: true, model: response.model,
          judgment: response.answers.judgment, usage: response.usage,
        };
        return { content: [{ type: "text", text: JSON.stringify(payload, null, 2) }], details: payload };
      } catch (error) {
        // Never surface or log image payloads or raw provider error messages.
        const safeError = signal?.aborted
          ? "Image judgment aborted"
          : "Invalid or unavailable experimental image judgment";
        pi.logger.warn("jev_image_judge failed");
        return {
          content: [{ type: "text", text: "Jev image judgment failed: " + safeError }],
          isError: true, details: { ok: false, error: safeError },
        };
      }
    },
  });


  // Batch Box + Noul together so callers can detect an absent image target.
  // Declare the shape directly: OMP's Zod facade does not support Zod's omit/extend chain.
  const imageBatchParameterSchema = z.object({
    state: z.string().max(8_000).optional().describe("Optional sanitized text or JSON context."),
    image_base64: z.string().min(1).max(4_000_000)
      .describe("Permitted PNG/JPEG as raw base64; not a URL, path or data URI. Maximum 3 MB decoded."),
    allow_experimental_images: z.literal(true)
      .describe("Explicit user-authorized, non-sensitive image-transfer opt-in."),
    request_timeout_ms: z.number().int().min(1).max(10_000).optional(),
    questions: z.record(z.string(), z.object({
      type: z.enum(["choice", "noul", "score", "box"]),
      instructions: z.string().min(1).max(1_000),
      criteria: z.string().max(4_000).optional(),
    })).describe("1..8 independent named judgments sharing one authorized image."),
  });

  pi.registerTool({
    name: "jev_image_judge_batch",
    label: "Jev Image Judge Batch (Experimental)",
    description: "Opt-in Jev multimodal batch: share one authorized PNG/JPEG across 1..8 Choice/Noul/Score/Box judgments. Use a companion Noul to verify Box target presence. Never performs actions.",
    parameters: imageBatchParameterSchema,
    async execute(_toolCallId, params, signal, _onUpdate, _ctx): Promise<JevBatchToolResult> {
      try {
        const originalIds = originalQuestionIds(params);
        const input = imageBatchParameterSchema.parse(params);
        assertQuestionIds(originalIds, input.questions);
        const entries = Object.entries(input.questions);
        if (entries.length === 0 || entries.length > 8)
          throw new Error("Image batch requires 1..8 questions");
        const questionMap: Record<string, Question> = Object.create(null);
        for (const [questionId, question] of entries) {
          if (!questionId.trim()) throw new Error("Question ID cannot be empty");
          if (question.type === "box") {
            if (question.criteria !== undefined) throw new Error("box does not accept criteria");
            questionMap[questionId] = box(question.instructions);
          } else {
            questionMap[questionId] = buildQuestion(
              question.type, question.instructions, question.criteria,
            );
          }
        }
        assertQuestionIds(originalIds, questionMap);
        const bytes = decodeJevImage(input.image_base64);
        const response = await getClient().systemOne(
          {
            state: {
              ...(input.state ? { context: parseEntry(input.state) } : {}),
              image: image(bytes),
            },
            questions: questionMap,
            model: "jev-preview",
          },
          {
            signal,
            headers: { "TypeSafe-Danger-Zone-Images": "true" },
            timeout: input.request_timeout_ms ?? 10_000,
            retry: { maxRetries: 0 },
          },
        );
        const payload: JevBatchToolDetails = {
          ok: true, model: response.model,
          judgments: response.answers, usage: response.usage,
        };
        return { content: [{ type: "text", text: JSON.stringify(payload, null, 2) }], details: payload };
      } catch {
        pi.logger.warn("jev_image_judge_batch failed");
        const safeError = signal?.aborted
          ? "Image batch aborted"
          : "Invalid or unavailable experimental image batch";
        return {
          content: [{ type: "text", text: "Jev image batch failed: " + safeError }],
          isError: true, details: { ok: false, error: safeError },
        };
      }
    },
  });

  const browserDecisionSchema = z.object({
    goal: z.string().min(1).max(350),
    candidates: z.array(z.object({
      id: z.string().regex(/^[A-Za-z][A-Za-z0-9_-]{0,63}$/),
      role: z.string().min(1).max(60),
      name: z.string().min(1).max(150),
      context: z.string().max(200).optional(),
    })).min(2).max(12).describe("Sanitized, currently observed DOM elements only; no full page dumps or secrets."),
    page_hint: z.string().max(500).optional(),
    action: z.enum(["inspect","navigate","fill","submit","delete","payment","upload","account_change","other"]),
    snapshot_age_ms: z.number().int().min(0).optional(),
    round: z.union([z.literal(0),z.literal(1)]).optional(),
    request_timeout_ms: z.number().int().min(1).max(10000).optional(),
  });

  pi.registerTool({
    name: "browser_decide",
    label: "Browser Decide",
    description: "Optional browser semantic decision using Jev Choice probabilities + Noul presence. Returns READY/NEED_ADVISOR/ABSTAIN, never clicks or grants authorization. Pass a current sanitized candidate list; when NEED_ADVISOR, reasoning requests NEW evidence before one retry. Not for tester's PRE/final test-scope/locator choices.",
    parameters: browserDecisionSchema,
    async execute(_toolCallId, params, signal, _onUpdate, ctx) {
      const abstain = (reason: string) => {
        const result = { status: "ABSTAIN", reason, candidateId: null, executionAuthorized: false, requiresLiveDomCheck: true };
        return { content: [{ type: "text" as const, text: JSON.stringify(result) }], details: result };
      };
      if (ctx?.agent?.name === "tester") return abstain("TESTER_PLAN_OWNERSHIP");
      const parsed = browserDecisionSchema.safeParse(params);
      if (!parsed.success) return abstain("INVALID_INPUT");
      const input = parsed.data;
      const ids = input.candidates.map(candidate => candidate.id);
      if (new Set(ids).size !== ids.length || ids.includes("none")) return abstain("INVALID_CANDIDATES");
      if (!["inspect","navigate","fill"].includes(input.action)) return abstain("HIGH_IMPACT_ACTION");
      if (input.snapshot_age_ms === undefined || input.snapshot_age_ms > 30000) return abstain("STALE_OR_UNKNOWN_SNAPSHOT");
      if (signal?.aborted) return abstain("ABORTED");
      try {
        const state = { goal: input.goal, candidates: input.candidates, ...(input.page_hint ? { page_hint: input.page_hint } : {}) };
        const criteria = Object.fromEntries([
          ...ids.map(id => [id, null] as const),
          ["none", "No observed candidate confidently matches the goal"] as const,
        ]) as ChoiceCriteria;
        const response = await getClient().systemOne({
          state,
          questions: {
            target: choice("Which currently observed candidate matches the goal, or none if not supported?", criteria),
            presence: noul("Does at least one observed candidate clearly satisfy the goal?"),
          },
        }, { signal, timeout: input.request_timeout_ms ?? 3000, retry: { maxRetries: 0 } });
        const decision = evaluateBrowserDecision({
          candidates: input.candidates,
          choice: response.answers.target,
          presence: response.answers.presence,
          action: input.action,
          snapshotAgeMs: input.snapshot_age_ms,
          round: input.round ?? 0,
        });
        const result = { ...decision, model: response.model, usage: response.usage };
        return { content: [{ type: "text" as const, text: JSON.stringify(result) }], details: result };
      } catch {
        pi.logger.warn("browser_decide: provider error");
        return abstain(signal?.aborted ? "ABORTED" : "PROVIDER_UNAVAILABLE");
      }
    },
  });

}