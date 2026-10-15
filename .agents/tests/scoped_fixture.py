"""Workspace-local unittest fixture; the filename is intentionally not discoverable."""

from __future__ import annotations

import os
import unittest
from pathlib import Path


SELECTED_FIRST = f"{__name__}.ScopedFixture.test_selected_first"
SELECTED_SECOND = f"{__name__}.ScopedFixture.test_selected_second"
TRAP_THIRD = f"{__name__}.ScopedFixture.test_trap_third"


class ScopedFixture(unittest.TestCase):
    """A two-method selection with a third method that must never execute."""

    def _record(self, method_id: str) -> None:
        marker = os.environ.get("SCOPED_FIXTURE_MARKER")
        if marker:
            with Path(marker).open("a", encoding="utf-8") as stream:
                stream.write(f"{method_id}\n")

    def test_selected_first(self) -> None:
        self._record(SELECTED_FIRST)
        self.assertEqual("first", "first")

    def test_selected_second(self) -> None:
        self._record(SELECTED_SECOND)
        self.assertEqual("second", "second")

    def test_trap_third(self) -> None:
        self._record(TRAP_THIRD)
        self.fail("out-of-scope trap method executed")
