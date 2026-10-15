"""Non-discoverable outcome fixture for scoped evidence classification checks."""

from __future__ import annotations

import unittest


class OutcomeFixture(unittest.TestCase):
    def test_assertion_failure(self) -> None:
        self.fail("intentional assertion mismatch")

    def test_runtime_error(self) -> None:
        raise RuntimeError("intentional runtime failure")

    def test_subtest_assertion_failure(self) -> None:
        with self.subTest(kind="assertion"):
            self.fail("intentional subTest assertion mismatch")

    def test_subtest_runtime_error(self) -> None:
        with self.subTest(kind="runtime"):
            raise RuntimeError("intentional subTest runtime failure")

    def test_skipped(self) -> None:
        self.skipTest("intentional mandatory-scope skip")


class RuntimeThenCleanupAssertionFixture(unittest.TestCase):
    """Exercise a runtime body error followed by a cleanup assertion."""

    def tearDown(self) -> None:
        self.fail("intentional cleanup assertion after runtime error")

    def test_runtime_error_before_cleanup_assertion(self) -> None:
        raise RuntimeError("intentional runtime failure before cleanup")
