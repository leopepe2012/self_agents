"""Documentation hygiene guard for the v2 activation release candidate."""
import os
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORCH = ROOT / ".agents/orchestration"
LEGACY_MAINTENANCE = ROOT / "docs/maintenance"
MAINTENANCE = ROOT / ".agents/maintenance"
KNOWLEDGE = MAINTENANCE / "knowledge"
REMOVED = re.compile(r"KNOWLEDGE_V2_(?:B0[1-5]|ACTIVATION_DESIGN)\.md")

# The six maintenance documents move as a set; subfolders and names are kept.
MOVES = {
    f"docs/maintenance/{name}": f".agents/maintenance/{name}"
    for name in (
        "jev/2026-11-24-jev-v3.2-evaluation-protocol.md",
        "jev/2026-11-24-jev-v3.2-validation-report.md",
        "knowledge/KNOWLEDGE_V2_RELEASE.md",
        "knowledge/KNOWLEDGE_V2_SMOKE.md",
        "testing/2026-10-19-pre-partition-live-pilot-runbook.md",
        "testing/2026-10-21-pre-efficiency-live-pilot-runbook.md",
    )
}
_JEV = "docs/maintenance/jev/2026-11-24-jev-v3.2-evaluation-protocol.md"
_JEV_REPORT = "docs/maintenance/jev/2026-11-24-jev-v3.2-validation-report.md"
_REL = "docs/maintenance/knowledge/KNOWLEDGE_V2_RELEASE.md"
_SMOKE = "docs/maintenance/knowledge/KNOWLEDGE_V2_SMOKE.md"
_PILOT1 = "docs/maintenance/testing/2026-10-19-pre-partition-live-pilot-runbook.md"
_PILOT2 = "docs/maintenance/testing/2026-10-21-pre-efficiency-live-pilot-runbook.md"
_RT = ".agents/orchestration/contracts/RUNTIME_CONTRACT.md"
_PLAN = ".agents/orchestration/contracts/PLANNING_CONTRACT.md"
_DISP = ".agents/orchestration/contracts/DISPATCH_CONTRACT.md"
# Baseline local-link inventory of the six documents before the move (source, resolved target,
# fragment), with multiplicity, captured from the pre-move checkout.
BASELINE_LINKS = Counter(
    [
        (_JEV_REPORT, _JEV, ""),
        (_REL, _RT, "default-v6-core-lifecycle"),
        (_REL, _PLAN, ""),
        (_REL, _DISP, ""),
        (_REL, _RT, "f03-signed-and-local-cooperative-owner-recovery"),
        (_REL, _SMOKE, "default-core-installed-acceptance"),
        (_REL, _SMOKE, "4-local-acceptance-record-s5"),
        (_SMOKE, _REL, ""),
        (_SMOKE, _RT, "default-v6-core-lifecycle"),
        (_SMOKE, _REL, "scope-and-baseline"),
        (_SMOKE, _PLAN, "supplied-implementation-plan-reuse"),
        (_SMOKE, _RT, "default-v6-core-lifecycle"),
        (_SMOKE, _RT, "default-v6-core-lifecycle"),
        (_SMOKE, _RT, "f03-signed-and-local-cooperative-owner-recovery"),
        (_SMOKE, _REL, "frozen-invariant-traceability"),
        (_PILOT2, _PILOT1, ""),
    ]
)
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")


def _slug(heading):
    heading = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", heading))


def _anchors(path):
    anchors, fence = set(), False
    for line in path.read_text(encoding="utf-8").splitlines():
        anchors.update(re.findall(r"<a\s+(?:id|name)=[\"']([^\"']+)[\"']", line))
        if re.match(r"\s*(```|~~~)", line):
            fence = not fence
        elif not fence and HEADING.match(line):
            anchors.add(_slug(HEADING.match(line).group(1)))
    return anchors


def _local_links(path):
    """(resolved repo-relative target, fragment, resolved path) per local link outside fences."""
    text = re.sub(r"^\s*(```|~~~).*?^\s*\1.*?$", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)
    found = []
    for match in LINK.finditer(text):
        target = match.group(1)
        if re.match(r"^[a-z][a-z0-9+.-]*:", target):
            continue
        ref, _, fragment = target.partition("#")
        dest = (path.parent / ref).resolve() if ref else path.resolve()
        found.append((Path(os.path.relpath(dest, ROOT)).as_posix(), fragment, dest))
    return found


class KnowledgeDocumentationTests(unittest.TestCase):
    def test_temporary_notes_removed(self):
        self.assertFalse(list(ORCH.glob("KNOWLEDGE_V2_B*.md")))
        self.assertFalse((ORCH / "KNOWLEDGE_V2_ACTIVATION_DESIGN.md").exists())

    def test_no_local_references_to_removed_notes(self):
        for directory in (ROOT / ".agents", ROOT / ".omp", ROOT / ".claude", ROOT / ".codex", MAINTENANCE):
            for path in directory.rglob("*.md"):
                if "runtime" in path.relative_to(directory).parts:
                    continue
                text = path.read_text(encoding="utf-8")
                # Historical GitHub permalinks remain valid; relative references do not.
                for line in text.splitlines():
                    line = re.sub(r"https://github\.com/[^\s)\]>]+", "", line)
                    self.assertIsNone(REMOVED.search(line), str(path))

    def test_release_documents_present(self):
        for name in ("KNOWLEDGE_V2_RELEASE.md", "KNOWLEDGE_V2_SMOKE.md"):
            self.assertTrue((KNOWLEDGE / name).is_file())
            self.assertFalse((ORCH / name).exists())

    def test_six_maintenance_documents_move_as_a_set_without_old_copies(self):
        # REQ-001/VP-001: the new files alone exist; no old copy or empty folder remains.
        for old, new in MOVES.items():
            self.assertTrue((ROOT / new).is_file(), f"missing relocated {new}")
            self.assertFalse((ROOT / old).exists(), f"old copy remains {old}")
        self.assertEqual([], list(LEGACY_MAINTENANCE.rglob("*.md")))

    def test_relocated_documents_keep_every_baseline_link_target(self):
        # REQ-001/REQ-006: occurrence multiplicity, resolved destination and fragment follow the move.
        expected = Counter()
        for (src, dest, frag), n in BASELINE_LINKS.items():
            expected[(MOVES[src], MOVES.get(dest, dest), frag)] += n
        actual = Counter()
        for new in MOVES.values():
            path = ROOT / new
            self.assertTrue(path.is_file(), f"missing relocated {new}")
            for target, fragment, dest in _local_links(path):
                self.assertTrue(dest.exists(), f"{new} -> {target} unresolved")
                if fragment:
                    self.assertIn(fragment, _anchors(dest), f"{new} -> {target}#{fragment}")
                actual[(new, target, fragment)] += 1
        # New history links may be added; no baseline occurrence may be lost or retargeted.
        for key, count in expected.items():
            self.assertGreaterEqual(actual[key], count, f"baseline link lost or retargeted: {key}")

    def test_live_pointers_reach_relocated_documents(self):
        # CHG-007 readers: the pilot runbook link, the partitioner pointers and the Jev protocol.
        pilot = MOVES[_PILOT1]
        targets = {t for t, _, _ in _local_links(ROOT / ".omp/README.md")}
        self.assertIn(pilot, targets)
        partitioner = (ROOT / ".agents/orchestration/contracts/PRE_TEST_PARTITIONER.md").read_text(
            encoding="utf-8"
        )
        self.assertIn(pilot, partitioner)
        self.assertIn(".agents/maintenance/testing/", partitioner)
        self.assertNotIn("docs/maintenance/", partitioner)
        jev_targets = {t for t, _, _ in _local_links(ROOT / ".omp/extensions/jev/README.md")}
        self.assertIn(MOVES[_JEV], jev_targets)
        for _, _, dest in _local_links(ROOT / ".omp/extensions/jev/README.md"):
            self.assertTrue(dest.exists(), f"jev README link unresolved: {dest}")


if __name__ == "__main__":
    unittest.main()
