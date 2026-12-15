#!/usr/bin/env python3
"""Check capability decisions against planned paths, verified deltas, or Git history."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.dont_write_bytecode = True

DOMAIN = "docs/domain/"
INDEX = DOMAIN + "index.md"
UNIT_SCHEDULE_CONTRACT = "knowledge-staging-schedule/v2"
TARGETS = "knowledge_targets"
RATIONALES = "no_knowledge_rationale"
UNMAPPED = "unmapped"
MODES = ("plan", "result", "complete", "stale", "status", "prospective", "intent", "reconcile", "baseline")
CAPABILITY_ID = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")
DIGEST = re.compile(r"[0-9a-fA-F]{64}")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
FIELD = re.compile(r"([a-z_]+):(?:[ \t]+(.*))?")
QUOTED = re.compile(r'''"(?:[^"\\]|\\.)*"|'(?:[^']|'')*' ''', re.VERBOSE)
COMMENT = re.compile(r"(?:^|\s+)#.*$")
LINK = re.compile(r'''(?<!!)(?<!\\)\[[^\]\n]+\]\(\s*(<[^>\n]+>|[^\s()]+)(?:\s+(?:"[^"\n]*"|'[^'\n]*'))?\s*\)''')


class CheckError(Exception):
    def __init__(self, code: str, detail: str, path: str | None = None, *, exit_code: int = 2):
        super().__init__(detail)
        self.code = code
        self.path = path
        self.exit_code = exit_code


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise CheckError("input_unreadable", message)


@dataclass(frozen=True)
class Row:
    doc: str
    sources: tuple[re.Pattern[str], ...]
    source_globs: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        return bool(self.doc and self.sources)

    def matches(self, path: str) -> bool:
        return any(glob.fullmatch(path) for glob in self.sources)


@dataclass(frozen=True)
class Target:
    doc: str
    operation: str


def finding(code: str, detail: str, capability: str | None = None, path: str | None = None) -> dict:
    return {"code": code, "capability": capability, "path": path, "detail": detail}


def relative_posix(path: str) -> bool:
    return not re.search(r"[\\:\x00-\x1f\x7f]", path) and all(
        part not in ("", ".", "..") for part in path.split("/")
    )


def workspace_path(root: Path, relative: str | None, what: str) -> Path:
    if not relative or not relative_posix(relative):
        raise CheckError("input_unreadable", f"{what} needs a workspace-relative POSIX path", relative)
    try:
        resolved = (root / relative).resolve()
        if resolved.is_relative_to(root):
            return resolved
    except (OSError, RuntimeError) as exc:
        raise CheckError("input_unreadable", f"Cannot resolve {what}: {exc}", relative) from exc
    raise CheckError("input_unreadable", f"{what} resolves outside the root", relative)


def file_exists(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def read_text(path: Path, relative: str) -> str:
    try:
        if file_exists(path):
            return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise CheckError("input_unreadable", f"Cannot read {relative}: {exc}", relative) from exc
    raise CheckError("input_unreadable", "Expected a readable file", relative)


def is_domain_doc(path: str) -> bool:
    return path.startswith(DOMAIN) and path != INDEX


def fenced_parts_with_offsets(text: str):
    """Yield (lines, closed, first content line) in original document order."""
    lines=[]
    delimiter=""
    fence_indent=0
    start=1
    for number,line in enumerate(text.splitlines(),1):
        match=FENCE.fullmatch(line)
        if not delimiter and match and not (match[1][0]=="`" and "`" in match[2]):
            yield lines,None,start
            lines=[]
            delimiter=match[1]
            fence_indent=match.start(1)
            start=number+1
        elif delimiter and match and match[1].startswith(delimiter) and not match[2].strip():
            yield lines,True,start
            lines=[]
            delimiter=""
            start=number+1
        else:
            indent=len(line)-len(line.lstrip(" "))
            lines.append(line[min(indent,fence_indent):] if delimiter else line)
    yield lines,False if delimiter else None,start


def fenced_parts(text: str):
    """Yield (text lines, fence closed), with None for unfenced Markdown."""
    for lines,closed,_ in fenced_parts_with_offsets(text):
        yield lines,closed

def unquote_cell(cell: str) -> str:
    cell = cell.strip()
    if cell.startswith("`") and cell.endswith("`") and cell.count("`") == 2:
        return cell[1:-1].strip()
    return cell


def cells(line: str) -> list[str]:
    line = line.strip()
    if "|" not in line:
        return []
    return [unquote_cell(cell) for cell in line.removeprefix("|").removesuffix("|").split("|")]


def compile_glob(glob: str) -> re.Pattern[str]:
    if not relative_posix(glob.removesuffix("/")) or "***" in glob or "`" in glob:
        raise ValueError(f"Invalid source glob: {glob!r}")
    if glob.endswith("/"):
        glob += "**"
    tokens = re.split(r"(\*\*/|\*\*|\*|\?)", glob)
    pattern = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(pattern[token] if token in pattern else re.escape(token) for token in tokens), re.S)


def parse_index(text: str, root: Path) -> dict[str, Row]:
    rows = {}
    docs = set()
    found_table = False
    inside = False
    try:
        for lines, closed in fenced_parts(text):
            if closed is not None:
                inside = False
                continue
            table_lines = iter(lines)
            for line in table_lines:
                columns = cells(line)
                if columns == ["Capability", "Doc", "Sources"]:
                    separator = cells(next(table_lines, ""))
                    if found_table or len(separator) != 3 or not all(
                        re.fullmatch(r":?-+:?", cell) for cell in separator
                    ):
                        raise ValueError("Expected exactly one Capability, Doc, Sources table")
                    found_table = inside = True
                    continue
                if not columns:
                    inside = False
                if not inside:
                    continue
                if len(columns) != 3:
                    raise ValueError("Each capability row needs three cells")
                capability, doc, raw_sources = columns
                if not CAPABILITY_ID.fullmatch(capability) or capability == UNMAPPED or capability in rows:
                    raise ValueError(f"Invalid or duplicate capability: {capability!r}")
                if doc:
                    if not is_domain_doc(doc) or not doc.endswith(".md") or doc in docs:
                        raise ValueError(f"Invalid or duplicate capability doc: {doc!r}")
                    workspace_path(root, doc, "Index doc")
                    docs.add(doc)
                globs = tuple(unquote_cell(glob) for glob in raw_sources.split(",")) if raw_sources else ()
                rows[capability] = Row(doc, tuple(compile_glob(glob) for glob in globs), globs)
        if not found_table:
            raise ValueError("Missing Capability, Doc, Sources table")
    except (ValueError, CheckError) as exc:
        raise CheckError("index_malformed", str(exc), INDEX, exit_code=1) from exc
    return rows


def scalar(value: str, *, flow: bool = False) -> tuple[str, str]:
    value = value.lstrip()
    if value.startswith(("'", '"')):
        match = QUOTED.match(value)
        if not match:
            raise ValueError("Unclosed quoted scalar")
        literal = match[0]
        parsed = json.loads(literal) if literal[0] == '"' else literal[1:-1].replace("''", "'")
        remainder = value[match.end():]
    else:
        end = re.search(r"(?:^|\s+)#|[,\]]" if flow else r"(?:^|\s+)#", value)
        parsed = (value[:end.start()] if end else value).rstrip()
        remainder = value[end.start():] if end else ""
        if (parsed.startswith(("[", "{", "&", "*", "!", ">", "|", "@", "`"))
                or re.search(r":(?:\s|$)", parsed) or parsed.lower() in ("null", "~")):
            raise ValueError("Expected a plain or quoted scalar")
    if not parsed.strip() or any(char in parsed for char in "\r\n\0"):
        raise ValueError("Expected a nonblank single-line scalar")
    return parsed, remainder


def mapping_field(line: str) -> tuple[str, str]:
    match = FIELD.fullmatch(line)
    if not match:
        raise ValueError("Expected a flat mapping field")
    return match[1], match[2] or ""


def parse_fields(lines: list[str], allowed: tuple[str, ...] = (TARGETS, RATIONALES)) -> dict[str, list[dict[str, str]]]:
    sections = {}
    items = None
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        body = line[indent:]
        entry = re.fullmatch(r"-(?:( +)(.*))?", body)
        if not indent and not entry:
            if items == []:
                raise ValueError("A bare declaration key needs block list entries")
            key, value = mapping_field(body)
            if key not in allowed or key in sections:
                raise ValueError(f"Unknown or repeated declaration key: {key}")
            value = COMMENT.sub("", value).strip()
            if value and not re.fullmatch(r"\[\s*\]", value):
                raise ValueError(f"{key} must be a list")
            sections[key] = []
            items = sections[key] if not value else None
            start = continuation = None
        elif items is not None and entry and (start is None or indent == start):
            start = indent
            continuation = indent + 1 + len(entry[1]) if entry[2] else None
            item = {}
            items.append(item)
            if entry[2] and not entry[2].startswith("#"):
                key, value = mapping_field(entry[2])
                item[key] = value
        elif items and indent > start and (continuation is None or indent == continuation):
            continuation = indent
            key, value = mapping_field(body)
            if key in item:
                raise ValueError(f"Repeated mapping field: {key}")
            item[key] = value
        else:
            raise ValueError("Expected an indented flat list item")
    if items == []:
        raise ValueError("A bare declaration key needs block list entries")
    return sections


def has_tasks(value: str) -> bool:
    if not value.startswith("["):
        return False
    rest = value[1:].lstrip()
    count = 0
    while rest and not rest.startswith("]"):
        _, rest = scalar(rest, flow=True)
        rest = rest.lstrip()
        count += 1
        if not rest.startswith(","):
            break
        rest = rest[1:].lstrip()
    return count > 0 and rest.startswith("]") and not COMMENT.sub("", rest[1:]).strip()


def parse_declaration(text: str, path: str) -> tuple[dict[str, Target], dict[str, str]]:
    blocks = [(lines, closed) for lines, closed in fenced_parts(text) if closed is not None and
              next((line.strip() for line in lines if line.strip()), "").startswith(TARGETS + ":")]
    if not blocks:
        raise CheckError("declaration_missing", "No fenced knowledge declaration", path, exit_code=1)
    targets = {}
    rationales = {}
    try:
        if len(blocks) != 1 or not blocks[0][1]:
            raise ValueError("Expected exactly one closed knowledge declaration block")
        sections = parse_fields(blocks[0][0])
        for section, fields in ((TARGETS, {"doc", "capability", "operation", "tasks"}),
                                (RATIONALES, {"capability", "code", "note"})):
            for item in sections.get(section, []):
                if item.keys() != fields:
                    raise ValueError(f"Wrong fields in {section}")
                values = {}
                for key, value in item.items():
                    if key == "tasks":
                        if not has_tasks(value):
                            raise ValueError("Expected a nonempty tasks flow list")
                    else:
                        values[key], rest = scalar(value)
                        if COMMENT.sub("", rest).strip():
                            raise ValueError(f"Unexpected content after {key}")
                capability = values["capability"]
                if not CAPABILITY_ID.fullmatch(capability) or capability in targets or capability in rationales:
                    raise ValueError(f"Invalid or repeated capability: {capability!r}")
                if section == TARGETS:
                    operation = values["operation"]
                    if capability == UNMAPPED or operation not in ("create", "update"):
                        raise ValueError("Invalid target capability or operation")
                    targets[capability] = Target(values["doc"], operation)
                else:
                    code = values["code"]
                    if code not in (("no_capability",) if capability == UNMAPPED else
                                    ("no_behavior_change", "docs_still_accurate")):
                        raise ValueError(f"Invalid rationale code for {capability}: {code}")
                    rationales[capability] = code
        if TARGETS not in sections or not (targets or rationales):
            raise ValueError("Declare at least one target or rationale")
    except ValueError as exc:
        raise CheckError("declaration_malformed", str(exc), path, exit_code=1) from exc
    return targets, rationales


def plan_findings(root: Path, rows: dict[str, Row], targets: dict[str, Target], rationales: dict[str, str],
                  paths: set[str], doc_paths: dict[str, Path]) -> list[dict]:
    findings = []
    introduces_row = False
    for capability, target in targets.items():
        row = rows.get(capability)
        path = doc_paths[capability]
        if not is_domain_doc(target.doc) or not target.doc.endswith(".md"):
            findings.append(finding("target_outside_docs_domain", "Use a capability Markdown doc below docs/domain/",
                                    capability, target.doc))
        if row and row.complete:
            if row.doc != target.doc:
                findings.append(finding("target_doc_mismatch", f"Index names {row.doc}", capability, target.doc))
        else:
            introduces_row = True
            if INDEX not in paths:
                findings.append(finding("index_row_not_planned", "Plan to add or complete the index row",
                                        capability, INDEX))
        exists = file_exists(path)
        if target.operation == "create" and exists:
            findings.append(finding("create_existing_doc", "Target already exists", capability, target.doc))
        elif target.operation == "update" and not exists:
            findings.append(finding("update_missing_doc", "Target does not exist", capability, target.doc))
    for capability, code in rationales.items():
        row = rows.get(capability)
        if row is None and capability != UNMAPPED:
            findings.append(finding("unknown_capability", "Rationale does not name an index row", capability, INDEX))
        elif code == "docs_still_accurate" and (not row.complete or not file_exists(root / row.doc)):
            findings.append(finding("rationale_doc_missing", "Rationale requires a complete row and an existing doc",
                                    capability, row.doc or None))
    for path in paths:
        capabilities = capabilities_for(path, rows, targets)
        for capability in capabilities.difference(targets, rationales):
            findings.append(finding("capability_uncovered", "Planned path needs a capability decision", capability, path))
        if not capabilities and not path.startswith(DOMAIN) and UNMAPPED not in rationales and not introduces_row:
            findings.append(finding("path_unmapped_uncovered", "Plan a capability or an unmapped rationale", path=path))
    return findings


def capabilities_for(path: str, rows: dict[str, Row], targets: dict[str, Target]) -> set[str]:
    if is_domain_doc(path):
        return {cap for cap, row in rows.items() if row.doc == path} | {
            cap for cap, target in targets.items() if target.doc == path
        }
    return {cap for cap, row in rows.items() if row.matches(path)}


def git(root: Path, *args: str, allowed: tuple[int, ...] = (0,),
        code: str = "git_unavailable", input: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    try:
        result = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", *args], cwd=root, capture_output=True, check=False,
            input=input,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_LITERAL_PATHSPECS": "0"},
        )
    except OSError as exc:
        raise CheckError("git_unavailable", str(exc)) from exc
    if result.returncode not in allowed:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise CheckError(code, detail or f"git {args[0]} exited {result.returncode}")
    return result


def require_git_root(root: Path) -> None:
    if git(root, "rev-parse", "--show-prefix").stdout.strip():
        raise CheckError("git_unavailable", "Root must be the top level of a Git worktree")


def git_paths(output: bytes) -> list[str]:
    return [os.fsdecode(path) for path in output.split(b"\0") if path]


def tracked_delta(root: Path, head: str, *, strict: bool = False) -> set[str]:
    # Git can run external clean filters even with --no-ext-diff. Refuse evidence
    # that needs one rather than run it or compare the unfiltered bytes instead.
    keys = git(root, "config", "--null", "--name-only", "--get-regexp",
               r"^filter\..*\.(clean|process)$", allowed=(0, 1)).stdout
    drivers = sorted({key.rsplit(".", 1)[0] for key in git_paths(keys)})
    options = [arg for driver in drivers for setting in ("clean=", "process=", "required=true")
               for arg in ("-c", f"{driver}.{setting}")]
    # Numstat filters out stat- and mode-only updates. Raw status preserves empty adds/deletes.
    # Unlike porcelain diff, diff-index does not refresh and rewrite the index.
    if strict and os.name != "nt":
        options += ["-c", "core.filemode=true"]
    records = iter(git_paths(git(root, *options, "diff-index", "--raw", "--numstat", "--no-renames",
                                 "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
                                 "-z", head, "--").stdout))
    candidates = set()
    for record in records:
        if record.startswith(":"):
            path = next(records)
            modes = record.split(" ", 2)[:2]
            if record[-1] in "ADTU" or (strict and modes[0].lstrip(":") != modes[1]):
                candidates.add(path)
        else:
            added, deleted, path = record.split("\t", 2)
            if (added, deleted) != ("0", "0"):
                candidates.add(path)
    return candidates


def changed_paths(root: Path, path: str | None) -> set[str]:
    text = read_text(workspace_path(root, path, "Baseline"), path)
    try:
        data = json.loads(text)
        head, hashes = data["head"], data["hashes"]
        if not isinstance(head, str) or not head.strip() or "\0" in head or not isinstance(hashes, dict):
            raise ValueError("Expected a commit head and a path-to-sha256 hashes object")
        if not all(isinstance(digest, str) and DIGEST.fullmatch(digest) for digest in hashes.values()):
            raise ValueError("Baseline hashes must be sha256 hex strings")
    except (ValueError, TypeError, KeyError) as exc:
        raise CheckError("baseline_unusable", str(exc), path) from exc
    require_git_root(root)
    head = git(root, "rev-parse", "--verify", "--end-of-options", f"{head}^{{commit}}",
               code="baseline_unusable").stdout.decode("ascii").strip()
    candidates = tracked_delta(root, head)
    candidates.update(git_paths(git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout))
    changed = set()
    for name in {candidate.removesuffix("/") for candidate in candidates}.union(hashes):
        if not relative_posix(name):
            raise CheckError("input_unreadable", "Delta path needs a workspace-relative POSIX path", name)
        if name in hashes:
            target = root / name
            regular = False
            try:
                # A parent replaced by a symlink or junction must not redirect a baseline read.
                for parent in reversed(target.parents[:name.count("/")]):
                    entry = parent.lstat()
                    if (not stat.S_ISDIR(entry.st_mode)
                            or (os.name == "nt" and entry.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT)):
                        break
                else:
                    regular = stat.S_ISREG(target.lstat().st_mode)
            except (FileNotFoundError, NotADirectoryError):
                pass
            if regular:
                # Baseline hashes include dirty paths now clean against HEAD.
                with target.open("rb") as handle:
                    if hashlib.file_digest(handle, "sha256").hexdigest() == hashes[name].lower():
                        continue
        changed.add(name)
    return changed



BASELINE_V2 = "knowledge-baseline/v2"


def strict_candidates(root: Path, head: str) -> set[str]:
    # Hidden index flags make Git's negative delta unreliable. Refuse them rather
    # than scan all file contents, change index flags, or silently accept a gap.
    sparse = git(root, "config", "--bool", "--get", "core.sparseCheckout", allowed=(0, 1)).stdout.strip()
    if sparse == b"true":
        raise CheckError("baseline_index_unverified", "Sparse checkout is unsupported for v2 comparison")
    for item in git_paths(git(root, "ls-files", "-v", "-z").stdout):
        if len(item) < 3 or item[1] != " " or item[0] != "H":
            raise CheckError("baseline_index_unverified", "Hidden or unmerged Git index entry; repair before v2 comparison", item[2:])
    candidates = tracked_delta(root, head, strict=True)
    candidates.update(git_paths(git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout))
    return candidates

def no_classification(path: str | None = None):
    """Inactive classifier: every error keeps its raw type and identity."""
    return contextlib.nullcontext()

def live_observation(output: dict | None = None):
    """Classifier for the live workspace reads of a verified S observation (core opt-in only).

    Wrap only an operation that reads the live workspace. A checker error keeps its code, detail, path, exit
    code and cause; a raw `OSError`/`UnicodeDecodeError` becomes `input_unreadable` with the original detail and
    cause. Either way `observation` copies the findings/pending rows collected so far from `output` (empty
    before any), unless an inner classification already set it. Origin comes from this call site, never from
    the error's code, text or traceback; request, authority and evidence-admission reads stay outside it.
    """
    def attach(error: CheckError) -> None:
        if getattr(error, "observation", None) is None:
            facts = output or {}
            error.observation = {"findings": list(facts.get("findings", ())), "pending": list(facts.get("pending", ()))}

    @contextlib.contextmanager
    def classify(path: str | None = None):
        try:
            yield
        except CheckError as exc:
            attach(exc)
            raise
        except (OSError, UnicodeDecodeError) as exc:
            error = CheckError("input_unreadable", str(exc), path)
            attach(error)
            raise error from exc

    return classify

def baseline_entry(root: Path, path: str) -> dict | None:
    # Nonregular entries (including symlinks, gitlinks/nested worktrees and
    # junctions) are not safe byte evidence. Fail closed when encountered.
    target = optional_regular_path(root, path)
    if target is None:
        return None
    with target.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"sha256": digest, "mode": stat.S_IMODE(target.lstat().st_mode)}


def normalize_control_frontier(snapshot: dict, controls: dict | None, frontier: dict | None = None) -> dict:
    """Keep the pinned sparse membership when comparing an existing digest.

    Legacy digest-only pins cannot be upgraded by adding clean controls. Their
    immutable dispatch baseline supplies membership; bytes/mode remain pinned.
    """
    if not controls:
        return snapshot
    entries=dict(snapshot["entries"])
    for path,control in controls.items():
        if control["kind"]=="ignored_runtime":
            continue
        if path in entries and entries[path]!=control["entry"]:
            scope_error("Snapshot control content or mode differs from approved identity",path)
        if frontier is None or path in frontier["entries"]:
            entries[path]=control["entry"]
        else:
            entries.pop(path,None)
    return {**snapshot,"entries":entries}


def capture_v2_baseline(root: Path, *, controls: dict | None = None, frontier: dict | None = None) -> dict:
    require_git_root(root)
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}").stdout.decode("ascii").strip()
    entries = {path: baseline_entry(root, path) for path in sorted(strict_candidates(root, head))}
    if controls:
        verify_scope_controls(root,{"controls":controls})
    if git(root, "rev-parse", "--verify", "HEAD^{commit}").stdout.decode("ascii").strip() != head:
        raise CheckError("baseline_unusable", "HEAD changed during capture")
    if frontier is not None and "entries" not in frontier:
        frontier=evidence_json(root,frontier["ref"],frontier["sha256"])
    return normalize_control_frontier({"contract": BASELINE_V2, "head": head, "entries": entries},controls,frontier)


def baseline_matches(root: Path, baseline: dict, controls: dict | None = None) -> bool:
    """Only verified content-stable controls may move across a sparse frontier."""
    current=capture_v2_baseline(root,controls=controls)
    if controls:
        baseline={**baseline,"entries":dict(baseline["entries"])}
        for path,item in controls.items():
            if item["kind"]!="ignored_runtime" and path not in baseline["entries"]:
                baseline["entries"][path]=item["entry"]
    return current==baseline


def changed_paths_v2(root: Path, ref: str, *, controls: dict | None = None, live=no_classification) -> set[str]:
    """Paths whose live bytes/mode differ from the v2 baseline; `live` classifies only the non-control candidate reads."""
    raw = evidence_bytes(root, ref)
    data = strict_json(raw, ref, "baseline_unusable")
    if (not isinstance(data, dict) or set(data) != {"contract", "head", "entries"}
            or data["contract"] != BASELINE_V2
            or not isinstance(data["head"], str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", data["head"])
            or not isinstance(data["entries"], dict)):
        raise CheckError("baseline_unusable", "Expected knowledge-baseline/v2; do not retrofit a prior capture", ref)
    entries = data["entries"]
    for path, entry in entries.items():
        if (not relative_posix(path) or (entry is not None and
                (not isinstance(entry, dict) or set(entry) != {"sha256", "mode"}
                 or not isinstance(entry["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
                 or type(entry["mode"]) is not int or not 0 <= entry["mode"] <= 0o7777))):
            raise CheckError("baseline_unusable", "Invalid v2 baseline entry", path)
    if controls:
        verify_scope_controls(root,{"controls":controls})
    require_git_root(root)
    head = git(root, "rev-parse", "--verify", "--end-of-options", data["head"] + "^{commit}",
               code="baseline_unusable").stdout.decode("ascii").strip()
    candidates = strict_candidates(root, head)
    changed = set()
    for path in candidates | entries.keys():
        # Verified controls are admission evidence, not a live candidate observation.
        with (no_classification if controls and path in controls else live)(path):
            actual = baseline_entry(root, path)
        if path not in entries or actual != entries[path]:
            if (controls and path in controls and path not in entries
                    and actual == controls[path].get("entry")):
                continue
            changed.add(path)
    return changed


def result_findings(changed: set[str], rows: dict[str, Row], targets: dict[str, Target],
                    rationales: dict[str, str]) -> tuple[list[dict], list[dict]]:
    findings, deviations = [], []
    for path in changed:
        capabilities = capabilities_for(path, rows, targets)
        uncovered = capabilities.difference(targets, rationales)
        if is_domain_doc(path):
            for capability in uncovered if capabilities else {None}:
                findings.append(finding("doc_capability_undeclared", "Changed doc needs a capability decision",
                                        capability, path))
            deviations.extend({"capability": capability, "doc": path} for capability in capabilities.intersection(rationales))
        else:
            for capability in uncovered:
                findings.append(finding("capability_undeclared", "Changed path needs a capability decision",
                                        capability, path))
    return findings, sorted(deviations, key=lambda item: (item["capability"], item["doc"]))


def history_link(text: str, doc: Path, folder: Path) -> bool:
    for match in LINK.finditer(text):
        try:
            url = urlsplit(match[1].removeprefix("<").removesuffix(">"))
            relative = unquote(url.path)
            if (url.scheme or url.netloc or not relative or relative.startswith("/")
                    or re.search(r"[\\:\x00-\x1f\x7f]", relative)):
                continue
            if (doc.parent / relative).resolve().is_relative_to(folder):
                return True
        except (OSError, RuntimeError, ValueError):
            continue
    return False


def completion_findings(root: Path, plan: str, folder: Path, workflow_id: str, changed: set[str],
                        rows: dict[str, Row], targets: dict[str, Target], doc_paths: dict[str, Path]) -> list[dict]:
    findings = []
    ignored = bool(targets) and git(root, "check-ignore", "-q", "--", plan, allowed=(0, 1)).returncode == 0
    token = re.compile(rf"(?<![\w-]){re.escape(workflow_id)}(?![\w-])") if ignored else None
    for capability, target in targets.items():
        doc = doc_paths[capability]
        if target.doc not in changed:
            findings.append(finding("target_doc_unchanged", "Target is absent from the aggregate delta", capability, target.doc))
        if not file_exists(doc):
            findings.append(finding("target_doc_missing", "Target does not exist", capability, target.doc))
        else:
            text = read_text(doc, target.doc)
            if not text.strip():
                findings.append(finding("target_doc_empty", "Target has no content", capability, target.doc))
            # Only newly created or updated docs require a change-history reference.
            elif target.doc in changed and not (token.search(text) if token else history_link(text, doc, folder)):
                reference = "the workflow ID" if ignored else "a relative link to the planning folder or a file in it"
                findings.append(finding("history_reference_missing", f"Change history needs {reference}", capability, target.doc))
        row = rows.get(capability)
        if not row or not row.complete or row.doc != target.doc:
            findings.append(finding("index_row_missing", "Target needs a matching complete index row", capability, target.doc))
    return findings


def newest_source_commit(root: Path, doc_commit: str, row: Row) -> str | None:
    # Empty NUL records separate commits; the first path follows the hash on the same record.
    output = git(root, "log", "--format=format:%x00%H", "--date-order", "--root", "--diff-merges=first-parent",
                 "--name-only", "--no-renames", "--no-ext-diff", "--no-textconv", "-z", "HEAD", "^" + doc_commit, "--").stdout
    commit = None
    for record in output.split(b"\0"):
        if not record:
            commit = None
            continue
        if commit is None:
            header, _, record = record.partition(b"\n")
            commit = header.decode("ascii")
        if record and row.matches(os.fsdecode(record)):
            return commit
    return None


def stale_docs(root: Path, rows: dict[str, Row], selected: set[str]) -> list[dict]:
    require_git_root(root)
    git(root, "rev-parse", "--verify", "HEAD^{commit}")
    entries = []
    for capability, row in sorted(rows.items()):
        if not row.complete or (selected and capability not in selected):
            continue
        doc_commit = git(root, "log", "-1", "--format=%H", "HEAD", "--",
                         ":(literal)" + row.doc).stdout.decode("ascii").strip()
        source_commit = newest_source_commit(root, doc_commit, row) if doc_commit else None
        if not doc_commit or source_commit:
            entries.append({"capability": capability, "doc": row.doc,
                            "reason": "source_newer" if source_commit else "doc_not_committed", "commit": source_commit})
    return entries


# Batch A preview only. V1 delivery checkpoints intentionally do not call these helpers.
POLICY_PATH = ".agents/project-knowledge.json"
POLICY_MODES = ("auto", "disabled", "opt_in")
SNAPSHOT_FIELDS = {"contract", "policy_mode", "policy_origin",
                   "initial_registry_status", "initial_registry_digest"}


def optional_regular_path(root: Path, relative: str) -> Path | None:
    """Inspect a regular workspace file, without following symlinks or junctions.

    A missing component is absence; an unsafe or non-directory component is not.
    As with the existing checker, this is inspection of a stable workspace, not
    a sandbox against a concurrent hostile process.
    """
    if not relative_posix(relative):
        raise CheckError("input_unreadable", "Expected a workspace-relative POSIX path", relative)
    path = root
    parts = relative.split("/")
    for index, part in enumerate(parts):
        path = path / part
        try:
            entry = path.lstat()
        except FileNotFoundError:
            return None
        if (stat.S_ISLNK(entry.st_mode)
                or getattr(entry, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
            raise CheckError("input_unreadable", "Symlink or reparse point is not permitted", relative)
        if index < len(parts) - 1:
            if not stat.S_ISDIR(entry.st_mode):
                raise CheckError("input_unreadable", "Expected a directory ancestor", relative)
        elif not stat.S_ISREG(entry.st_mode):
            raise CheckError("input_unreadable", "Expected a regular file", relative)
    return path


def read_optional_bytes(root: Path, relative: str) -> bytes | None:
    path = optional_regular_path(root, relative)
    return None if path is None else path.read_bytes()


def strict_json(data: bytes, relative: str, code: str) -> object:
    def unique(pairs: list[tuple[str, object]]) -> dict:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value: str) -> None:
        raise ValueError(f"Invalid JSON constant: {value}")

    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise CheckError(code, f"Invalid JSON: {exc}", relative, exit_code=1) from exc


def resolve_knowledge_policy(root: Path) -> tuple[str, str]:
    data = read_optional_bytes(root, POLICY_PATH)
    if data is None:
        return "auto", "v2_default"
    config = strict_json(data, POLICY_PATH, "policy_malformed")
    if not isinstance(config, dict) or set(config) != {"mode"} or config["mode"] not in POLICY_MODES:
        raise CheckError("policy_malformed", "Expected exactly one mode: auto, disabled, or opt_in",
                         POLICY_PATH, exit_code=1)
    return config["mode"], "project_config"


def validate_policy_snapshot(snapshot: object, relative: str) -> dict:
    """Validate snapshot shape, not authority, workflow identity or approval."""
    def invalid() -> CheckError:
        return CheckError("policy_snapshot_invalid", "Invalid v2 policy snapshot", relative, exit_code=1)

    if not isinstance(snapshot, dict) or set(snapshot) != SNAPSHOT_FIELDS:
        raise invalid()
    mode = snapshot["policy_mode"]
    origin = snapshot["policy_origin"]
    status = snapshot["initial_registry_status"]
    digest = snapshot["initial_registry_digest"]
    if (snapshot["contract"] != "v2" or mode not in POLICY_MODES
            or origin not in ("project_config", "v2_default")
            or (origin == "v2_default" and mode != "auto")):
        raise invalid()
    if mode == "disabled":
        if status != "not_inspected" or digest is not None:
            raise invalid()
    elif status == "ready":
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise invalid()
    elif status != "missing" or digest is not None:
        raise invalid()
    return snapshot


def snapshot_enabled(snapshot: dict) -> bool:
    mode = snapshot["policy_mode"]
    return mode == "auto" or (mode == "opt_in" and snapshot["initial_registry_status"] == "ready")


def inspect_registry(root: Path, output: dict) -> dict[str, Row]:
    """Return the structural registry; an absent registry is empty in memory only."""
    data = read_optional_bytes(root, INDEX)
    if data is None:
        output["registry_status"] = "missing"
        return {}
    output["registry_status"] = "invalid"
    output["registry_digest"] = hashlib.sha256(data).hexdigest()
    # An existing opt-in registry activates inspection even if parsing fails.
    if output["policy_mode"] == "opt_in" and output["enabled"] is None:
        output["enabled"] = True
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise CheckError("index_malformed", "Index is not valid UTF-8", INDEX, exit_code=1) from exc
    rows = parse_index(decoded, root)
    output["registry_status"] = "ready"
    return rows


def status_preview(root: Path, args: argparse.Namespace, output: dict, *,
                   initial_policy_sha256: str | None = None) -> dict[str, Row]:
    """Explicit v2 inspection; never writes, authorizes mutation, or gates v1."""
    output.update(knowledge_contract="v2", policy_mode=None, policy_origin=None,
                  enabled=None, registry_status=None, registry_digest=None,
                  initialization_required=None, policy_snapshot=None, policy_drift=None)
    current_mode, current_origin = resolve_knowledge_policy(root)
    snapshot = None
    if args.policy_snapshot is not None:
        data = (evidence_bytes(root, args.policy_snapshot, initial_policy_sha256)
                if initial_policy_sha256 is not None else read_optional_bytes(root, args.policy_snapshot))
        if data is None:
            raise CheckError("policy_snapshot_invalid", "Policy snapshot is missing",
                             args.policy_snapshot, exit_code=1)
        snapshot = validate_policy_snapshot(
            strict_json(data, args.policy_snapshot, "policy_snapshot_invalid"), args.policy_snapshot)
    mode = snapshot["policy_mode"] if snapshot else current_mode
    origin = snapshot["policy_origin"] if snapshot else current_origin
    output.update(policy_mode=mode, policy_origin=origin,
                  policy_drift=bool(snapshot and mode != current_mode))
    if snapshot:
        output["enabled"] = snapshot_enabled(snapshot)
    elif mode != "opt_in":
        output["enabled"] = mode == "auto"
    rows: dict[str, Row] = {}
    if mode == "disabled":
        output["registry_status"] = "not_inspected"
    else:
        rows = inspect_registry(root, output)
        if output["enabled"] is None:
            output["enabled"] = False
    status = output["registry_status"]
    if initial_policy_sha256 is not None:
        if snapshot is None:
            raise CheckError("evidence_unusable", "Initial registry check requires pinned policy")
        if (status != snapshot["initial_registry_status"]
                or output["registry_digest"] != snapshot["initial_registry_digest"]):
            error = CheckError("registry_conflict",
                "Registry changed since pinned initialization; use a new workflow ID in an authorized linked worktree with fresh bootstrap, plan check and approval",
                INDEX, exit_code=1)
            error.finding_details = {"expected_registry_digest": snapshot["initial_registry_digest"],
                "expected_registry_status": snapshot["initial_registry_status"],
                "observed_registry_digest": output["registry_digest"], "observed_registry_status": status,
                "policy_snapshot": {"ref": args.policy_snapshot, "sha256": initial_policy_sha256},
                "recovery": "successor_reapproval"}
            raise error
    if snapshot and snapshot["initial_registry_status"] == "ready" and status == "missing":
        raise CheckError("registry_removed", "Previously present registry is missing", INDEX, exit_code=1)
    if snapshot is None:
        snapshot = {"contract": "v2", "policy_mode": mode, "policy_origin": origin,
                    "initial_registry_status": status, "initial_registry_digest": output["registry_digest"]}
    output["policy_snapshot"] = validate_policy_snapshot(snapshot, args.policy_snapshot or POLICY_PATH)
    if status == "missing":
        output["initialization_required"] = "conditional" if output["enabled"] else "explicit_approval"
    else:
        output["initialization_required"] = "not_needed"
    return rows


# Batch B prospective preview. No approval binding or v2 delivery gates yet.
BOOTSTRAP = "knowledge_bootstrap"
REGISTRY_CHANGES = "knowledge_registry_changes"
CAPTURE_CLASSES = ("new_capability", "new_behavior", "legacy", "mechanical", "non_capability")
V2_KEYS = (BOOTSTRAP, TARGETS, REGISTRY_CHANGES, RATIONALES)


def flow_values(value: str, *, empty: bool = False) -> tuple[str, ...]:
    """Small, explicit YAML flow-list subset; same scalar grammar as v1."""
    if not value.startswith("["):
        raise ValueError("Expected a flow list")
    rest = value[1:].lstrip()
    values = []
    while rest and not rest.startswith("]"):
        item, rest = scalar(rest, flow=True)
        values.append(item)
        rest = rest.lstrip()
        if not rest.startswith(","):
            break
        rest = rest[1:].lstrip()
        if rest.startswith("]"):
            raise ValueError("Trailing list comma is not supported")
    if (not rest.startswith("]") or COMMENT.sub("", rest[1:]).strip()
            or (not values and not empty) or len(set(values)) != len(values)):
        raise ValueError("Expected a closed list of unique values")
    return tuple(values)


def v2_fields(item: dict[str, str], fields: set[str], *, empty_paths: bool = False) -> dict:
    if item.keys() != fields:
        raise ValueError(f"Expected fields: {', '.join(sorted(fields))}")
    result = {}
    for key, value in item.items():
        if key in ("tasks", "paths", "sources"):
            result[key] = flow_values(value, empty=key == "paths" and empty_paths)
        else:
            result[key], rest = scalar(value)
            if COMMENT.sub("", rest).strip():
                raise ValueError(f"Unexpected content after {key}")
    if not CAPABILITY_ID.fullmatch(result["capability"]):
        raise ValueError("Invalid capability ID")
    if "capture_class" in result and result["capture_class"] not in CAPTURE_CLASSES:
        raise ValueError("Unknown capture_class")
    return result


def parse_v2_declaration(text: str, path: str) -> tuple[bool, dict, dict, list]:
    """Parse one fenced declaration; v1 grammar remains a separate caller."""
    def is_knowledge_block(lines: list[str]) -> bool:
        return any(re.match(r"^(?:" + "|".join(V2_KEYS) + r"):", line)
                   for line in lines)

    blocks = [(lines, closed) for lines, closed in fenced_parts(text)
              if closed is not None and is_knowledge_block(lines)]
    if not blocks:
        raise CheckError("declaration_missing", "No fenced v2 knowledge declaration", path, exit_code=1)
    try:
        if len(blocks) != 1 or not blocks[0][1]:
            raise ValueError("Expected exactly one closed knowledge declaration block")
        lines = [line for line in blocks[0][0] if line.strip() and not line.lstrip().startswith("#")]
        if not lines or not lines[0].startswith(BOOTSTRAP + ":"):
            raise ValueError("V2 declaration must start with knowledge_bootstrap")
        _, value = mapping_field(lines[0])
        flag = COMMENT.sub("", value).strip()
        if flag not in ("true", "false"):
            raise ValueError("knowledge_bootstrap must be true or false")
        sections = parse_fields(lines[1:], (TARGETS, REGISTRY_CHANGES, RATIONALES))
        if TARGETS not in sections:
            raise ValueError("knowledge_targets is required (use [] if empty)")
        targets, changes, rationales = {}, {}, []
        for section, fields, destination in (
            (TARGETS, {"capability", "doc", "operation", "capture_class", "tasks"}, targets),
            (REGISTRY_CHANGES, {"capability", "doc", "operation", "sources", "tasks"}, changes),
        ):
            for item in sections.get(section, []):
                parsed = v2_fields(item, fields)
                cap = parsed["capability"]
                if cap == UNMAPPED or cap in destination:
                    raise ValueError(f"Invalid or repeated capability in {section}: {cap}")
                if section == TARGETS:
                    if parsed["operation"] not in ("create", "update"):
                        raise ValueError("Invalid document operation")
                    if parsed["capture_class"] not in ("new_capability", "new_behavior", "legacy"):
                        raise ValueError("Document capture needs a durable or legacy classification")
                    if parsed["capture_class"] == "new_capability" and parsed["operation"] != "create":
                        raise ValueError("A new capability requires create")
                elif parsed["operation"] not in ("register", "extend_sources"):
                    raise ValueError("Invalid registry operation")
                destination[cap] = parsed
        used = set()
        for item in sections.get(RATIONALES, []):
            parsed = v2_fields(item, {"capability", "code", "capture_class", "paths", "note"},
                               empty_paths=True)
            cap, code, kind = parsed["capability"], parsed["code"], parsed["capture_class"]
            allowed = {
                "no_capability": cap == UNMAPPED and kind in ("mechanical", "non_capability"),
                "no_behavior_change": cap != UNMAPPED and kind == "mechanical",
                "docs_still_accurate": cap != UNMAPPED and kind in ("new_behavior", "legacy", "mechanical"),
                "legacy_deferred": kind == "legacy",
            }
            if not allowed.get(code, False) or cap in targets:
                raise ValueError("Invalid rationale for classification/capability, or conflicts with target")
            if cap != UNMAPPED and cap in used:
                raise ValueError("Only one rationale per indexed capability")
            if cap != UNMAPPED:
                used.add(cap)
            if not parsed["paths"] and not (cap in changes and code == "docs_still_accurate"
                                            and kind == "legacy"):
                raise ValueError("Rationale requires exact paths (except index-only legacy registration)")
            rationales.append(parsed)
        if not (targets or changes or rationales):
            raise ValueError("Declare at least one decision")
        return flag == "true", targets, changes, rationales
    except ValueError as exc:
        raise CheckError("declaration_malformed", str(exc), path, exit_code=1) from exc


def check_doc_path(root: Path, doc: str) -> None:
    if (not is_domain_doc(doc) or not doc.endswith(".md") or doc != doc.strip()
            or "|" in doc or "`" in doc):
        raise ValueError("Expected a table-safe capability Markdown path below docs/domain/")
    workspace_path(root, doc, "Capability doc")


def make_row(doc: str, globs: tuple[str, ...]) -> Row:
    if any(glob != glob.strip() or "," in glob or "|" in glob for glob in globs):
        raise ValueError("Source mapping must round-trip through the Markdown table")
    patterns = tuple(compile_glob(glob) for glob in globs)
    if len({pattern.pattern for pattern in patterns}) != len(patterns):
        raise ValueError("Duplicate source mapping")
    return Row(doc, patterns, globs)


def prospective_registry(root: Path, rows: dict[str, Row], changes: dict) -> dict[str, Row]:
    """Apply only additive, explicit operations; populated fields cannot be replaced."""
    result = dict(rows)
    for cap, change in sorted(changes.items()):
        doc, globs = change["doc"], tuple(change["sources"])
        try:
            check_doc_path(root, doc)
            proposed = make_row(doc, globs)
            prior = rows.get(cap)
            if change["operation"] == "register":
                if prior and (prior.complete or (prior.doc and prior.doc != doc)
                              or not {p.pattern for p in prior.sources}.issubset(
                                  p.pattern for p in proposed.sources)):
                    raise ValueError("Register may only add a row or complete an incomplete row without replacing fields")
                result[cap] = proposed
            else:
                if not prior or not prior.complete or prior.doc != doc:
                    raise ValueError("extend_sources requires the existing complete row and unchanged doc")
                if {p.pattern for p in prior.sources}.intersection(p.pattern for p in proposed.sources):
                    raise ValueError("extend_sources must list only new mappings")
                result[cap] = Row(doc, prior.sources + proposed.sources, prior.source_globs + globs)
        except ValueError as exc:
            raise CheckError("registry_operation_invalid", f"{cap}: {exc}", INDEX, exit_code=1) from exc
    identities = {}
    for cap, row in sorted(result.items()):
        if row.doc:
            identity = os.path.normcase(str(workspace_path(root, row.doc, "Capability doc")))
            if identity in identities:
                raise CheckError("registry_operation_invalid",
                                 f"Duplicate capability doc for {identities[identity]} and {cap}", INDEX, exit_code=1)
            identities[identity] = cap
    return result


def registry_data(rows: dict[str, Row]) -> dict:
    return {cap: {"doc": row.doc, "sources": sorted(row.source_globs)}
            for cap, row in sorted(rows.items())}


def prospective_findings(root: Path, before: dict[str, Row], after: dict[str, Row],
                         targets: dict, changes: dict, rationales: list, paths: set[str],
                         bootstrap: bool, missing: bool, prior_targets: dict | None = None) -> list[dict]:
    findings = []
    def add(code: str, detail: str, cap: str | None = None, path: str | None = None) -> None:
        findings.append(finding(code, detail, cap, path))

    if bootstrap != (missing and bool(changes)):
        add("bootstrap_mismatch", "Bootstrap is required exactly for registration into a missing registry", path=INDEX)
    if (INDEX in paths) != bool(changes):
        add("index_scope_mismatch", "Index must be in planned paths exactly when registry changes are declared", path=INDEX)

    matched = {path: ({cap for cap, row in before.items() if row.matches(path)}
                      | {cap for cap, row in after.items() if row.matches(path)})
               for path in paths if path != INDEX and not is_domain_doc(path)}
    # Scope is exact; no wildcard exemption and no automatic exemption of source/tests/scripts.
    doc_data: dict[str, bytes | None] = {}
    def existing_doc(doc: str) -> bytes | None:
        if doc not in doc_data:
            doc_data[doc] = read_optional_bytes(root, doc)
        return doc_data[doc]

    for cap, target in targets.items():
        doc = target["doc"]
        try:
            check_doc_path(root, doc)
        except ValueError as exc:
            add("target_outside_docs_domain", str(exc), cap, doc)
            continue
        row = after.get(cap)
        if not row or not row.complete or row.doc != doc:
            add("target_registry_missing", "Target requires a complete matching prospective row", cap, doc)
        if doc not in paths:
            add("target_doc_not_planned", "Document mutation requires its exact planned path", cap, doc)
        data = existing_doc(doc)
        # A cumulative revision preserves the original create/update precondition.
        existed = (prior_targets[cap]["operation"] == "update"
                   if prior_targets and cap in prior_targets else data is not None)
        if target["operation"] == "create" and existed:
            add("create_existing_doc", "Target already exists", cap, doc)
        elif target["operation"] == "update" and not existed:
            add("update_missing_doc", "Target does not exist", cap, doc)
        if target["capture_class"] == "new_capability" and (cap in before or cap not in changes):
            add("new_capability_conflict", "New capability requires a new registered identity", cap, doc)

    covered = set()
    indexed_rationales = set()
    for rationale in rationales:
        cap, code = rationale["capability"], rationale["code"]
        row = after.get(cap)
        if not rationale["paths"] and paths != {INDEX}:
            add("rationale_path_mismatch", "Empty rationale paths require index-only maintenance", cap, INDEX)
        if cap != UNMAPPED:
            indexed_rationales.add(cap)
            if row is None:
                add("unknown_capability", "Rationale does not name a prospective row", cap, INDEX)
            if code == "docs_still_accurate" and (not row or not row.complete
                                                 or not (existing_doc(row.doc) or b"").strip()):
                add("rationale_doc_missing", "Accuracy rationale needs a complete row and existing nonempty doc", cap)
            if code == "legacy_deferred" and row and row.complete and existing_doc(row.doc) is not None:
                add("legacy_deferral_invalid", "Existing documented capability needs a normal decision", cap, row.doc)
        for path in rationale["paths"]:
            workspace_path(root, path, "Rationale path")
            if path not in matched or (cap == UNMAPPED and matched[path]) or (cap != UNMAPPED and cap not in matched[path]):
                add("rationale_path_mismatch", "Rationale path must be in scope and match its declared identity", cap, path)
                continue
            pair = (cap, path)
            if pair in covered:
                add("rationale_path_duplicate", "Path already has a rationale for this identity", cap, path)
            covered.add(pair)

    for cap, change in changes.items():
        if cap not in targets and cap not in indexed_rationales:
            add("registry_decision_missing", "Registry-only operation needs an accuracy rationale", cap, INDEX)
        if cap not in targets:
            rationale = next((item for item in rationales if item["capability"] == cap), None)
            if not rationale or rationale["code"] != "docs_still_accurate":
                add("registry_doc_unverified", "Registry-only operation requires an existing accurate doc", cap, change["doc"])
        # Every added mapping must be grounded in at least one exact task path unless
        # this is explicit index-only maintenance (existing doc, empty accuracy rationale).
        index_only = paths == {INDEX} and any(item["capability"] == cap and not item["paths"]
                                              for item in rationales)
        prior = before.get(cap)
        prior_patterns = {pattern.pattern for pattern in prior.sources} if prior else set()
        for glob in change["sources"]:
            pattern = compile_glob(glob)
            if (pattern.pattern not in prior_patterns and not index_only
                    and not any(pattern.fullmatch(path) for path in matched)):
                add("mapping_without_planned_source", "Proposed mapping does not cover an exact planned source path", cap, glob)

    declared_docs = {target["doc"] for target in targets.values()}
    for path in sorted(paths):
        if path == INDEX:
            continue
        if is_domain_doc(path):
            if path not in declared_docs:
                add("doc_capability_undeclared", "Planned domain doc needs a document target", path=path)
            continue
        caps = matched[path] or {UNMAPPED}
        for cap in sorted(caps):
            if cap not in targets and (cap, path) not in covered:
                add("path_unmapped_uncovered" if cap == UNMAPPED else "capability_uncovered",
                    "Planned path needs a capability decision", cap, path)
    return findings


def prospective_preview(root: Path, args: argparse.Namespace, output: dict, *,
                        initial_policy_sha256: str | None = None) -> None:
    rows = status_preview(root, args, output, initial_policy_sha256=initial_policy_sha256)
    output.update(prospective_registry=None, baseline_registry=None, opt_in_approval_required=False)
    proposal = args.propose_opt_in_bootstrap
    if proposal and not (output["policy_mode"] == "opt_in" and output["enabled"] is False
                         and output["registry_status"] == "missing"):
        raise CheckError("opt_in_proposal_invalid", "Opt-in proposal requires a missing, inactive opt-in registry", exit_code=1)
    if not output["enabled"] and not proposal:
        output["outcome"] = "not_enabled"
        return
    if not args.planned_path:
        raise CheckError("planned_paths_missing", "Supply at least one --planned-path")
    paths = set(args.planned_path)
    identities = set()
    for path in sorted(paths):
        identity = os.path.normcase(str(workspace_path(root, path, "Planned path")))
        if identity in identities:
            raise CheckError("planned_path_alias", "Planned paths must identify distinct files", path, exit_code=1)
        identities.add(identity)
    workspace_path(root, args.implementation_plan, "Implementation plan")
    data = read_optional_bytes(root, args.implementation_plan)
    if data is None:
        raise CheckError("input_unreadable", "Implementation plan is missing", args.implementation_plan)
    bootstrap, targets, changes, rationales = parse_v2_declaration(
        data.decode("utf-8-sig"), args.implementation_plan)
    if proposal and not bootstrap:
        raise CheckError("opt_in_proposal_invalid", "Explicit proposal requires bootstrap declaration", exit_code=1)
    after = prospective_registry(root, rows, changes)
    output["baseline_registry"] = registry_data(rows)
    output["prospective_registry"] = registry_data(after)
    output["opt_in_approval_required"] = proposal
    output["findings"].extend(prospective_findings(
        root, rows, after, targets, changes, rationales, paths, bootstrap,
        output["registry_status"] == "missing"))
    if not output["findings"] and not (targets or changes):
        output["outcome"] = "enabled_no_capture_required"


# Batch C: dormant, read-only evidence protocol. The orchestrator owns authorization
# and pins the hashes externally. No helper can establish user approval by itself.
INTENT_CONTRACT = "knowledge-intent/v2"
RECONCILE_CONTRACT = "knowledge-reconcile/v2"
INTENT_FIELDS = {"contract", "workflow_id", "approval_ref", "plan_ref", "plan_digest",
                 "planned_paths", "declaration", "declaration_digest", "policy_snapshot",
                 "enabled", "initial_registry_digest", "baseline_registry", "prospective_registry",
                 "baseline_ref", "baseline_digest", "accuracy_docs", "staging_ref", "staging_digest",
                 "previous_intent_digest", "control_paths", "previous_intent_ref", "previous_result_ref",
                 "previous_result_digest", "transition_registry", "transition_registry_digest",
                 "fulfilled_docs", "superseded_rationales", "staging_schedule"}


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_digest(value: object) -> str:
    return digest_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8"))


def evidence_bytes(root: Path, ref: str, expected: str | None = None) -> bytes:
    data = read_optional_bytes(root, ref)
    if data is None or (expected is not None and digest_bytes(data) != expected):
        raise CheckError("evidence_unusable", "Missing evidence or SHA-256 mismatch", ref)
    return data


def evidence_json(root: Path, ref: str, expected: str) -> dict:
    try:
        data = strict_json(evidence_bytes(root, ref, expected), ref, "evidence_unusable")
    except CheckError as exc:
        raise CheckError("evidence_unusable", str(exc), ref) from exc
    if not isinstance(data, dict):
        raise CheckError("evidence_unusable", "Expected an evidence object", ref)
    return data


def sha_arg(value: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("Expected lowercase SHA-256")
    return value


def nonblank(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("Expected nonblank identity")
    return value


def declaration_data(bootstrap: bool, targets: dict, changes: dict, rationales: list) -> dict:
    # Normalize map order and flow-list order; notes and task identity remain bound.
    def normalized(item: dict) -> dict:
        return {key: sorted(value) if isinstance(value, tuple) else value
                for key, value in item.items()}
    return {"bootstrap": bootstrap,
            "targets": {cap: normalized(item) for cap, item in sorted(targets.items())},
            "changes": {cap: normalized(item) for cap, item in sorted(changes.items())},
            "rationales": sorted((normalized(item) for item in rationales),
                                 key=lambda item: (item["capability"], item["code"], item["paths"]))}


def registry_from_data(root: Path, value: object) -> dict[str, Row]:
    try:
        if not isinstance(value, dict):
            raise ValueError("Expected a registry object")
        rows = {}
        for cap, item in value.items():
            if (not CAPABILITY_ID.fullmatch(cap) or cap == UNMAPPED or not isinstance(item, dict)
                    or set(item) != {"doc", "sources"} or not isinstance(item["doc"], str)
                    or not isinstance(item["sources"], list)
                    or not all(isinstance(glob, str) for glob in item["sources"])):
                raise ValueError("Invalid registry snapshot row")
            if item["doc"]:
                check_doc_path(root, item["doc"])
            globs = tuple(item["sources"])
            rows[cap] = Row(item["doc"], tuple(compile_glob(glob) for glob in globs), globs)
        return prospective_registry(root, rows, {})
    except (ValueError, TypeError, CheckError) as exc:
        raise CheckError("evidence_unusable", f"Invalid registry snapshot: {exc}") from exc


def row_identity(row: Row | None) -> object:
    return None if row is None else (row.doc, sorted(pattern.pattern for pattern in row.sources))


def registry_identity(rows: dict[str, Row]) -> dict:
    return {cap: row_identity(row) for cap, row in sorted(rows.items())}


def checked_paths(root: Path, values: list[str]) -> set[str]:
    paths = set(values)
    identities = set()
    for path in sorted(paths):
        identity = os.path.normcase(str(workspace_path(root, path, "Approved path")))
        if identity in identities:
            raise CheckError("planned_path_alias", "Approved paths alias each other", path, exit_code=1)
        identities.add(identity)
    if not paths:
        raise CheckError("planned_paths_missing", "Supply exact approved paths")
    return paths


def control_paths(root: Path, workflow_id: str, plan: str, planned: set[str],
                  refs: list[str]) -> set[str]:
    """Only explicit orchestrator-owned artifact refs, never directory-wide exclusions."""
    folder = Path(plan).parent
    runtime_folder = Path(".agents/orchestration/runtime") / (workflow_id + "-evidence")
    runtime_state = Path(".agents/orchestration/runtime") / (workflow_id + ".json")
    result = set()
    for ref in refs:
        path = Path(ref)
        workspace_path(root, ref, "Control artifact")
        if (ref in planned or ref.startswith(DOMAIN) or ref == POLICY_PATH
                or not (ref == plan or (folder != Path(".") and path.is_relative_to(folder)
                                       and path.suffix == ".md")
                        or path == runtime_state or path.is_relative_to(runtime_folder))):
            raise CheckError("control_path_invalid", "Not an eligible exact workflow control artifact", ref)
        result.add(ref)
    return result


def valid_workflow_id(value: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
        raise CheckError("evidence_unusable", "Unsafe workflow identity")


# B02 staged v6 scope evidence. Legacy v5 receipts retain their exact shape.
SCOPE_CHECK = "knowledge-scope-check/v1"
SCOPE_CHECK_V2 = "knowledge-scope-check/v2"
SCOPE_FIELDS = {"contract", "workflow_id", "plan_ref", "plan_digest",
                "policy_digest", "planned_paths", "scope_digest", "controls",
                "staging_ref", "staging_digest", "staging_schedule"}
STRICT_INTENT_FIELDS = INTENT_FIELDS | {"scope_check_ref", "scope_check_digest"}
CONTROL_SLOTS = ("implementation_plan", "spec", "tasks")
RUNTIME_PREFIX = ".agents/orchestration/runtime/"


def scope_error(message: str, path: str | None = None) -> None:
    raise CheckError("scope_evidence_invalid", message, path)


def strict_scope_paths(root: Path, values: list[str]) -> set[str]:
    paths = checked_paths(root, values)
    if len(paths) != len(values) or len({p.casefold() for p in paths}) != len(paths):
        scope_error("Duplicate or case-alias approved paths")
    for path in paths:
        if (re.search(r"[?*\[\]]", path) or path.casefold().split("/")[0] == ".git"
                or path.casefold().startswith(RUNTIME_PREFIX)):
            scope_error("Expected exact non-runtime delivery path", path)
        # Existing files and ancestors must not redirect the approved identity.
        optional_regular_path(root, path)
    return paths


def strict_v6_git_boundary(root: Path, controls: dict | None = None, *, declared_controls=()) -> None:
    """Fail closed where the existing byte/mode baseline cannot prove index delta.

    Keep the original v2 baseline format; no index normalization or submodule
    traversal. Call again at every strict intent/reconciliation boundary.
    """
    require_git_root(root)
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}").stdout.decode("ascii").strip()
    strict_candidates(root, head)
    entries = git_paths(git(root, "ls-files", "--stage", "-z").stdout)
    if any(entry.startswith("160000 ") for entry in entries):
        scope_error("Gitlink/submodule index evidence is unsupported for strict scope")
    staged = set(git_paths(git(root, "diff", "--cached", "--name-only", "--no-renames",
                                "--no-ext-diff", "--no-textconv", "-z", head, "--").stdout))
    if controls:
        verify_scope_controls(root,{"controls":controls})
        staged-={path for path,item in controls.items() if item["kind"]!="ignored_runtime"}
    for path in declared_controls:
        from knowledge_plan_controls import path_identity
        path_identity(root,path)
        if git(root,"check-ignore","-q","--",path,allowed=(0,1)).returncode==0:
            scope_error("Declared planning control must not be ignored",path)
        staged.discard(path)
    if staged:
        scope_error("Staged changes cannot be proven by the existing worktree baseline; "
                    "use a verified unstaged workspace or resolve staging explicitly", sorted(staged)[0])


def tracked_exact(root: Path, path: str) -> bool:
    entries = git_paths(git(root, "ls-files", "-z", "--", ":(literal)" + path).stdout)
    if entries and entries != [path]:
        scope_error("Ambiguous tracked path identity", path)
    return bool(entries)


def tracked_index_entry(root: Path, path: str) -> str:
    entries = git_paths(git(root, "ls-files", "--stage", "-z", "--", ":(literal)" + path).stdout)
    if len(entries) != 1:
        scope_error("Expected one tracked control index entry", path)
    header, separator, name = entries[0].partition("\t")
    if (separator != "\t" or name != path
            or not re.fullmatch(r"100(?:644|755) (?:[0-9a-f]{40}|[0-9a-f]{64}) 0", header)):
        scope_error("Unsafe tracked control index entry", path)
    return header


_MEMBERSHIP_PASS: ContextVar[dict | None] = ContextVar("evidence_membership_pass", default=None)


@contextlib.contextmanager
def evidence_membership_pass():
    """Bound one pass of runtime-evidence Git membership checks.

    The outermost entry opens an empty pass; nested entries share it and the
    state is context-local, so no answer outlives the pass. Outside a pass
    every check stays live. Git membership inside a pass is the state observed
    at the pass's first query for that root and workflow; never widen this
    scope to process lifetime, and never cache optional_regular_path here.
    """
    current = _MEMBERSHIP_PASS.get()
    token = _MEMBERSHIP_PASS.set({} if current is None else current)
    try:
        yield
    finally:
        _MEMBERSHIP_PASS.reset(token)


def _walkable(path: Path) -> bool:
    """True only for a real directory; symlinks and reparse points are not walked.

    optional_regular_path refuses any ref below such an entry, so priming must
    not inventory it; a linked path can also fail Git's pathspec handling for
    the whole batch.
    """
    try:
        entry = path.lstat()
    except OSError:
        return False
    return stat.S_ISDIR(entry.st_mode) and not (
        stat.S_ISLNK(entry.st_mode)
        or getattr(entry, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _prime_membership(root: Path, workflow: str) -> dict:
    """Batch tracked paths and ignore rules for one pass with two git calls."""
    tracked = set(git_paths(git(
        root, "ls-files", "-z", "--", ":(literal)" + RUNTIME_PREFIX).stdout))
    inputs = [RUNTIME_PREFIX + workflow + ".json"]
    directory = root / (RUNTIME_PREFIX + workflow + "-evidence/")
    if _walkable(directory):
        for base, directories, files in os.walk(directory):
            directories[:] = [name for name in sorted(directories)
                              if _walkable(Path(base, name))]
            for name in sorted(files):
                inputs.append(os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"))
    raw = b"\0".join(os.fsencode(path) for path in inputs) + b"\0"
    output = git(root, "check-ignore", "--stdin", "-z", "-v", "-n",
                 input=raw, allowed=(0, 1)).stdout
    fields = output.split(b"\0")
    if fields and not fields[-1]:
        fields.pop()
    if len(fields) % 4:
        raise CheckError("git_unavailable", "Unparseable check-ignore membership output")
    ignored = {}
    for index in range(0, len(fields), 4):
        pattern, path = fields[index + 2], os.fsdecode(fields[index + 3])
        # A negated rule is reported, not applied; the parent-directory rule wins
        # exactly as it does for a live `check-ignore -q` on the same path.
        ignored[path] = bool(pattern) and not pattern.startswith(b"!")
    return {"tracked": tracked, "ignored": ignored}


def _pass_refuses(root: Path, workflow: str, ref: str) -> bool | None:
    """Return True when the ref must be refused inside the active pass, or None outside one."""
    passes = _MEMBERSHIP_PASS.get()
    if passes is None:
        return None
    key = (os.path.realpath(root), workflow)
    snapshot = passes.get(key)
    if snapshot is None:
        snapshot = passes[key] = _prime_membership(root, workflow)
    entries = [entry for entry in snapshot["tracked"] if entry == ref or entry.startswith(ref + "/")]
    if entries and entries != [ref]:
        scope_error("Ambiguous tracked path identity", ref)
    if entries:
        return True
    ignored = snapshot["ignored"].get(ref)
    if ignored is None:
        ignored = git(root, "check-ignore", "-q", "--", ref, allowed=(0, 1)).returncode == 0
        snapshot["ignored"][ref] = ignored
    return not ignored


def ignored_runtime_ref(root: Path, workflow: str, ref: str) -> None:
    valid_workflow_id(workflow)
    if not isinstance(ref, str) or not relative_posix(ref):
        scope_error("Expected canonical runtime reference")
    if not (ref == RUNTIME_PREFIX + workflow + ".json"
            or ref.startswith(RUNTIME_PREFIX + workflow + "-evidence/")):
        scope_error("Runtime evidence must belong to this workflow", ref)
    optional_regular_path(root, ref)
    refused = _pass_refuses(root, workflow, ref)
    if refused is None:
        refused = tracked_exact(root, ref) or git(
            root, "check-ignore", "-q", "--", ref, allowed=(0, 1)).returncode != 0
    if refused:
        scope_error("Runtime evidence must be ignored and untracked", ref)


def scope_controls(root: Path, workflow: str, paths: set[str], artifacts: dict,
                   refs: list[str], *, registration=None, verification=None) -> dict:
    """Only exact authoritative planning slots or canonical ignored runtime files.

    No exemption for a sibling Markdown file just because it is near the plan.
    The approved plan check pins current content and mode for eligible controls.
    """
    if len(set(refs)) != len(refs) or len({r.casefold() for r in refs}) != len(refs):
        scope_error("Duplicate or case-alias control references")
    planned = {p.casefold() for p in paths}
    eligible = {artifacts.get(slot) for slot in CONTROL_SLOTS}
    forbidden = {v.casefold() for key, v in artifacts.items()
                 if key not in CONTROL_SLOTS and isinstance(v, str)
                 and not (registration is not None and key in ("quick_execution_brief","quick_fix_brief","fix_plan","remediation_plan")
                          and v==artifacts.get("implementation_plan"))}
    controls = {}
    registered=None
    if registration is not None:
        from knowledge_plan_controls import read_registration
        record,_=read_registration(root,workflow,registration)
        registered=record["registration"]["controls"]
    revision_path=verification["path"] if verification else None
    if revision_path:
        if revision_path!=artifacts.get("verification_plan") or revision_path not in refs:
            scope_error("Verification revision must target the exact authoritative verification-plan control")
        eligible.add(revision_path)
        planned.discard(revision_path.casefold())
        forbidden.discard(revision_path.casefold())
    for ref in sorted(refs):
        workspace_path(root, ref, "Control artifact")
        folded = ref.casefold()
        if (folded in planned or folded in forbidden or folded.startswith(DOMAIN)
                or folded == POLICY_PATH.casefold() or folded.split("/")[0] == ".git"):
            scope_error("Protected delivery, verification or policy path cannot be a control", ref)
        if folded.startswith(RUNTIME_PREFIX):
            ignored_runtime_ref(root, workflow, ref)
            controls[ref] = {"kind": "ignored_runtime", "entry": None, "index_entry": None}
            continue
        if registered is not None and ref!=revision_path:
            from knowledge_plan_controls import verify_control
            if ref not in eligible or ref not in registered:
                scope_error("Expected exact predeclared planner control",ref)
            verify_control(root,ref,registered[ref])
            controls[ref]=registered[ref]
            continue
        from knowledge_plan_controls import path_identity
        if ref not in eligible:
            scope_error("Expected exact eligible planning artifact",ref)
        path_identity(root,ref)
        if git(root,"check-ignore","-q","--",ref,allowed=(0,1)).returncode==0:
            scope_error("Planning control must not be ignored",ref)
        entry = baseline_entry(root, ref)
        if entry is None:
            scope_error("Planning control is missing", ref)
        controls[ref] = {"kind": "worktree_plan", "entry": entry, "index_entry": None}
    if registered is not None and {p for p,v in controls.items() if v["kind"]!="ignored_runtime" and p!=revision_path}!=set(registered):
        scope_error("Checked scope must preserve exact registered control membership")
    return controls


def unit_schedule(value):
    """Pure format discriminator; the standalone checker needs no runtime import."""
    return isinstance(value, dict) and value.get("contract") == UNIT_SCHEDULE_CONTRACT


def schedule_identity(root: Path, workflow: str, ref: str | None) -> dict:
    if ref is None:
        return {"staging_ref": None, "staging_digest": None, "staging_schedule": None}
    ignored_runtime_ref(root, workflow, ref)
    if not ref.startswith(RUNTIME_PREFIX + workflow + "-evidence/") or not ref.endswith(".json"):
        scope_error("Schedule must be canonical workflow JSON evidence", ref)
    digest = digest_bytes(evidence_bytes(root, ref))
    schedule = read_staging_schedule(root, ref, digest, planning_only=True)
    if not unit_schedule(schedule):
        ids = [schedule["writer_dispatch_id"], *schedule["before_writer_dispatch_ids"]]
        if any(i != i.strip() or re.search(r"[\x00-\x1f\x7f]", i) for i in ids):
            scope_error("Schedule IDs must be exact nonblank logical dispatch identities", ref)
    return {"staging_ref": ref, "staging_digest": digest, "staging_schedule": schedule}


def make_scope_check(root: Path, workflow: str, plan: str, policy_digest: str,
                     paths: list[str], artifacts: dict, controls: list[str],
                     staging: str | None, *, registration=None, retained_controls=None,
                     verification_revision=None,revision_state=None) -> dict:
    valid_workflow_id(workflow)
    require_git_root(root)
    approved = strict_scope_paths(root, paths)
    verification=None
    if verification_revision:
        from knowledge_plan_contract import verification_revision_details
        if revision_state is None:
            scope_error("Verification revision requires authoritative runtime context")
        verification=verification_revision_details(root,revision_state,verification_revision)
    # Authoritative planning inputs do not become delivery mutation paths
    # merely by omitting them from --control-path. References to these files
    # remain legal reads; no extra baseline exemption is granted. Preserve
    # the existing separately approved verification-revision control route.
    revision_path=verification["path"] if verification else None
    protected={ref.casefold():slot for slot in (*CONTROL_SLOTS,"verification_plan")
               if isinstance(ref:=artifacts.get(slot),str) and ref}
    for path in sorted(approved):
        slot=protected.get(path.casefold())
        if slot is not None and not (slot=="verification_plan" and path==revision_path):
            scope_error("Protected planning artifact is a read-only reference, not a writable delivery path: "+slot,path)
    pinned=scope_controls(root,workflow,approved,artifacts,controls,registration=registration,verification=verification)
    if retained_controls is not None:
        if set(pinned)!=set(retained_controls):
            scope_error("Retained control membership differs")
        verify_scope_controls(root,{"controls":retained_controls})
        if any(pinned[p]["entry"]!=retained_controls[p]["entry"] for p in pinned):
            scope_error("Retained control content differs")
        # Index metadata remains historical evidence, never recomputed from today's index.
        pinned=retained_controls
    strict_v6_git_boundary(root,pinned)
    if artifacts.get("implementation_plan") != plan:
        scope_error("Plan differs from authoritative runtime artifact", plan)
    return {"contract": SCOPE_CHECK_V2 if registration is not None else SCOPE_CHECK,
            **({"registration":registration} if registration is not None else {}),
            **({"verification_revision":verification["evidence"]} if verification else {}),
            "workflow_id": workflow, "plan_ref": plan,
            "plan_digest": digest_bytes(evidence_bytes(root, plan)), "policy_digest": sha_arg(policy_digest),
            "planned_paths": sorted(approved), "scope_digest": canonical_digest(sorted(approved)),
            "controls": pinned,
            **schedule_identity(root, workflow, staging)}


def read_scope_check(root: Path, workflow: str, ref: str, digest: str) -> dict:
    ignored_runtime_ref(root, workflow, ref)
    if not ref.startswith(RUNTIME_PREFIX + workflow + "-evidence/") or not ref.endswith(".json"):
        scope_error("Scope check must be canonical workflow JSON evidence", ref)
    value = evidence_json(root, ref, digest)
    typed=value.get("contract")==SCOPE_CHECK_V2
    if (set(value) != ((SCOPE_FIELDS|{"registration"} if typed else SCOPE_FIELDS) |
                      ({"verification_revision"} if "verification_revision" in value else set()))
            or value["contract"] not in (SCOPE_CHECK,SCOPE_CHECK_V2)
            or value["workflow_id"] != workflow or not isinstance(value["controls"], dict)
            or not isinstance(value["planned_paths"], list)
            or not all(isinstance(p, str) for p in value["planned_paths"])):
        scope_error("Invalid scope check identity or shape", ref)
    paths = strict_scope_paths(root, value["planned_paths"])
    if value["planned_paths"] != sorted(paths) or value["scope_digest"] != canonical_digest(sorted(paths)):
        scope_error("Scope digest mismatch", ref)
    sha_arg(value["plan_digest"])
    sha_arg(value["policy_digest"])
    workspace_path(root, value["plan_ref"], "Checked plan")
    schedule = schedule_identity(root, workflow, value["staging_ref"])
    if any(value[key] != item for key, item in schedule.items()):
        scope_error("Approved staging evidence changed", ref)
    folded = {p.casefold() for p in paths}
    seen = set()
    revision_path=None
    if "verification_revision" in value:
        from knowledge_plan_contract import read_verification_revision
        revision=read_verification_revision(root,workflow,value["verification_revision"])
        revision_path=revision["path"]
        control=value["controls"].get(revision_path)
        if (not isinstance(control,dict) or control.get("kind")!="worktree_plan"
                or control.get("entry")!={"sha256":revision["proposed"]["sha256"],"mode":revision["mode"]}):
            scope_error("Verification revision control differs from exact approved bytes/mode",revision_path)
    registered=None
    if typed:
        from knowledge_plan_controls import read_registration
        record,_=read_registration(root,workflow,value["registration"])
        registered=record["registration"]["controls"]
        if {p:v for p,v in value["controls"].items() if isinstance(v,dict) and v.get("kind")!="ignored_runtime" and p!=revision_path}!=registered:
            scope_error("Checked controls differ from retained registration",ref)
    for path, control in value["controls"].items():
        workspace_path(root, path, "Checked control")
        key = path.casefold()
        if (key in seen or key in folded and path!=revision_path or key.startswith(DOMAIN) or key == POLICY_PATH.casefold()
                or key.split("/")[0] == ".git" or not isinstance(control, dict)
                or set(control) != ({"kind","entry","index_entry","owner"} if typed and control.get("kind")!="ignored_runtime" and path!=revision_path
                                    else {"kind","entry","index_entry"})):
            scope_error("Invalid checked control", path)
        seen.add(key)
        if control["kind"] == "ignored_runtime" and control["entry"] is None and control["index_entry"] is None:
            ignored_runtime_ref(root, workflow, path)
        elif typed and path!=revision_path and control["kind"] in ("tracked_plan","untracked_plan","worktree_plan"):
            from knowledge_plan_controls import validate_control
            validate_control(control)
            if not path.endswith(".md") or key.startswith(RUNTIME_PREFIX):
                scope_error("Invalid typed planning control",path)
        elif control["kind"] in ("tracked_plan","worktree_plan"):
            entry = control["entry"]
            if (not path.endswith(".md") or key.startswith(RUNTIME_PREFIX)
                    or (key.startswith(".agents/") and not key.startswith(".agents/plans/"))
                    or (control["kind"]=="worktree_plan" and control["index_entry"] is not None)
                    or (control["kind"]=="tracked_plan" and
                        (not isinstance(control["index_entry"],str) or
                         not re.fullmatch(r"100(?:644|755) (?:[0-9a-f]{40}|[0-9a-f]{64}) 0",control["index_entry"])))
                    or not isinstance(entry, dict) or set(entry) != {"sha256", "mode"}
                    or not isinstance(entry["sha256"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
                    or type(entry["mode"]) is not int or not 0 <= entry["mode"] <= 0o7777):
                scope_error("Invalid tracked control evidence", path)
        else:
            scope_error("Unknown checked control class", path)
    return value


def verify_scope_controls(root: Path, checked: dict) -> None:
    for path, control in checked["controls"].items():
        if "owner" in control and control["kind"] in ("tracked_plan","untracked_plan","worktree_plan"):
            from knowledge_plan_controls import verify_control
            verify_control(root,path,control)
        elif control["kind"] in ("tracked_plan","worktree_plan"):
            from knowledge_plan_controls import path_identity
            path_identity(root,path)
            if (baseline_entry(root,path)!=control["entry"] or
                    git(root,"check-ignore","-q","--",path,allowed=(0,1)).returncode==0):
                scope_error("Approved control content or mode changed",path)


def scope_matches_intent(root: Path, receipt: dict, *, current: bool = False) -> dict | None:
    if "scope_check_ref" not in receipt:
        return None
    checked = read_scope_check(root, receipt["workflow_id"], receipt["scope_check_ref"],
                               receipt["scope_check_digest"])
    for key in ("plan_ref", "plan_digest", "planned_paths", "staging_ref", "staging_digest", "staging_schedule"):
        if checked[key] != receipt[key]:
            scope_error("Intent differs from approved scope check: " + key)
    if set(checked["controls"]) != set(receipt["control_paths"]):
        scope_error("Intent control paths differ from approved scope check")
    if current:
        verify_scope_controls(root, checked)
    return checked


def load_intent(root: Path, ref: str, expected: str, workflow: str) -> dict:
    receipt = evidence_json(root, ref, expected)
    try:
        if (set(receipt) not in (INTENT_FIELDS, STRICT_INTENT_FIELDS) or receipt["contract"] != INTENT_CONTRACT
                or receipt["workflow_id"] != workflow or type(receipt["enabled"]) is not bool
                or not isinstance(receipt["planned_paths"], list)
                or not all(isinstance(path, str) for path in receipt["planned_paths"])
                or not isinstance(receipt["approval_ref"], str) or not receipt["approval_ref"].strip()
                or not isinstance(receipt["plan_ref"], str) or not isinstance(receipt["baseline_ref"], str)
                or not isinstance(receipt["accuracy_docs"], dict)
                or not isinstance(receipt["control_paths"], list)
                or not all(isinstance(path, str) for path in receipt["control_paths"])):
            raise ValueError("Intent identity or shape mismatch")
        for key in ("plan_digest", "baseline_digest", "declaration_digest"):
            sha_arg(receipt[key])
        for key in ("initial_registry_digest", "staging_digest", "previous_intent_digest",
                    "previous_result_digest", "transition_registry_digest"):
            if receipt[key] is not None:
                sha_arg(receipt[key])
        if ((receipt["staging_ref"] is None) != (receipt["staging_digest"] is None)
                or (receipt["staging_ref"] is not None and not isinstance(receipt["staging_ref"], str))
                or canonical_digest(receipt["declaration"]) != receipt["declaration_digest"]):
            raise ValueError("Intent declaration or staging digest mismatch")
        if not all(isinstance(path, str) and isinstance(digest, str)
                   and re.fullmatch(r"[0-9a-f]{64}", digest)
                   for path, digest in receipt["accuracy_docs"].items()):
            raise ValueError("Invalid accuracy-doc evidence")
        snapshot = validate_policy_snapshot(receipt["policy_snapshot"], ref)
        if receipt["initial_registry_digest"] != snapshot["initial_registry_digest"]:
            raise ValueError("Registry baseline does not match pinned initialization")
        for name in ("previous_intent", "previous_result"):
            pointer, digest = receipt[name + "_ref"], receipt[name + "_digest"]
            if (pointer is None) != (digest is None) or (pointer is not None and not isinstance(pointer, str)):
                raise ValueError("Invalid lineage pointer")
            if pointer is not None:
                evidence_bytes(root, pointer, digest)
        if (not isinstance(receipt["fulfilled_docs"], list) or not all(isinstance(p, str) for p in receipt["fulfilled_docs"])
                or not isinstance(receipt["superseded_rationales"], list)
                or not all(isinstance(d, str) and re.fullmatch(r"[0-9a-f]{64}", d) for d in receipt["superseded_rationales"])):
            raise ValueError("Invalid carried obligations")
        if receipt["staging_ref"] is None and receipt["staging_schedule"] is not None:
            raise ValueError("Unexpected staging schedule")
        if receipt["staging_ref"] is not None and not isinstance(receipt["staging_schedule"], dict):
            raise ValueError("Missing staging schedule")
        planned = checked_paths(root, receipt["planned_paths"])
        if set(receipt) == STRICT_INTENT_FIELDS:
            scope_matches_intent(root, receipt)
        else:
            control_paths(root, workflow, receipt["plan_ref"], planned, receipt["control_paths"])
        before = registry_from_data(root, receipt["baseline_registry"])
        after = registry_from_data(root, receipt["prospective_registry"])
        transition, transition_digest = transition_for(root, receipt)
        if receipt["previous_intent_ref"] is None and (registry_identity(transition) != registry_identity(before)
                or transition_digest != receipt["initial_registry_digest"] or receipt["previous_result_ref"] is not None
                or receipt["fulfilled_docs"] or receipt["superseded_rationales"]):
            raise ValueError("Initial intent cannot carry revision evidence")
        if not receipt["enabled"]:
            if snapshot_enabled(snapshot) or receipt["declaration"] is not None or before or after:
                raise ValueError("Inactive intent cannot contain capture decisions")
        else:
            declaration = receipt["declaration"]
            if (not isinstance(declaration, dict) or set(declaration) != {"bootstrap", "targets", "changes", "rationales"}
                    or type(declaration["bootstrap"]) is not bool
                    or not isinstance(declaration["targets"], dict) or not isinstance(declaration["changes"], dict)
                    or not isinstance(declaration["rationales"], list)):
                raise ValueError("Missing normalized declaration")
            if not snapshot_enabled(snapshot) and not (snapshot["policy_mode"] == "opt_in"
                                                         and declaration["bootstrap"]):
                raise ValueError("Enabled intent contradicts pinned policy")
            if registry_identity(prospective_registry(root, before, declaration["changes"])) != registry_identity(after):
                raise ValueError("Prospective registry does not match intent operations")
    except (ValueError, TypeError, KeyError, AttributeError, argparse.ArgumentTypeError, CheckError) as exc:
        raise CheckError("evidence_unusable", f"Invalid knowledge intent: {exc}", ref) from exc
    return receipt


def current_registry(root: Path) -> tuple[dict[str, Row], str | None]:
    data = read_optional_bytes(root, INDEX)
    if data is None:
        return {}, None
    try:
        return parse_index(data.decode("utf-8-sig"), root), digest_bytes(data)
    except UnicodeError as exc:
        raise CheckError("index_malformed", "Index is not valid UTF-8", INDEX, exit_code=1) from exc


def registry_reconciliation(before: dict[str, Row], after: dict[str, Row], current: dict[str, Row],
                            initial_digest: str | None, actual_digest: str | None) -> tuple[list[dict], list[dict]]:
    findings, pending = [], []
    if initial_digest is not None and actual_digest is None:
        findings.append(finding("registry_removed", "Previously existing registry is missing", path=INDEX))
    if initial_digest is None and actual_digest is not None and not current:
        findings.append(finding("registry_unexpected_empty", "Empty bootstrap registry is not an approved operation", path=INDEX))
    for cap in sorted(set(before) | set(after) | set(current)):
        old, approved, actual = (row_identity(rows.get(cap)) for rows in (before, after, current))
        if actual != old and actual != approved:
            findings.append(finding("registry_conflict", "Actual row is neither baseline nor approved final row", cap, INDEX))
        elif actual != approved:
            pending.append(finding("registry_operation_pending", "Approved registry operation outstanding", cap, INDEX))
    if (registry_identity(before) == registry_identity(current)
            and initial_digest != actual_digest and actual_digest is not None):
        findings.append(finding("registry_unexpected_bytes", "Registry bytes changed without an approved semantic operation", path=INDEX))
    return findings, pending



def accepted_result(root: Path, ref: str, digest: str, workflow: str, intent_digest: str) -> dict:
    value = evidence_json(root, ref, digest)
    if (value.get("reconcile_contract") != RECONCILE_CONTRACT or value.get("phase") != "result"
            or value.get("workflow_id") != workflow or value.get("intent_digest") != intent_digest
            or value.get("outcome") not in ("pending", "passed", "enabled_no_capture_required", "not_enabled")
            or value.get("findings") != [] or not isinstance(value.get("pending"), list)):
        raise CheckError("evidence_unusable", "Expected accepted result for previous intent", ref)
    return value


def pending_keys(items: list) -> set:
    try:
        return {(item["code"], item["capability"], item["path"]) for item in items}
    except (TypeError, KeyError) as exc:
        raise CheckError("evidence_unusable", "Malformed pending obligations") from exc


def read_staging_schedule(root: Path, ref: str, digest: str | None = None, *, planning_only=False) -> dict:
    raw = evidence_bytes(root, ref, digest)
    value = strict_json(raw, ref, "staging_invalid")
    if unit_schedule(value):
        if not planning_only:
            raise CheckError("unit_staging_not_enabled",
                             "Logical schedule v2 requires an explicit read-only validation or checked core context", ref)
        # Explicit read-only format validation is also used during historical
        # verification; it does not authorize binding, dispatch or deferral.
        from knowledge_staging_schedule import validate_unit_schedule
        return validate_unit_schedule(value)
    if (not isinstance(value, dict) or set(value) != {"writer_dispatch_id", "before_writer_dispatch_ids"}
            or not isinstance(value["writer_dispatch_id"], str) or not value["writer_dispatch_id"].strip()
            or not isinstance(value["before_writer_dispatch_ids"], list)
            or not all(isinstance(item, str) and item.strip() for item in value["before_writer_dispatch_ids"])
            or len(set(value["before_writer_dispatch_ids"])) != len(value["before_writer_dispatch_ids"])
            or value["writer_dispatch_id"] in value["before_writer_dispatch_ids"]):
        raise CheckError("staging_invalid", "Expected unique earlier dispatch IDs and one writer deadline", ref)
    return value


def transition_for(root: Path, receipt: dict) -> tuple[dict[str, Row], str | None]:
    return registry_from_data(root, receipt["transition_registry"]), receipt["transition_registry_digest"]


def rationale_supersession(old: dict, new: dict, after: dict[str, Row], requested: set[str]) -> bool:
    # Only explicit, stronger capture decisions may replace old exceptions.
    # The prior receipt retains the exact old rationale and approval.
    used = set()
    for item in old["rationales"]:
        if any(all(candidate[key] == value for key, value in item.items() if key != "paths")
               and set(item["paths"]).issubset(candidate["paths"]) for candidate in new["rationales"]):
            continue
        digest = canonical_digest(item)
        if digest not in requested:
            return False
        cap = item["capability"]
        if cap != UNMAPPED:
            if cap not in new["targets"]:
                return False
        elif not item["paths"] or not all(any(row.matches(path) and name in new["targets"]
                                              for name, row in after.items()) for path in item["paths"]):
            return False
        used.add(digest)
    return used == requested


def revision_preserves(old: dict, new: dict, after: dict[str, Row], superseded: set[str]) -> bool:
    if old["bootstrap"] != new["bootstrap"] and old["bootstrap"]:
        return False
    for section in ("targets", "changes"):
        for cap, item in old[section].items():
            candidate = new[section].get(cap)
            if not candidate:
                return False
            for key, value in item.items():
                if key in ("tasks", "sources"):
                    if not set(value).issubset(candidate[key]):
                        return False
                elif value != candidate[key]:
                    return False
    return rationale_supersession(old, new, after, superseded)


def direct_plan_content_only(old_check, scope_check):
    """Only raw bytes of the same authoritative plan may differ.

    Scope, schedule, control membership, ownership and mode stay exact.
    This predicate alone is not ordinary revision authorization.
    """
    identity_fields = ("planned_paths", "staging_ref", "staging_digest", "staging_schedule",
                       "plan_ref", "policy_digest")
    if any(old_check[key] != scope_check[key] for key in identity_fields):
        return False
    old_controls, new_controls = old_check["controls"], scope_check["controls"]
    plan = old_check["plan_ref"]
    if set(old_controls) != set(new_controls) or plan not in old_controls:
        return False
    if any(old_controls[key] != new_controls[key] for key in old_controls if key != plan):
        return False
    before, after = old_controls[plan], new_controls[plan]
    if old_check.get("contract")!=scope_check.get("contract"):
        return False
    if old_check.get("contract")==SCOPE_CHECK_V2:
        from knowledge_plan_controls import content_only
        if before.get("kind") not in ("tracked_plan","untracked_plan","worktree_plan") or after.get("kind") not in ("tracked_plan","untracked_plan","worktree_plan"):
            return False
        if not content_only(before,after):
            return False
    elif before["kind"] not in ("tracked_plan","worktree_plan") or after["kind"] not in ("tracked_plan","worktree_plan"):
        return False
    return (before["entry"]["mode"] == after["entry"]["mode"]
            and before["entry"]["sha256"] == old_check["plan_digest"]
            and after["entry"]["sha256"] == scope_check["plan_digest"])


def bind_intent(root: Path, args: argparse.Namespace, output: dict, *, direct_revision=False, logical_plan=None,
                logical_preview=False, unit_chain=False) -> None:
    valid_workflow_id(args.workflow_id)
    paths = checked_paths(root, args.planned_path)
    plan_bytes = evidence_bytes(root, args.implementation_plan, args.approved_plan_sha256)
    baseline = evidence_bytes(root, args.baseline, args.baseline_sha256)
    # Pin the existing snapshot bytes, not a new policy resolution on approval.
    evidence_bytes(root, args.policy_snapshot, args.policy_snapshot_sha256)
    rows = status_preview(root, args, output,
                          initial_policy_sha256=None if args.previous_intent else args.policy_snapshot_sha256)
    snapshot = output["policy_snapshot"]
    scope_ref = getattr(args, "scope_check", None)
    scope_digest = getattr(args, "scope_check_sha256", None)
    if bool(scope_ref) != bool(scope_digest):
        scope_error("Scope check reference and SHA-256 required together")
    scope_check = None
    if scope_ref:
        scope_check = read_scope_check(root, args.workflow_id, scope_ref, scope_digest)
        if (scope_check["plan_ref"] != args.implementation_plan
                or scope_check["plan_digest"] != digest_bytes(plan_bytes)
                or scope_check["policy_digest"] != args.policy_snapshot_sha256
                or scope_check["planned_paths"] != sorted(paths)
                or scope_check["staging_ref"] != args.staging_ref
                or set(scope_check["controls"]) != set(args.control_path)):
            scope_error("Intent arguments differ from checked scope, policy, plan or staging")
        verify_scope_controls(root, scope_check)
        strict_v6_git_boundary(root,scope_check["controls"])
        controls = set(scope_check["controls"])
    else:
        controls = control_paths(root, args.workflow_id, args.implementation_plan, paths, args.control_path)
    all_delta = changed_paths_v2(root,args.baseline,controls=scope_check["controls"] if scope_check else None)
    delta = all_delta - controls
    prior = None
    previous = None
    previous_ref = getattr(args, "previous_result", None)
    previous_digest = getattr(args, "previous_result_sha256", None)
    superseded = set(getattr(args, "supersede_rationale", []))
    if bool(previous_ref) != bool(previous_digest) or ((previous_ref or superseded) and not args.previous_intent):
        raise CheckError("evidence_unusable", "Revision evidence requires previous intent and paired result hash")
    if bool(args.previous_intent) != bool(args.previous_intent_sha256):
        raise CheckError("evidence_unusable", "Previous intent ref and digest are required together")
    if args.previous_intent:
        prior = load_intent(root, args.previous_intent, args.previous_intent_sha256, args.workflow_id)
        if ("scope_check_ref" in prior) != bool(scope_check):
            scope_error("Revision cannot change scope evidence contract")
        if scope_check:
            old_check = scope_matches_intent(root, prior)
            if old_check.get("contract")!=scope_check.get("contract"):
                scope_error("Revision cannot change checked scope contract")
            changed_identity = any(old_check[key] != scope_check[key] for key in
                                   ("planned_paths", "controls", "staging_ref", "staging_digest", "staging_schedule"))
            if args.approval_ref == prior["approval_ref"] and changed_identity:
                if not direct_revision or not direct_plan_content_only(old_check, scope_check):
                    scope_error("Changed scope, controls or schedule requires new explicit approval")
        if (prior["baseline_ref"] != args.baseline or prior["baseline_digest"] != digest_bytes(baseline)
                or prior["plan_ref"] != args.implementation_plan or prior["policy_snapshot"] != snapshot
                or not set(prior["planned_paths"]).issubset(paths)
                or not set(prior["control_paths"]).issubset(controls)):
            raise CheckError("revision_conflict", "Revision must preserve original baseline, policy, plan path and scope", exit_code=1)
        old_delta = all_delta - set(prior["control_paths"])
        revised=None
        if scope_check and scope_check.get("verification_revision"):
            from knowledge_plan_contract import read_verification_revision
            revised=read_verification_revision(root,args.workflow_id,scope_check["verification_revision"])
            old_delta.discard(revised["path"])
        if old_delta - set(prior["planned_paths"]):
            raise CheckError("revision_unreconciled_delta",
                             "Unapproved prior mutation cannot be legitimized by revision: "+
                             ", ".join(sorted(old_delta-set(prior["planned_paths"]))),exit_code=1)
        if previous_ref:
            previous = accepted_result(root, previous_ref, previous_digest, args.workflow_id, args.previous_intent_sha256)
            for doc, digest in prior["accuracy_docs"].items():
                if digest_bytes(evidence_bytes(root, doc)) != digest:
                    raise CheckError("accuracy_doc_changed", "Accuracy evidence changed before revision approval", doc, exit_code=1)
            raw_registry = output["registry_digest"] if prior["enabled"] else None
            snapshot_paths=old_delta
            overrides=None
            if revised:
                snapshot_paths=set(previous.get("changed_paths",[]))
                if old_delta!=snapshot_paths-{revised["path"]}:
                    raise CheckError("revision_unreconciled_delta",
                                     "Current delta differs from last accepted result: "+
                                     ", ".join(sorted(old_delta.symmetric_difference(snapshot_paths-{revised["path"]}))),exit_code=1)
                prior_plan=evidence_json(root,revised["prior_plan_check"]["ref"],revised["prior_plan_check"]["sha256"])
                original_identity=prior_plan.get("verification_revision_identity")
                original_mode=(original_identity["mode"] if original_identity else
                               strict_json(baseline,args.baseline,"baseline_unusable")["entries"][revised["path"]]["mode"])
                overrides={revised["path"]:{"sha256":revised["original"]["sha256"],"mode":original_mode}}
            if previous.get("snapshot_digest") != review_snapshot(root, snapshot_paths, raw_registry, prior["accuracy_docs"],overrides=overrides):
                raise CheckError("revision_unreconciled_delta",
                                 "Current delta differs from last accepted result; path detail unavailable from opaque snapshot digest",
                                 exit_code=1)
        elif old_delta or prior["previous_result_ref"]:
            raise CheckError("evidence_unusable", "Revision with prior mutation requires last accepted result")
    elif delta:
        raise CheckError("baseline_not_current", "Initial aggregate baseline must precede first mutation", args.baseline)
    if delta - paths:
        raise CheckError("revision_scope_uncovered", "Aggregate delta exceeds approved cumulative paths", exit_code=1)

    enabled = bool(output["enabled"] or args.propose_opt_in_bootstrap or (prior and prior["enabled"]))
    if args.propose_opt_in_bootstrap and not (not prior and snapshot["policy_mode"] == "opt_in"
                                             and not output["enabled"] and output["registry_status"] == "missing"):
        raise CheckError("opt_in_proposal_invalid", "Explicit approval for initial missing opt-in registry required", exit_code=1)
    if prior and prior["enabled"] != enabled:
        raise CheckError("revision_conflict", "Revision cannot change knowledge enablement", exit_code=1)
    before = registry_from_data(root, prior["baseline_registry"]) if prior else rows
    initial_digest = snapshot["initial_registry_digest"]
    declaration = None
    after = before
    accuracy_docs = {}
    fulfilled_docs = set(prior["fulfilled_docs"]) if prior else set()
    if enabled:
        bootstrap, targets, changes, rationales = parse_v2_declaration(
            plan_bytes.decode("utf-8-sig"), args.implementation_plan)
        declaration = declaration_data(bootstrap, targets, changes, rationales)
        if args.propose_opt_in_bootstrap and not bootstrap:
            raise CheckError("opt_in_proposal_invalid", "Approved opt-in requires bootstrap declaration", exit_code=1)
        after = prospective_registry(root, before, changes)
        if prior:
            old = prior["declaration"]
            if direct_revision and args.approval_ref == prior["approval_ref"] and declaration != old:
                raise CheckError("revision_approval_required", "Direct revision cannot change knowledge declaration", exit_code=1)
            if superseded and args.approval_ref == prior["approval_ref"]:
                raise CheckError("revision_approval_required", "Supersession needs a new explicit approval", exit_code=1)
            if not revision_preserves(old, declaration, after, superseded):
                raise CheckError("revision_obligation_removed", "Revision cannot erase prior approved obligations", exit_code=1)
            previous_after = registry_from_data(root, prior["prospective_registry"])
            transition, transition_digest = transition_for(root, prior)
            conflicts, _ = registry_reconciliation(transition, previous_after, rows, transition_digest,
                                                    output["registry_digest"])
            if conflicts:
                output["findings"].extend(conflicts)
                return
            if previous:
                if (previous.get("actual_registry") != registry_data(rows)
                        or previous.get("registry_digest") != output["registry_digest"]):
                    raise CheckError("revision_conflict", "Registry differs from last accepted result", INDEX, exit_code=1)
                pending = pending_keys(previous["pending"])
                fulfilled_docs.update(target["doc"] for cap, target in old["targets"].items()
                                      if ("target_doc_pending", cap, target["doc"]) not in pending)
            for doc in fulfilled_docs:
                if doc not in delta or not (read_optional_bytes(root, doc) or b"").strip():
                    raise CheckError("completed_obligation_rolled_back", "Previously completed doc is no longer fulfilled", doc, exit_code=1)
        output["findings"].extend(prospective_findings(
            root, before, after, targets, changes, rationales, paths, bootstrap,
            initial_digest is None, prior["declaration"]["targets"] if prior else None))
        if output["findings"]:
            return
        for rationale in rationales:
            if rationale["code"] == "docs_still_accurate":
                doc = after[rationale["capability"]].doc
                accuracy_docs[doc] = digest_bytes(evidence_bytes(root, doc))
        promoted = {target["doc"] for target in targets.values()}
        if prior and any(accuracy_docs.get(doc) != digest and doc not in promoted
                         for doc, digest in prior["accuracy_docs"].items()):
            raise CheckError("revision_obligation_removed", "Prior accuracy evidence changed", exit_code=1)
    else:
        before = after = {}
        if snapshot["policy_mode"] == "opt_in" and output["registry_status"] != "missing":
            raise CheckError("registry_conflict", "Inactive opt-in cannot silently acquire a registry", INDEX, exit_code=1)
    staging_digest = None
    staging_schedule = None
    if args.staging_ref:
        staging_digest = digest_bytes(evidence_bytes(root, args.staging_ref))
        staging_schedule = read_staging_schedule(root, args.staging_ref, staging_digest,
                                                 planning_only=logical_plan is not None)
        if unit_schedule(staging_schedule):
            from knowledge_staging_schedule import logical_migration
            migration=logical_migration(logical_plan)
            if (logical_plan is None or scope_check is None or not enabled
                    or (prior is not None and (migration is None or direct_revision or args.approval_ref==prior["approval_ref"]))
                    or (prior is None and migration is not None)
                    or logical_plan.get("plan_digest") != digest_bytes(plan_bytes)
                    or logical_plan.get("scope_check") != {"ref":scope_ref,"sha256":scope_digest}
                    or (args.approval_ref == "candidate-only") != logical_preview
                    or (logical_preview and migration is None)):
                raise CheckError("unit_staging_not_enabled", "Logical staging requires checked fresh or migrated core binding")
            from knowledge_execution_units import verify_source, verify_staging_plan
            # `unit_chain` comes only from the checked core binding's verified S profile.
            verify_source(logical_plan, plan_bytes, chain=unit_chain)
            verify_staging_plan(logical_plan, scope_check, plan_bytes)
    receipt = {"contract": INTENT_CONTRACT, "workflow_id": args.workflow_id,
               "approval_ref": args.approval_ref, "plan_ref": args.implementation_plan,
               "plan_digest": digest_bytes(plan_bytes), "planned_paths": sorted(paths),
               "declaration": declaration, "declaration_digest": canonical_digest(declaration),
               "policy_snapshot": snapshot, "enabled": enabled, "initial_registry_digest": initial_digest,
               "baseline_registry": registry_data(before), "prospective_registry": registry_data(after),
               "baseline_ref": args.baseline, "baseline_digest": digest_bytes(baseline),
               "accuracy_docs": accuracy_docs, "staging_ref": args.staging_ref,
               "staging_digest": staging_digest, "previous_intent_digest": args.previous_intent_sha256,
               "control_paths": sorted(controls), "previous_intent_ref": args.previous_intent,
               "previous_result_ref": previous_ref, "previous_result_digest": previous_digest,
               "transition_registry": registry_data(rows if enabled else {}),
               "transition_registry_digest": output["registry_digest"],
               "fulfilled_docs": sorted(fulfilled_docs), "superseded_rationales": sorted(superseded),
               "staging_schedule": staging_schedule}
    if scope_check:
        receipt.update(scope_check_ref=scope_ref, scope_check_digest=scope_digest)
        scope_matches_intent(root, receipt, current=True)
    if prior and unit_schedule(staging_schedule):
        from knowledge_execution_units import verify_pre_migration_intent
        verify_pre_migration_intent(prior,receipt,logical_plan)
    output.update(knowledge_intent=receipt, enabled=enabled, outcome="passed" if enabled else "not_enabled")


def review_snapshot(root: Path, changed: set[str], raw_registry: str | None, accuracy: dict, *, overrides=None,
                    live=no_classification) -> str:
    files = {}
    for path in sorted(changed):
        if overrides and path in overrides:
            files[path]=overrides[path]
            continue
        with live(path):
            data = read_optional_bytes(root, path)
            files[path] = None if data is None else {
                "sha256": digest_bytes(data), "mode": stat.S_IMODE((root / path).lstat().st_mode)}
    return canonical_digest({"files": files, "registry": raw_registry, "accuracy_docs": accuracy})


def compare_review_receipt(root: Path, args: argparse.Namespace, output: dict, outcome: str) -> None:
    if args.phase != "complete":
        return
    reviewed = evidence_json(root, args.review_receipt, args.review_receipt_sha256)
    if (reviewed.get("reconcile_contract") != RECONCILE_CONTRACT or reviewed.get("phase") != "review"
            or reviewed.get("workflow_id") != args.workflow_id or reviewed.get("intent_digest") != args.intent_sha256
            or reviewed.get("outcome") != outcome or reviewed.get("findings") != []
            or reviewed.get("pending") != [] or reviewed.get("snapshot_digest") != output["snapshot_digest"]):
        output["findings"].append(finding("review_snapshot_mismatch", "Accepted review must cover the final relevant delta"))


def compare_previous_result(root: Path, args: argparse.Namespace, output: dict) -> None:
    if not args.previous_result:
        return
    previous = evidence_json(root, args.previous_result, args.previous_result_sha256)
    if (previous.get("reconcile_contract") != RECONCILE_CONTRACT or previous.get("phase") != "result"
            or previous.get("workflow_id") != args.workflow_id or previous.get("intent_digest") != args.intent_sha256
            or previous.get("outcome") not in ("pending", "passed", "enabled_no_capture_required", "not_enabled")
            or previous.get("findings") != [] or not isinstance(previous.get("pending"), list)):
        raise CheckError("evidence_unusable", "Previous result is not an accepted checkpoint for this intent")
    schedule = output.get("staging_schedule") or {}
    if output["pending"] and previous.get("dispatch_id") == schedule.get("writer_dispatch_id"):
        if schedule.get("writer_dispatch_id"):
            output["findings"].append(finding("staging_deadline_reached", "Writer deadline has already been reached"))
    if pending_keys(output["pending"]) - pending_keys(previous["pending"]):
        output["findings"].append(finding("completed_obligation_rolled_back", "Previously fulfilled obligation is pending again"))
    if ("actual_registry" in output and previous.get("actual_registry") == output["actual_registry"]
            and previous.get("registry_digest") != output["registry_digest"]):
        output["findings"].append(finding("registry_conflict", "Registry bytes changed since prior accepted result without a semantic operation", path=INDEX))


def reconcile_intent(root: Path, args: argparse.Namespace, output: dict, *, observe_policy_drift: bool = True,
                     logical_context=None, observe_live: bool = False) -> None:
    # observe_live is supplied only by core for verified S logical preflight/result: it classifies the live reads
    # (candidate delta, registry, accuracy/target docs, final snapshot) as observation failures. No CLI field sets it.
    valid_workflow_id(args.workflow_id)
    receipt = getattr(args, "loaded_intent", None) or load_intent(root, args.intent, args.intent_sha256, args.workflow_id)
    schedule,amendment_head=getattr(args,"verified_schedule",(receipt["staging_schedule"],None))
    state_ref=getattr(args,"schedule_state",None)
    state_sha=getattr(args,"schedule_state_sha256",None)
    if bool(state_ref)!=bool(state_sha):
        raise CheckError("evidence_unusable","Schedule state and SHA-256 required together")
    if state_ref:
        if state_ref!=f"{RUNTIME_PREFIX}{args.workflow_id}.json":
            scope_error("Schedule state must be canonical runtime")
        ignored_runtime_ref(root,args.workflow_id,state_ref)
        state=evidence_json(root,state_ref,state_sha)
        from knowledge_core import context,pointer
        k,bound,workflow=context(root,state)
        if k["intent"]!={"ref":args.intent,"sha256":args.intent_sha256} or bound!=receipt:
            scope_error("Schedule state differs from bound intent")
        from knowledge_staging_schedule import effective_schedule
        schedule,amendment_head=effective_schedule(root,state,receipt)
        if args.phase=="result":
            boundary=pointer(root,workflow,k["outstanding_boundary"])
            if (boundary["dispatch_id"]!=args.dispatch_id or boundary["state"]=="TESTING" and args.allow_pending
                    or boundary["baseline"]!={"ref":args.dispatch_baseline,"sha256":args.dispatch_baseline_sha256}):
                scope_error("Schedule state differs from actual armed dispatch baseline")
    logical = unit_schedule(receipt["staging_schedule"]) or unit_schedule(schedule)
    migration_anchor=None
    if logical:
        # No CLI switch or Namespace field authorizes this adapter. The core
        # facade supplies a verified runtime context and ordinary outcome.
        if (logical_context is None or not unit_schedule(schedule)
                or receipt["staging_schedule"] != schedule or amendment_head is not None
                or receipt.get("enabled") is not True):
            raise CheckError("unit_staging_not_enabled", "Logical staging requires verified core context")
        from knowledge_staging_schedule import dispatch_authority,validate_migration
        boundary, ordinary_success = logical_context[:2]
        migration_anchor=validate_migration(receipt,schedule,logical_context[2] if len(logical_context)==3 else None)
        if args.phase == "result":
            if (not isinstance(boundary, dict) or type(ordinary_success) is not bool
                    or boundary.get("workflow_id") != args.workflow_id
                    or boundary.get("intent_digest") != args.intent_sha256
                    or boundary.get("dispatch_id") != args.dispatch_id
                    or boundary.get("baseline") != {"ref":args.dispatch_baseline,"sha256":args.dispatch_baseline_sha256}):
                raise CheckError("unit_staging_invalid", "Logical reconciliation boundary differs")
            kind, identity = dispatch_authority(schedule, boundary)
            if boundary.get("staging_slot") != identity:
                raise CheckError("unit_staging_invalid", "Logical reconciliation reservation differs")
            allowed = kind == "earlier" or (kind == "writer" and not ordinary_success)
            if args.allow_pending != allowed:
                raise CheckError("unit_staging_invalid", "Pending permission differs from checked ordinary outcome")
        elif boundary is not None or ordinary_success is not None or args.allow_pending:
            raise CheckError("unit_staging_invalid", "Only a checked result may leave logical debt")
    output.update(reconcile_contract=RECONCILE_CONTRACT, phase=args.phase, workflow_id=args.workflow_id,
                  intent_digest=args.intent_sha256, enabled=receipt["enabled"], pending=[], snapshot_digest=None,
                  dispatch_id=getattr(args, "dispatch_id", None), staging_schedule=schedule)
    if amendment_head is not None:
        output["staging_amendment"]=amendment_head
    live = live_observation(output) if observe_live else no_classification
    plan = receipt["plan_ref"]
    plan_data = evidence_bytes(root, plan, receipt["plan_digest"])
    evidence_bytes(root, receipt["baseline_ref"], receipt["baseline_digest"])
    if args.phase == "result":
        if not args.dispatch_baseline or not args.dispatch_baseline_sha256:
            raise CheckError("evidence_unusable", "Result requires verified dispatch baseline and digest")
        evidence_bytes(root, args.dispatch_baseline, args.dispatch_baseline_sha256)
    elif args.dispatch_baseline or args.dispatch_baseline_sha256 or args.allow_pending:
        raise CheckError("evidence_unusable", "Dispatch baseline and pending apply only to result")
    if args.phase == "complete":
        if not args.review_receipt or not args.review_receipt_sha256:
            raise CheckError("evidence_unusable", "Completion requires the accepted review-readiness receipt")
    elif args.review_receipt or args.review_receipt_sha256:
        raise CheckError("evidence_unusable", "Review receipt applies only to completion")
    if bool(args.previous_result) != bool(args.previous_result_sha256):
        raise CheckError("evidence_unusable", "Previous result ref and digest must be supplied together")
    if args.allow_pending:
        if not receipt["staging_ref"]:
            raise CheckError("evidence_unusable", "Pending requires approved staging evidence")
        pinned = read_staging_schedule(root, receipt["staging_ref"], receipt["staging_digest"],
                                       planning_only=logical)
        if logical and pinned != schedule:
            raise CheckError("unit_staging_invalid", "Logical staging differs from pinned evidence")
        if not logical and (not schedule or getattr(args, "dispatch_id", None) not in schedule["before_writer_dispatch_ids"]):
            raise CheckError("staging_deadline_reached", "Dispatch is not approved to leave knowledge pending", exit_code=1)
    snapshot = receipt["policy_snapshot"]
    # Bound core enforcement consumes the immutable approved policy; the
    # live project configuration is only used for optional drift telemetry.
    # Standalone reconciliation and existing pilot callers retain their
    # inspection behavior. Never substitute a fabricated no-drift result.
    output["policy_drift"] = None
    if observe_policy_drift:
        mode, _ = resolve_knowledge_policy(root)
        output["policy_drift"] = mode != snapshot["policy_mode"]
    paths = set(receipt["planned_paths"])
    checked = scope_matches_intent(root, receipt, current=True)
    if checked is not None:
        strict_v6_git_boundary(root,checked["controls"])
        controls = set(args.control_path or receipt["control_paths"])
    else:
        controls = control_paths(root, args.workflow_id, plan, paths, args.control_path or receipt["control_paths"])
    if controls != set(receipt["control_paths"]):
        raise CheckError("evidence_unusable", "Control artifact scope differs from approved intent")
    trusted=checked["controls"] if checked else None
    aggregate = changed_paths_v2(root, receipt["baseline_ref"],controls=trusted,live=live) - controls
    dispatch = (aggregate if args.dispatch_baseline == receipt["baseline_ref"] else
                changed_paths_v2(root, args.dispatch_baseline,controls=trusted,live=live) - controls) if args.phase == "result" else set()
    delta = aggregate | dispatch
    output["changed_paths"] = sorted(delta)
    for path in sorted(delta - paths):
        output["findings"].append(finding("actual_path_unapproved", "Actual path is outside approved exact scope", path=path))
    if not receipt["enabled"]:
        if snapshot["policy_mode"] == "opt_in" and read_optional_bytes(root, INDEX) is not None:
            output["findings"].append(finding("registry_conflict", "Inactive opt-in registry appeared without approved bootstrap", path=INDEX))
        compare_previous_result(root, args, output)
        if not output["findings"]:
            output["snapshot_digest"] = review_snapshot(root, aggregate, None, {})
            compare_review_receipt(root, args, output, "not_enabled")
            output["outcome"] = "not_enabled"
        return
    bootstrap, targets, changes, rationales = parse_v2_declaration(plan_data.decode("utf-8-sig"), plan)
    declaration = declaration_data(bootstrap, targets, changes, rationales)
    if canonical_digest(declaration) != receipt["declaration_digest"]:
        raise CheckError("evidence_unusable", "Normalized declaration differs from approved intent", plan)
    before = registry_from_data(root, receipt["baseline_registry"])
    after = registry_from_data(root, receipt["prospective_registry"])
    with live(INDEX):
        current, raw_digest = current_registry(root)
    transition, transition_digest = transition_for(root, receipt)
    conflicts, pending = registry_reconciliation(transition, after, current, transition_digest, raw_digest)
    if receipt["initial_registry_digest"] is not None and raw_digest is None:
        if not any(item["code"] == "registry_removed" for item in conflicts):
            conflicts.append(finding("registry_removed", "Original registry is missing", path=INDEX))
    output["findings"].extend(conflicts)
    output["pending"].extend(pending)
    output["actual_registry"] = registry_data(current)
    output["registry_digest"] = raw_digest

    covered = {(item["capability"], path) for item in rationales for path in item["paths"]}
    declared_docs = {target["doc"] for target in targets.values()}
    for path in sorted(delta):
        if path == INDEX:
            if not changes:
                output["findings"].append(finding("registry_mutation_undeclared", "No approved registry operation", path=path))
            continue
        if is_domain_doc(path):
            if path not in declared_docs:
                output["findings"].append(finding("doc_capability_undeclared", "Actual doc has no approved target", path=path))
            continue
        caps = {cap for cap, row in before.items() if row.matches(path)} | {
            cap for cap, row in after.items() if row.matches(path)}
        for cap in sorted(caps or {UNMAPPED}):
            if cap not in targets and (cap, path) not in covered:
                output["findings"].append(finding("actual_capability_uncovered", "Actual path lacks an approved decision", cap, path))

    for doc, digest in receipt["accuracy_docs"].items():
        with live(doc):
            data = read_optional_bytes(root, doc)
        if data is None or digest_bytes(data) != digest:
            output["findings"].append(finding("accuracy_doc_changed", "Verified register-only/accuracy doc changed", path=doc))
    # Reuse history and aggregate-delta semantics from v1. Only not-yet-written
    # obligations can be pending; deletion/empty or invalid written docs are findings.
    plan_path = workspace_path(root, plan, "Implementation plan")
    for cap, target in targets.items():
        doc = target["doc"]
        with live(doc):
            data = read_optional_bytes(root, doc)
        if doc not in aggregate:
            if doc in receipt["fulfilled_docs"]:
                output["findings"].append(finding("completed_obligation_rolled_back", "Previously fulfilled doc reverted across revision", cap, doc))
            output["pending"].append(finding("target_doc_pending", "Approved doc is absent from aggregate delta", cap, doc))
            if target["operation"] == "update" and data is None:
                output["findings"].append(finding("target_doc_missing", "Existing approved doc disappeared", cap, doc))
            continue
        if data is None or not data.strip():
            output["findings"].append(finding("target_doc_missing" if data is None else "target_doc_empty",
                                               "Changed target requires nonempty content", cap, doc))
            continue
        ignored = git(root, "check-ignore", "-q", "--", plan, allowed=(0, 1)).returncode == 0
        with live(doc):
            text = data.decode("utf-8-sig")
        history_ok = (re.search(rf"(?<![\w-]){re.escape(args.workflow_id)}(?![\w-])", text)
                      if ignored else history_link(text, root / doc, plan_path.parent))
        if not history_ok:
            output["findings"].append(finding("history_reference_missing", "Changed target lacks approved plan/workflow history", cap, doc))
    if changes and registry_identity(current) == registry_identity(after) and INDEX not in aggregate:
        output["findings"].append(finding("index_delta_missing", "Approved registry mutation absent from aggregate delta", path=INDEX))
    compare_previous_result(root, args, output)
    if output["pending"] and not args.allow_pending and args.phase != "preflight":
        output["findings"].extend(output["pending"])
    if output["findings"]:
        return
    if args.phase == "preflight":
        if migration_anchor is not None and not args.previous_result:
            from knowledge_staging_schedule import verify_migration_preflight
            verify_migration_preflight(migration_anchor,output,
                snapshot=review_snapshot(root,aggregate,raw_digest,receipt["accuracy_docs"]))
        output["outcome"] = "ready"
        return
    output["snapshot_digest"] = review_snapshot(root, aggregate, raw_digest, receipt["accuracy_docs"], live=live)
    if output["pending"]:
        output["outcome"] = "pending"
        return
    outcome = "passed" if targets or changes else "enabled_no_capture_required"
    compare_review_receipt(root, args, output, outcome)
    output["outcome"] = outcome



def arguments(argv: list[str]) -> argparse.Namespace:
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in MODES:
        command = modes.add_parser(mode, allow_abbrev=False)
        command.add_argument("--root", type=Path, default=Path("."))
        if mode == "baseline":
            command.add_argument("--contract", choices=("v2",), required=True)
            continue
        if mode in ("intent", "reconcile"):
            command.add_argument("--contract", choices=("v2",), required=True)
            command.add_argument("--workflow-id", required=True, type=nonblank)
            command.add_argument("--control-path", action="append", default=[])
            if mode == "intent":
                command.add_argument("--implementation-plan", required=True)
                command.add_argument("--approved-plan-sha256", required=True, type=sha_arg)
                command.add_argument("--approval-ref", required=True, type=nonblank)
                command.add_argument("--planned-path", action="append", default=[])
                command.add_argument("--baseline", required=True)
                command.add_argument("--baseline-sha256", required=True, type=sha_arg)
                command.add_argument("--policy-snapshot", required=True)
                command.add_argument("--policy-snapshot-sha256", required=True, type=sha_arg)
                command.add_argument("--propose-opt-in-bootstrap", action="store_true")
                command.add_argument("--staging-ref")
                command.add_argument("--scope-check")
                command.add_argument("--scope-check-sha256", type=sha_arg)
                command.add_argument("--previous-intent")
                command.add_argument("--previous-intent-sha256", type=sha_arg)
                command.add_argument("--previous-result")
                command.add_argument("--previous-result-sha256", type=sha_arg)
                command.add_argument("--supersede-rationale", action="append", type=sha_arg, default=[])
            else:
                command.add_argument("--phase", choices=("preflight", "result", "review", "complete"), required=True)
                command.add_argument("--intent", required=True)
                command.add_argument("--intent-sha256", required=True, type=sha_arg)
                command.add_argument("--dispatch-baseline")
                command.add_argument("--dispatch-baseline-sha256", type=sha_arg)
                command.add_argument("--allow-pending", action="store_true")
                command.add_argument("--dispatch-id")
                command.add_argument("--previous-result")
                command.add_argument("--previous-result-sha256", type=sha_arg)
                command.add_argument("--review-receipt")
                command.add_argument("--review-receipt-sha256", type=sha_arg)
                command.add_argument("--schedule-state")
                command.add_argument("--schedule-state-sha256", type=sha_arg)
            continue
        if mode in ("status", "prospective"):
            command.add_argument("--contract", choices=("v2",), required=True)
            command.add_argument("--policy-snapshot", help="Workspace-relative JSON snapshot from a prior preview")
            if mode == "prospective":
                command.add_argument("--implementation-plan", required=True)
                command.add_argument("--planned-path", action="append", default=[])
                command.add_argument("--propose-opt-in-bootstrap", action="store_true")
            continue
        # Check mode-specific required inputs only after workspace opt-in.
        if mode != "stale":
            command.add_argument("--implementation-plan")
        if mode == "plan":
            command.add_argument("--planned-path", action="append", default=[])
        if mode in ("result", "complete"):
            command.add_argument("--baseline")
        if mode == "complete":
            command.add_argument("--workflow-id")
        if mode == "stale":
            command.add_argument("--capability", action="append", default=[])
    return parser.parse_args(argv)


def check(args: argparse.Namespace, output: dict) -> None:
    root = args.root.resolve(strict=True)
    if not root.is_dir():
        raise CheckError("input_unreadable", "Root must be a directory")
    if args.mode == "baseline":
        output["baseline"] = capture_v2_baseline(root)
        return
    if args.mode == "status":
        status_preview(root, args, output)
        return
    if args.mode == "prospective":
        prospective_preview(root, args, output)
        return
    if args.mode == "intent":
        bind_intent(root, args, output)
        return
    if args.mode == "reconcile":
        reconcile_intent(root, args, output)
        return
    index = workspace_path(root, INDEX, "Index")
    try:
        (root / INDEX).lstat()
    except (FileNotFoundError, NotADirectoryError):
        output["outcome"] = "not_enabled"
        return
    output["enabled"] = True
    if args.mode == "plan" and not args.planned_path:
        raise CheckError("planned_paths_missing", "Supply at least one --planned-path")
    rows = parse_index(read_text(index, INDEX), root)
    if args.mode == "stale":
        output["findings"].extend(finding("unknown_capability", "Capability does not name an index row", cap, INDEX)
                                  for cap in args.capability if cap not in rows)
        output["stale"] = stale_docs(root, rows, set(args.capability))
        return
    plan = workspace_path(root, args.implementation_plan, "Implementation plan")
    targets, rationales = parse_declaration(read_text(plan, args.implementation_plan), args.implementation_plan)
    doc_paths = {cap: workspace_path(root, target.doc, "Target doc") for cap, target in targets.items()}
    if args.mode == "plan":
        paths = set(args.planned_path)
        for path in paths:
            workspace_path(root, path, "Planned path")
        output["findings"] = plan_findings(root, rows, targets, rationales, paths, doc_paths)
        return
    if args.mode == "complete" and not (args.workflow_id and args.workflow_id.strip()):
        raise CheckError("input_unreadable", "Supply a nonblank --workflow-id")
    changed = changed_paths(root, args.baseline)
    output["findings"], output["deviations"] = result_findings(changed, rows, targets, rationales)
    if args.mode == "complete":
        output["findings"].extend(completion_findings(root, args.implementation_plan, plan.parent, args.workflow_id,
                                                      changed, rows, targets, doc_paths))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv and argv[0] in MODES else None
    output = {"mode": mode, "enabled": False, "outcome": "passed", "findings": []}
    if mode in ("result", "complete"):
        output["deviations"] = []
    if mode == "stale":
        output["stale"] = []
    try:
        args = arguments(argv)
    except CheckError as exc:
        output["outcome"] = "error"
        output["findings"] = [finding(exc.code, str(exc), path=exc.path)]
        print(json.dumps(output))
        return exc.exit_code
    exit_code = 0
    try:
        check(args, output)
        if output["findings"] and mode != "stale":
            output["outcome"] = "failed"
            exit_code = 1
    except (CheckError, OSError, RuntimeError, UnicodeError) as exc:
        if isinstance(exc, CheckError):
            code, path, error_exit = exc.code, exc.path, exc.exit_code
        else:
            code, path, error_exit = "input_unreadable", None, 2
        error_finding = finding(code, str(exc), path=path)
        error_finding.update(getattr(exc, "finding_details", {}))
        if mode == "stale":
            output["findings"].append(error_finding)
            output["outcome"] = "unavailable"
        else:
            output["findings"] = [error_finding]
            exit_code = error_exit
            output["outcome"] = "failed" if exit_code == 1 else "error"
    output["findings"].sort(key=lambda item: (item["code"], item["capability"] or "", item["path"] or ""))
    print(json.dumps(output))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
