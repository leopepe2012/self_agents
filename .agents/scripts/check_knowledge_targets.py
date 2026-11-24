#!/usr/bin/env python3
"""Check capability decisions against planned paths, verified deltas, or Git history."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.dont_write_bytecode = True

DOMAIN = "docs/domain/"
INDEX = DOMAIN + "index.md"
TARGETS = "knowledge_targets"
RATIONALES = "no_knowledge_rationale"
UNMAPPED = "unmapped"
MODES = ("plan", "result", "complete", "stale", "status", "prospective")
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


def fenced_parts(text: str):
    """Yield (text lines, fence closed), with None for unfenced Markdown."""
    lines = []
    delimiter = ""
    fence_indent = 0
    for line in text.splitlines():
        match = FENCE.fullmatch(line)
        if not delimiter and match and not (match[1][0] == "`" and "`" in match[2]):
            yield lines, None
            lines = []
            delimiter = match[1]
            fence_indent = match.start(1)
        elif delimiter and match and match[1].startswith(delimiter) and not match[2].strip():
            yield lines, True
            lines = []
            delimiter = ""
        else:
            indent = len(line) - len(line.lstrip(" "))
            lines.append(line[min(indent, fence_indent):] if delimiter else line)
    yield lines, False if delimiter else None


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
        code: str = "git_unavailable") -> subprocess.CompletedProcess[bytes]:
    try:
        result = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", *args], cwd=root, capture_output=True, check=False,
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


def tracked_delta(root: Path, head: str) -> set[str]:
    # Git can run external clean filters even with --no-ext-diff. Refuse evidence
    # that needs one rather than run it or compare the unfiltered bytes instead.
    keys = git(root, "config", "--null", "--name-only", "--get-regexp",
               r"^filter\..*\.(clean|process)$", allowed=(0, 1)).stdout
    drivers = sorted({key.rsplit(".", 1)[0] for key in git_paths(keys)})
    options = [arg for driver in drivers for setting in ("clean=", "process=", "required=true")
               for arg in ("-c", f"{driver}.{setting}")]
    # Numstat filters out stat- and mode-only updates. Raw status preserves empty adds/deletes.
    # Unlike porcelain diff, diff-index does not refresh and rewrite the index.
    records = iter(git_paths(git(root, *options, "diff-index", "--raw", "--numstat", "--no-renames",
                                 "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty",
                                 "-z", head, "--").stdout))
    candidates = set()
    for record in records:
        if record.startswith(":"):
            path = next(records)
            if record[-1] in "ADTU":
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


def read_optional_bytes(root: Path, relative: str) -> bytes | None:
    """Read a regular workspace file, without following symlinks or junctions.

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
    return path.read_bytes()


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


def status_preview(root: Path, args: argparse.Namespace, output: dict) -> dict[str, Row]:
    """Explicit v2 inspection; never writes, authorizes mutation, or gates v1."""
    output.update(knowledge_contract="v2", policy_mode=None, policy_origin=None,
                  enabled=None, registry_status=None, registry_digest=None,
                  initialization_required=None, policy_snapshot=None, policy_drift=None)
    current_mode, current_origin = resolve_knowledge_policy(root)
    snapshot = None
    if args.policy_snapshot is not None:
        data = read_optional_bytes(root, args.policy_snapshot)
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
        doc, globs = change["doc"], change["sources"]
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
                         bootstrap: bool, missing: bool) -> list[dict]:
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
        if target["operation"] == "create" and data is not None:
            add("create_existing_doc", "Target already exists", cap, doc)
        elif target["operation"] == "update" and data is None:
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


def prospective_preview(root: Path, args: argparse.Namespace, output: dict) -> None:
    rows = status_preview(root, args, output)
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


def arguments(argv: list[str]) -> argparse.Namespace:
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in MODES:
        command = modes.add_parser(mode, allow_abbrev=False)
        command.add_argument("--root", type=Path, default=Path("."))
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
    if args.mode == "status":
        status_preview(root, args, output)
        return
    if args.mode == "prospective":
        prospective_preview(root, args, output)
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
