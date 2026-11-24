import assert from "node:assert/strict";
import test from "node:test";
import { isValidCoreResponse } from "./response-integrity.js";

const choiceQuestion = { type: "choice", criteria: { a: null, b: null } };
const noulQuestion = { type: "noul" };
const scoreQuestion = { type: "score", criteria: ["low", "mid", "high"] };
const choice = { type: "choice", choice: "a", confidence: 0.2, probabilities: { a: 0.4, b: 0.6 } };
const noul = { type: "noul", noul: 0.4 };
const score = {
  type: "score", score: 1.2, confidence: 0.1,
  legend: { "0": "low", "1": "mid", "2": "high" },
  probabilities: { "0": 0.2, "1": 0.4, "2": 0.4 },
};
const envelope = (answers, usage = { input_tokens: null, output_tokens: 2 }) =>
  ({ model: "jev-test", answers, usage });
const valid = (answer, question) => isValidCoreResponse(envelope({ q: answer }), { q: question });

test("accepts documented Choice, Noul and fractional Score without semantic confidence or ranking gates", () => {
  assert.equal(valid(choice, choiceQuestion), true);
  assert.equal(valid(noul, noulQuestion), true);
  assert.equal(valid(score, scoreQuestion), true);
  assert.equal(valid({ ...noul, noul: 0 }, noulQuestion), true);
  assert.equal(valid({ ...noul, noul: 1 }, noulQuestion), true);
  assert.equal(valid({ ...score, score: 2 }, scoreQuestion), true);
});

test("rejects unusable response containers and model metadata", () => {
  for (const response of [
    null, undefined, [], "text", 42, {}, { model: "m" },
    { model: "", answers: { q: choice } }, { model: " ", answers: { q: choice } },
    { model: 5, answers: { q: choice } }, envelope(null), envelope([]), envelope("bad"),
  ]) assert.equal(isValidCoreResponse(response, { q: choiceQuestion }), false);
  assert.equal(isValidCoreResponse(envelope({}), {}), false);
});

test("requires exact own question IDs and rejects any invalid answer in a batch", () => {
  const questions = { a: choiceQuestion, b: noulQuestion };
  for (const answers of [
    { a: choice }, { a: choice, b: noul, extra: noul }, { a: choice, b: null },
    { a: choice, b: choice }, { a: choice, b: { type: "noul", noul: 2 } },
    Object.assign(Object.create({ b: noul }), { a: choice }),
  ]) assert.equal(isValidCoreResponse(envelope(answers), questions), false);
  assert.equal(isValidCoreResponse(envelope({ b: noul, a: choice }), questions), true);
  const special = JSON.parse('{"__proto__":{"type":"noul","noul":0.4}}');
  assert.equal(isValidCoreResponse(envelope(special), { ["__proto__"]: noulQuestion }), true);
});

test("requires Choice label, confidence and exact probability keys with valid mass", () => {
  for (const answer of [
    { ...choice, choice: "other" }, { ...choice, choice: 1 },
    { ...choice, confidence: undefined }, { ...choice, confidence: -0.1 },
    { ...choice, probabilities: null }, { ...choice, probabilities: [0.4, 0.6] },
    { ...choice, probabilities: { a: 1 } }, { ...choice, probabilities: { a: 0.4, b: 0.6, c: 0 } },
    { ...choice, probabilities: { a: "0.4", b: 0.6 } },
    { ...choice, probabilities: { a: -0.1, b: 1.1 } },
    { ...choice, probabilities: { a: 0, b: 0 } },
    { ...choice, probabilities: { a: 0.6, b: 0.6 } },
    { ...choice, probabilities: Object.assign(Object.create({ b: 0.6 }), { a: 0.4 }) },
  ]) assert.equal(valid(answer, choiceQuestion), false);
  assert.equal(valid({ ...choice, probabilities: { a: 0.39, b: 0.6 } }, choiceQuestion), true);
  assert.equal(valid({ ...choice, probabilities: { a: 0.36, b: 0.6 } }, choiceQuestion), false);
});

test("requires documented Noul field and finite probability; no legacy aliases", () => {
  for (const value of [undefined, null, "0.4", -0.1, 1.1, NaN, Infinity, -Infinity]) {
    assert.equal(valid({ type: "noul", noul: value }, noulQuestion), false);
  }
  assert.equal(valid({ type: "noul", probability: 0.4, true: 0.4, false: 0.6 }, noulQuestion), false);
});

test("requires numeric Score, confidence, indexed legend and exact numeric probability map", () => {
  for (const answer of [
    { ...score, score: "mid" }, { ...score, score: -0.1 }, { ...score, score: 2.1 },
    { ...score, score: NaN }, { ...score, score: Infinity }, { ...score, confidence: null },
    { ...score, legend: null }, { ...score, legend: ["low", "mid", "high"] },
    { ...score, legend: { "0": "low", "1": "mid" } },
    { ...score, legend: { "0": "low", "1": "mid", "2": true } },
    { ...score, probabilities: { low: 0.2, mid: 0.4, high: 0.4 } },
    { ...score, probabilities: { "0": 0.2, "1": 0.8 } },
    { ...score, probabilities: { "0": 0.2, "1": 0.4, "2": Infinity } },
    { ...score, probabilities: { "0": 0.1, "1": 0.2, "2": 0.3 } },
  ]) assert.equal(valid(answer, scoreQuestion), false);
  assert.equal(valid({ ...score, legend: { "0": "high", "1": "mid", "2": "low" } }, scoreQuestion), false);
  const structuredQuestion = { type: "score", criteria: [null, ["mid"], { label: "high", rank: 2 }] };
  assert.equal(valid({ ...score, legend: { "0": null, "1": ["mid"], "2": { rank: 2, label: "high" } } }, structuredQuestion), true);
  assert.equal(valid({ ...score, legend: { "0": null, "1": ["mid"], "2": { rank: 1, label: "high" } } }, structuredQuestion), false);
});

test("preserves valid raw responses and additive metadata without normalization", () => {
  const result = envelope({ q: { ...choice, extra: { note: "raw" }, probabilities: { a: 0.39, b: 0.6 } } });
  const before = JSON.stringify(result);
  assert.equal(isValidCoreResponse(result, { q: choiceQuestion }), true);
  assert.equal(JSON.stringify(result), before);
  assert.equal(isValidCoreResponse({ model: "m", answers: { q: choice } }, { q: choiceQuestion }), true);
  assert.equal(isValidCoreResponse(envelope({ q: choice }, null), { q: choiceQuestion }), true);
});

test("rejects malformed supplied usage metadata while preserving nullable token counts", () => {
  for (const usage of [
    [], "unknown", {}, { input_tokens: 1 },
    { input_tokens: -1, output_tokens: 2 }, { input_tokens: 1.5, output_tokens: 2 },
    { input_tokens: "1", output_tokens: 2 }, { input_tokens: 1, output_tokens: Infinity },
  ]) assert.equal(isValidCoreResponse(envelope({ q: choice }, usage), { q: choiceQuestion }), false);
  assert.equal(isValidCoreResponse(envelope({ q: choice }, { input_tokens: 0, output_tokens: null }), { q: choiceQuestion }), true);
});
