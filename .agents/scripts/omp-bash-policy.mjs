/** Bash rights of pinned external writers and the code reviewer, set in .omp/bash-policy.json.
 * A cooperative command check, not a sandbox. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getEnvironmentData, setEnvironmentData } from 'node:worker_threads';
import { physical } from './advisor-session.mjs';

const POLICY='.omp/bash-policy.json';
const LEVELS=['codegraph','inspect','full'];
const FALLBACK={planner:'codegraph',implementer:'codegraph',worker:'codegraph',tester:'full',code_reviewer:'inspect'};

// Each extension entry and worker loads its own copy of this module; the environment data
// gives them all the first snapshot. Null records an absent or unreadable file.
function snapshot() {
  const file=fileURLToPath(new URL('../../'+POLICY,import.meta.url));
  let raw=getEnvironmentData(file);
  if(raw===undefined) {
    try { raw=fs.readFileSync(file,'utf8'); } catch { raw=null; }
    setEnvironmentData(file,raw);
  }
  return raw;
}
function load(raw) {
  const invalid=cause=>({levels:FALLBACK,
    warning:`${POLICY} ${cause}, so every role has only its fallback bash rights; fix the file and restart OMP`});
  if(raw===null) return invalid('is missing or unreadable');
  let levels;
  try { levels=JSON.parse(raw); } catch { return invalid('is not valid JSON'); }
  const roles=Object.keys(FALLBACK);
  if(Object.keys(levels??{}).length!==roles.length || !roles.every(role=>Object.hasOwn(levels,role)))
    return invalid(`must name exactly ${roles.join(', ')}`);
  const wrong=roles.find(role=>role==='code_reviewer' ? levels[role]!=='inspect' : !LEVELS.includes(levels[role]));
  return wrong ? invalid(`has an invalid level for ${wrong}`) : {levels};
}
const {levels,warning}=load(snapshot());
/** Why the fallback rights apply; undefined with a valid policy. */
export const policyWarning=warning;
export const bashLevel=role=>levels[role];

export function bashRefusal(role,detail) {
  const reviewer=role==='code_reviewer', level=bashLevel(role);
  const rights=level==='codegraph' ? 'one literal CodeGraph query' : reviewer && warning ? 'Git inspection and pwd' :
    'one Git inspection, cat, head, tail, ls, wc, grep, rg, pwd or CodeGraph command';
  const remedy=warning ?? (reviewer ? `${POLICY} can set this role to no other level` :
    `to change the level, edit ${POLICY} and restart OMP`);
  return `${role} bash level ${level} allows only ${rights}${detail ? ` (${detail})` : ''}; ${remedy}`;
}

const requireInspect=(ok,message)=>{ if(!ok) throw Error(message); };
/** The tool fields of an `inspect` call. Throws the cause of a refusal. */
export function requireInspectFields(input,root,base) {
  const {command,i,timeout,pty,async,cwd,...rest}=input??{};
  requireInspect(typeof command==='string' && (i==null || typeof i==='string') && (timeout==null || Number.isFinite(timeout)) &&
    (pty==null || pty===false) && (async==null || async===false) && Object.values(rest).every(value=>value==null),
    'beside command only string i, finite timeout, false pty and async, and cwd are allowed');
  if(cwd==null) return;
  let inside=false;
  try {
    // Physical spellings, because path.relative folds case and would accept a sibling `REPO` of `repo`.
    const dir=physical(path.resolve(base,cwd));
    inside=fs.statSync(dir).isDirectory() && path.join(dir,path.sep).startsWith(path.join(physical(root),path.sep));
  } catch {}
  requireInspect(inside,'cwd must be a directory inside the checkout');
}

const views=new Set(['git','cat','head','tail','ls','wc','grep','rg','pwd']);
// Whole command as words of joined, unquoted fragments; `glob` marks an unquoted `*`.
function inspectWords(command) {
  const words=[];
  let word;
  for(const [,gap,single,double,bare,other] of
    command.matchAll(/( +)|'([^'\x00-\x1f\x7f]*)'|"([^"$`\\!\x00-\x1f\x7f]*)"|([\w./:@,+=~^%*-]+)|([^])/g)) {
    requireInspect(other===undefined,'no composition, redirection, expansion, escape or control character');
    if(gap) { word=undefined; continue; }
    if(!word) words.push(word={text:'',glob:false});
    word.text+=single??double??bare;
    word.glob||=Boolean(bare?.includes('*'));
  }
  return words;
}
// Git accepts unique abbreviations of long options. In a short cluster the letters that
// take a value end the options, so `git grep -eO` and `rg -tzig` stay allowed.
// `--textc` is the shortest abbreviation of --textconv; `--text` is another option.
// A remerge diff runs configured merge drivers, and `%G` the signature program; `%%G` is text.
const logOptions={long:['--output','--ext-diff'],
  other:/^--(?:textc|show-s|remerge|diff-merges=r|(?:format|pretty)=(?:[^%]|%[^])*?%[-+ ]?G)/};
const refusedOptions={
  git:{long:['--output','--ext-diff'],other:/^--textc/},
  log:logOptions,
  show:logOptions,
  grep:{long:['--open-files-in-pager','--ext-diff','--output'],other:/^--textc|^-[^-ABCefm]*O/},
  rg:{long:['--pre','--hostname-bin','--search-zip'],other:/^-[^-ABCEMTdefgjmrt]*z/},
};
// After any other option a `--` may be its value (`git grep -e --`), not the end of options.
// A letter with digits (`-U0`, `-M90%`) and `-ePATTERN` already hold their value.
const takesNoNextWord=/^(?:[^-].*|--[\w-]+=.*|-[Finpsuw]+|-[A-Za-z]?\d+%?|-e.+|--(?:stat|numstat|shortstat|name-only|name-status|cached|staged|no-index|oneline|patch|files|hidden|line-number|ignore-case|fixed-strings|files-with-matches)|)$/;
// `-Sfoo` and `-Gfoo` do too, but only here: in `git grep` and `rg` they may be a cluster.
const diffCommands=['diff','log','show'];
/** One Git inspection or view command. Throws the cause of a refusal. */
export function requireInspectView(command) {
  const name=/^\w+(?= |$)/.exec(command)?.[0];
  requireInspect(views.has(name) && (name!=='git' || isSafeInspectionBash(command)),'no allowed inspection command');
  const words=inspectWords(command);
  if(name!=='git' && name!=='rg') return;
  let at=1, sub=name;
  if(name==='git') {
    while(['--no-pager','-P'].includes(words[at].text)) at++;
    requireInspect(!words[at].text.startsWith('-'),`refused Git option ${words[at].text}`);
    sub=words[at++].text;
    requireInspect(words[at]?.text!=='--help','--help starts a viewer; use -h');
  }
  const refused=refusedOptions[sub] ?? refusedOptions.git;
  // `free`: this word is certainly no option value. `pattern`: it is certainly the value of `-e`.
  for(let free=true, pattern=false;at<words.length;at++) {
    const {text,glob}=words[at];
    if(text==='--' && free) return;
    requireInspect(!glob || !/^[-*]/.test(text),`${text} may expand into an option; quote it or put it after --`);
    if(pattern) { pattern=false; free=true; continue; }
    const flag=text.split('=',1)[0];
    const remerge=refused===logOptions && words[at-1].text==='--diff-merges' && text.startsWith('r');
    requireInspect(!(flag.length>2 && refused.long.some(option=>option.startsWith(flag))) && !refused.other.test(text) && !remerge,
      `refused option ${text}`);
    pattern=free && text==='-e' && (sub==='grep' || sub==='rg');
    free=takesNoNextWord.test(text) || (diffCommands.includes(sub) && /^-[SG]./.test(text));
  }
}

const SAFE_GIT_SUBCOMMANDS = new Set([
  "diff",
  "grep",
  "log",
  "ls-files",
  "merge-base",
  "name-rev",
  "rev-parse",
  "show",
  "status",
]);

function shellWords(command) {
  return String(command)
    .trim()
    .split(/\s+/)
    .filter(Boolean);
}

export function isSafeInspectionBash(command) {
  const raw = String(command ?? "").trim();
  if (!raw) return false;

  // Fail closed for composition, redirection, substitution, and multiline
  // commands. Protected roles have read/grep/glob tools for composition.
  if (/[\n\r;&|<>]/.test(raw) || /\$\(|`/.test(raw)) return false;

  if (raw === "pwd") return true;

  const words = shellWords(raw);
  if (words[0] !== "git") return false;

  // Permit common global git options before the subcommand, without trying to
  // implement a full git parser. Options that require a following value are
  // handled explicitly.
  let index = 1;
  while (index < words.length && words[index].startsWith("-")) {
    const option = words[index];
    if (option === "-C" || option === "--git-dir" || option === "--work-tree") {
      index += 2;
    } else if (
      option.startsWith("--git-dir=") ||
      option.startsWith("--work-tree=") ||
      option === "--no-pager" ||
      option === "--paginate" ||
      option === "-P"
    ) {
      index += 1;
    } else {
      return false;
    }
  }

  const subcommand = words[index];
  return SAFE_GIT_SUBCOMMANDS.has(subcommand);
}

export function isAllowedWorkerBash(command, workspace) {
  let raw = String(command ?? "").trim();
  // The live gate verifies the physical cwd. Inspect the remaining command
  // independently; a cwd prefix cannot widen the compile/inspection allowlist.
  if(workspace) {
    const prefix=`cd "${workspace}" &&`;
    if(!raw.startsWith(prefix) || /[$"`\r\n]/.test(workspace)) return false;
    raw=raw.slice(prefix.length).trim();
  }
  if (!raw || /[\n\r;&|<>`]/.test(raw) || /\$\(/.test(raw)) return false;
  if (/(?:--output(?:=|\s)|--ext-diff|--pre(?:=|\s)|--pre-glob|--exec-path)/.test(raw)) return false;
  if (isSafeInspectionBash(raw)) return true;
  const words = shellWords(raw);
  if (["rg", "grep", "cat", "head", "tail", "ls", "wc", "pwd"].includes(words[0])) {
    return !words.some((arg, index) => index > 0 && arg.startsWith("-") && !["-n", "-l", "--files", "--fixed-strings", "-F"].includes(arg));
  }
  // Bounded build commands can run project hooks; filesystem isolation is
  // still a separate concern and the parent must review the actual delta.
  if (["mvn", "./mvnw"].includes(words[0])) {
    return words.includes("compile") && words.slice(1).every(arg => ["-q", "-DskipTests", "-DskipTests=true", "compile"].includes(arg));
  }
  if (words[0] === "node") return words.length === 3 && words[1] === "--check" && !words[2].startsWith("-");
  return false;
}
