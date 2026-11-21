/** Pure advisory gate; never executes browser commands or grants authorization. */
export function evaluateBrowserDecision({ candidates, choice, presence, action, snapshotAgeMs, round = 0 }) {
  const limits = { minTop: 0.90, minMargin: 0.20, maxNone: 0.10, minPresence: 0.80, maxAgeMs: 30_000 };
  const result = (status, reason, metrics = null, candidateId = null, inspect = []) => ({
    status, reason, candidateId, metrics, inspect,
    requiresLiveDomCheck: true,
    executionAuthorized: false,
  });
  const highImpact = new Set(["submit", "delete", "payment", "upload", "account_change", "other"]);
  if (!Array.isArray(candidates) || candidates.length < 2 || candidates.length > 12 ||
      candidates.some(c => !c || typeof c.id !== "string" || !/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(c.id) || c.id === "none") ||
      new Set(candidates.map(c => c.id)).size !== candidates.length)
    return result("ABSTAIN", "INVALID_CANDIDATES");
  if (highImpact.has(action)) return result("ABSTAIN", "HIGH_IMPACT_ACTION");
  if (!["inspect", "navigate", "fill"].includes(action)) return result("ABSTAIN", "INVALID_ACTION_KIND");
  if (!Number.isFinite(snapshotAgeMs) || snapshotAgeMs < 0 || snapshotAgeMs > limits.maxAgeMs)
    return result("ABSTAIN", "STALE_OR_UNKNOWN_SNAPSHOT", null, null, ["refresh_snapshot"]);
  if (round !== 0 && round !== 1) return result("ABSTAIN", "INVALID_ROUND");
  const probs = choice?.probabilities;
  const ids = [...candidates.map(c => c.id), "none"];
  if (choice?.type !== "choice" || typeof choice.choice !== "string" ||
      !probs || typeof probs !== "object" || Array.isArray(probs) ||
      Object.keys(probs).length !== ids.length || 
      ids.some(id => !Object.hasOwn(probs, id) || !Number.isFinite(probs[id]) || probs[id] < 0 || probs[id] > 1) ||
      Math.abs(ids.reduce((s, id) => s + probs[id], 0) - 1) > 0.025 ||
      !ids.includes(choice.choice) || 
      typeof choice.confidence !== "number" || !Number.isFinite(choice.confidence) ||
      choice.confidence < 0 || choice.confidence > 1)
    return result("ABSTAIN", "INVALID_CHOICE_DISTRIBUTION");
  const sorted = ids.map(id => ({ id, p: probs[id] })).sort((a, b) => b.p - a.p);
  if (sorted[0].id !== choice.choice && Math.abs(sorted[0].p - probs[choice.choice]) > 1e-8)
    return result("ABSTAIN", "INCONSISTENT_CHOICE");
  const probPresent = presence?.noul;
  if (presence?.type !== "noul" || !Number.isFinite(probPresent) || probPresent < 0 || probPresent > 1)
    return result("ABSTAIN", "INVALID_PRESENCE");
  const pTop = sorted[0].p, margin = pTop - sorted[1].p;
  const metrics = {
    topCandidateId: sorted[0].id, pTop: Number(pTop.toFixed(4)), margin: Number(margin.toFixed(4)),
    pNone: Number(probs.none.toFixed(4)), pPresence: Number(probPresent.toFixed(4)),
  };
  if (probPresent < 0.30 && probs.none >= 0.50)
    return result("ABSTAIN", "NO_MATCH", metrics);
  const confident = choice.choice !== "none" && pTop >= limits.minTop &&
    margin >= limits.minMargin && probs.none <= limits.maxNone && probPresent >= limits.minPresence;
  if (confident) return result("READY", "HIGH_CONFIDENCE_CANDIDATE", metrics, choice.choice);
  if (round === 1) return result("ABSTAIN", "UNRESOLVED_AFTER_ADVISOR", metrics);
  const inspect = [];
  if (probPresent < limits.minPresence || probs.none > limits.maxNone || choice.choice === "none")
    inspect.push("verify_candidate_coverage");
  if (pTop < limits.minTop || margin < limits.minMargin)
    inspect.push("inspect_competing_candidate_context");
  return result("NEED_ADVISOR", "AMBIGUOUS_TARGETS", metrics, null, inspect);
}
