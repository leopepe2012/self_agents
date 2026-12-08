"""Documentation hygiene guard for the v2 activation release candidate."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORCH = ROOT / ".agents/orchestration"
MAINTENANCE = ROOT / "docs/maintenance"
KNOWLEDGE = MAINTENANCE / "knowledge"
REMOVED = re.compile(r"KNOWLEDGE_V2_(?:B0[1-5]|ACTIVATION_DESIGN)\.md")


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


if __name__ == "__main__":
    unittest.main()
