import type { ExtensionAPI } from "@oh-my-pi/pi-coding-agent";
import {
  choice,
  noul,
  score,
  TypeSafeClient,
  type ChoiceCriteria,
  type ChoiceResponse,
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
  | ChoiceResponse<ChoiceCriteria>;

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

let client: TypeSafeClient | undefined;

function getClient(): TypeSafeClient {
  client ??= new TypeSafeClient();
  return client;
}

function parseEntry(value: string): EntryType {
  const trimmed = value.trim();
  if (!trimmed) return "";
  try {
    return JSON.parse(trimmed) as EntryType;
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
      typeof criteria !== "object"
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

function buildQuestionMap(questions: Record<string, JevQuestionInput>): Record<string, Question> {
  const entries = Object.entries(questions);
  if (entries.length === 0) {
    throw new Error("questions must be a non-empty object");
  }

  const questionMap: Record<string, Question> = {};
  for (const [questionId, question] of entries) {
    if (questionId.trim() === "") {
      throw new Error("question IDs must be non-empty");
    }
    questionMap[questionId] = buildQuestion(
      question.type,
      question.instructions,
      question.criteria,
    );
  }
  return questionMap;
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
        "Named independent judgments evaluated over the same shared state. Question IDs are preserved in the response.",
      ),
    model: z
      .string()
      .optional()
      .describe(
        "Optional TypeSafe model override. Defaults to the SDK model (currently jev-latest).",
      ),
  });

  pi.registerTool({
    name: "jev_judge",
    label: "Jev Judge",
    description:
      "Ask TypeSafe Jev for one typed System One judgment over text or JSON state. " +
      "Use choice for one-of-N selection, noul for yes/no probability, and score for an ordered rubric.",
    parameters: parameterSchema,
    async execute(
      _toolCallId,
      params,
      signal,
      _onUpdate,
      _ctx,
    ): Promise<JevToolResult> {
      try {
        const input = parameterSchema.parse(params);
        const question = buildQuestion(input.type, input.instructions, input.criteria);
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
        const message = error instanceof Error ? error.message : String(error);
        pi.logger.warn("Jev judgment failed", { message });
        return {
          content: [{ type: "text", text: `Jev judgment failed: ${message}` }],
          isError: true,
          details: {
            ok: false,
            error: message,
          },
        };
      }
    },
  });

  pi.registerTool({
    name: "jev_judge_batch",
    label: "Jev Judge Batch",
    description:
      "Ask TypeSafe Jev for multiple independent typed System One judgments over one shared text or JSON state. " +
      "Question IDs are preserved in the response; invalid questions reject the batch before network execution.",
    parameters: batchParameterSchema,
    async execute(
      _toolCallId,
      params,
      signal,
      _onUpdate,
      _ctx,
    ): Promise<JevBatchToolResult> {
      try {
        const input = batchParameterSchema.parse(params);
        const questions = buildQuestionMap(input.questions);
        const response = await getClient().systemOne(
          {
            state: parseEntry(input.state),
            questions,
            ...(input.model ? { model: input.model } : {}),
          },
          { signal },
        );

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
        const message = error instanceof Error ? error.message : String(error);
        pi.logger.warn("Jev batch judgment failed", { message });
        return {
          content: [{ type: "text", text: `Jev batch judgment failed: ${message}` }],
          isError: true,
          details: {
            ok: false,
            error: message,
          },
        };
      }
    },
  });
}