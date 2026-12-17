"""Shard runner contract: deterministic complete partition of test_knowledge_default_activation.py."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / ".agents/scripts/unittest_shard.py"
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
import unittest_shard as shard


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item.id()


def discovered_ids(pattern="test_knowledge_default_activation.py"):
    suite = unittest.TestLoader().discover(
        str(REPO_ROOT / ".agents/tests"), pattern=pattern, top_level_dir=str(REPO_ROOT / ".agents/tests"))
    return list(flatten(suite))


class ScaffoldAwareCase(unittest.TestCase):
    def partition(self, *args):
        """shard.partition, with the scaffold's NotImplementedError reported as a failed assertion (PRE expected-red)."""
        try:
            return shard.partition(*args)
        except NotImplementedError as exc:
            self.fail(f"partition not implemented: {exc}")


class PartitionTests(ScaffoldAwareCase):
    IDS = [f"m.C.test_{c}" for c in "abcdefghij"] + ["m.C.test_new_unknown"]
    WEIGHTS = {"test_a": 50, "test_b": 30, "test_c": 30, "test_d": 10, "test_e": 5, "test_f": 5, "test_g": 1}

    def test_vp006_partition_is_complete_disjoint_deterministic_and_picks_up_new_ids(self):
        shards = self.partition(self.IDS, 4, self.WEIGHTS)
        flat = [i for s in shards for i in s]
        self.assertEqual(len(shards), 4)
        self.assertEqual(len(flat), len(set(flat)), "a test is assigned to two shards")
        self.assertEqual(set(flat), set(self.IDS))
        self.assertEqual(sum("m.C.test_new_unknown" in s for s in shards), 1)
        self.assertEqual(self.partition(list(reversed(self.IDS)), 4, self.WEIGHTS), shards)

    def test_vp006_stale_weight_key_raises_value_error(self):
        with self.assertRaises(ValueError):
            self.partition(self.IDS, 4, {**self.WEIGHTS, "test_gone": 5})

    def test_vp006_more_shards_than_ids_raises_value_error(self):
        with self.assertRaises(ValueError):
            self.partition(self.IDS[:2], 4, {})


class DefaultActivationShardTests(ScaffoldAwareCase):
    def test_vp007_real_file_partitions_to_exactly_its_discovered_ids(self):
        ids = discovered_ids()
        self.assertTrue(ids)
        shards = self.partition(ids, 4)
        flat = [i for s in shards for i in s]
        self.assertEqual(len(flat), len(set(flat)))
        self.assertEqual(set(flat), set(ids))
        for s in shards:
            self.assertTrue(s, "empty shard")
        tail = lambda i: i.rsplit(".", 1)[-1]
        weighted = {i for i in ids if tail(i) in shard.WEIGHTS}
        self.assertTrue(weighted)
        self.assertTrue(weighted <= set(flat))
        self.assertFalse([i for i in ids if tail(i).startswith(("test_b1_", "test_b3_", "test_b4_"))],
                         "retired-profile cases must not survive discovery")

    def test_vp007_cli_list_outputs_reconcile_with_discovery(self):
        listed = []
        for k in range(1, 5):
            run = subprocess.run([sys.executable, str(SCRIPT), "--shard", str(k), "--of", "4", "--list"],
                                 cwd=REPO_ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr[-500:])
            listed.extend(line.strip() for line in run.stdout.splitlines() if line.strip())
        self.assertEqual(len(listed), len(set(listed)), "an ID is listed by two shards")
        self.assertEqual(set(listed), set(discovered_ids()))


class PatternShardTests(ScaffoldAwareCase):
    CANDIDATE = "test_knowledge_candidate_integration.py"

    def shard_ids(self, *args):
        run = subprocess.run([sys.executable, str(SCRIPT), *args, "--list"], cwd=REPO_ROOT,
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr[-500:])
        return [line.strip() for line in run.stdout.splitlines() if line.strip()]

    def test_pattern_shards_cover_candidate_discovery_exactly_once(self):
        listed = [test_id for k in range(1, 4)
                  for test_id in self.shard_ids("--pattern", self.CANDIDATE, "--shard", str(k), "--of", "3")]
        self.assertEqual(len(listed), len(set(listed)), "an ID is listed by two shards")
        self.assertEqual(set(listed), set(discovered_ids(self.CANDIDATE)))

    def test_default_pattern_listing_is_the_default_activation_partition(self):
        expected = shard.partition(discovered_ids(), 4, shard.WEIGHTS)
        for k in range(1, 5):
            with self.subTest(shard=k):
                self.assertEqual(self.shard_ids("--shard", str(k), "--of", "4"), expected[k - 1])


if __name__ == "__main__":
    unittest.main()
