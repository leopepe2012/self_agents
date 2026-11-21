import assert from 'node:assert/strict';
import test from 'node:test';
import { evaluateBrowserDecision } from './browser-decision-gate.js';

const fixture = (probabilities, choice='e12', presence=0.97) => ({
  candidates: [{id:'e12'}, {id:'e19'}],
  choice: {type:'choice', choice, confidence:0.8, probabilities},
  presence: {type:'noul', noul:presence},
  action:'navigate', snapshotAgeMs:500, round:0,
});
const clear = {e12:0.96,e19:0.02,none:0.02};
const ambiguous = {e12:0.52,e19:0.44,none:0.04};

test('strong bounded choice is READY but does not authorize execution', () => {
 const out=evaluateBrowserDecision(fixture(clear));
 assert.equal(out.status,'READY'); assert.equal(out.candidateId,'e12');
 assert.equal(out.executionAuthorized,false); assert.equal(out.requiresLiveDomCheck,true);
});
test('competing candidates require advisor', () => {
 const out=evaluateBrowserDecision(fixture(ambiguous));
 assert.equal(out.status,'NEED_ADVISOR'); assert.equal(out.candidateId,null);
 assert.ok(out.inspect.includes('inspect_competing_candidate_context'));
});
test('low presence confidence prevents READY even with high Choice probability', () => {
 assert.equal(evaluateBrowserDecision(fixture(clear,'e12',0.4)).status,'NEED_ADVISOR');
});
test('negative coverage and none choice abstain', () => {
 const out=evaluateBrowserDecision(fixture({e12:0.1,e19:0.04,none:0.86},'none',0.07));
 assert.equal(out.status,'ABSTAIN'); assert.equal(out.reason,'NO_MATCH');
});
test('one advisory re-choice maximum: uncertainty then abstain', () => {
 assert.equal(evaluateBrowserDecision({...fixture(ambiguous),round:1}).reason,'UNRESOLVED_AFTER_ADVISOR');
});
test('high impact actions abstain regardless of confidence', () => {
 for (const action of ['submit','delete','payment','upload','account_change','other'])
   assert.equal(evaluateBrowserDecision({...fixture(clear),action}).reason,'HIGH_IMPACT_ACTION');
});
test('stale and missing snapshot ages cannot be READY', () => {
 for (const age of [undefined,-1,30001,NaN])
   assert.equal(evaluateBrowserDecision({...fixture(clear),snapshotAgeMs:age}).reason,'STALE_OR_UNKNOWN_SNAPSHOT');
});
test('duplicate/invalid candidate IDs rejected', () => {
 for (const ids of [[{id:'e12'},{id:'e12'}],[{id:'none'},{id:'e12'}]])
  assert.equal(evaluateBrowserDecision({...fixture(clear),candidates:ids}).reason,'INVALID_CANDIDATES');
});
test('malformed choice distributions rejected', () => {
 const bads=[
  {e12:0.97,e19:0.97,none:0.02},
  {e12:0.9,e19:0.1},
  {e12:NaN,e19:0.1,none:0.1},
  {e12:0.8,e19:0.1,none:-0.1},
  {e12:0.96,e19:0.02,none:0.02,extra:0},
 ];
 for (const probabilities of bads)
  assert.equal(evaluateBrowserDecision({...fixture(clear),choice:{type:'choice',choice:'e12',confidence:0.8,probabilities}}).reason,'INVALID_CHOICE_DISTRIBUTION');
});
test('inconsistent winner and missing presence are rejected', () => {
 assert.equal(evaluateBrowserDecision({...fixture(clear),choice:{type:'choice',choice:'e19',confidence:0.8,probabilities:clear}}).reason,'INCONSISTENT_CHOICE');
 assert.equal(evaluateBrowserDecision({...fixture(clear),presence:null}).reason,'INVALID_PRESENCE');
});
test('a tie is not READY', () => {
 const out=evaluateBrowserDecision(fixture({e12:0.49,e19:0.49,none:0.02}));
 assert.equal(out.status,'NEED_ADVISOR');
});
