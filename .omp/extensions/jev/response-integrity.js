import { isDeepStrictEqual } from "node:util";

// SDK 0.7.0 response types: https://github.com/typesafe-ai/typesafe-sdk-js/blob/v0.7.0/src/types.ts
// Validate transport integrity only; never normalize, rank, or decide whether
// a semantic judgment is sufficiently confident for a caller's purpose.
const isRecord = (value) => typeof value === "object" && value !== null && !Array.isArray(value);
const isProbability = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
const hasExactKeys = (value, keys) =>
  isRecord(value) && Object.keys(value).length === keys.length &&
  keys.every((key) => Object.hasOwn(value, key));

// Reuse the existing browser gate's rounding allowance for probability mass.
// This is a local structural tolerance, not an SDK-guaranteed precision or a
// semantic confidence threshold. Specialized gates retain their own rules.
const PROBABILITY_MASS_TOLERANCE = 0.025;

function validDistribution(probabilities, keys) {
  if (!hasExactKeys(probabilities, keys)) return false;
  let mass = 0;
  for (const key of keys) {
    const value = probabilities[key];
    if (!isProbability(value)) return false;
    mass += value;
  }
  return Math.abs(mass - 1) <= PROBABILITY_MASS_TOLERANCE + Number.EPSILON;
}

function validJudgment(answer, question) {
  if (!isRecord(answer) || !Object.hasOwn(answer, "type") || answer.type !== question.type) return false;
  if (question.type === "noul") {
    return Object.hasOwn(answer, "noul") && isProbability(answer.noul);
  }
  if (!Object.hasOwn(answer, "confidence") || !isProbability(answer.confidence)) return false;

  if (question.type === "choice") {
    const labels = Object.keys(question.criteria);
    return Object.hasOwn(answer, "choice") && typeof answer.choice === "string" &&
      labels.includes(answer.choice) &&
      Object.hasOwn(answer, "probabilities") && validDistribution(answer.probabilities, labels);
  }
  if (question.type === "score") {
    const levels = question.criteria.map((_, index) => String(index));
    // Score is a numeric expected value, not an integer level or a text label.
    return Object.hasOwn(answer, "score") && typeof answer.score === "number" &&
      Number.isFinite(answer.score) && answer.score >= 0 && answer.score <= levels.length - 1 &&
      Object.hasOwn(answer, "legend") && hasExactKeys(answer.legend, levels) &&
      levels.every((key) => {
        const description = answer.legend[key];
        // The core tools submit JSON/text rubrics, not SDK assets. A returned
        // description must correspond to the original level, never redefine it.
        return (description === null || typeof description === "string" ||
          isRecord(description) || Array.isArray(description)) &&
          isDeepStrictEqual(description, question.criteria[Number(key)]);
      }) &&
      Object.hasOwn(answer, "probabilities") && validDistribution(answer.probabilities, levels);
  }
  return false;
}

function validUsage(usage) {
  // Older extension fixtures and pilot consumers permit absent usage. Preserve
  // missing/null metadata as-is rather than fabricating token counts.
  if (usage === undefined || usage === null) return true;
  return isRecord(usage) && ["input_tokens", "output_tokens"].every((key) =>
    Object.hasOwn(usage, key) &&
    (usage[key] === null || (Number.isInteger(usage[key]) && usage[key] >= 0)));
}

/** Validate a parsed SystemOneResult against the actual sent core question map. */
export function isValidCoreResponse(response, questions) {
  const ids = Object.keys(questions);
  if (!isRecord(response) || !Object.hasOwn(response, "model") ||
      typeof response.model !== "string" || response.model.trim() === "" ||
      !Object.hasOwn(response, "answers") || ids.length === 0 ||
      !hasExactKeys(response.answers, ids) || !validUsage(response.usage)) return false;
  // Reject missing, extra or malformed answers atomically; preserve valid
  // objects unchanged, including SDK-compatible additive metadata.
  return ids.every((id) => validJudgment(response.answers[id], questions[id]));
}
