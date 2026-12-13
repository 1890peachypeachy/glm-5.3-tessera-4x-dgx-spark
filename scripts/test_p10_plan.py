"""Offline p10 contract, run with python3 -B scripts/test_p10_plan.py."""
import json
import unittest
from p10_plan import PROFILE, plans


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads(PROFILE.read_text())
        self.ranks = list(plans(self.profile))

    def test_source(self):
        self.assertEqual(self.profile["tessera_commit"], "8bb206272586e09e8285208225b5006d2e11c4f3")
        self.assertEqual(self.profile["patches"], ["patches/0004-solo-peer-lab.patch"])
        self.assertTrue((PROFILE.parents[1] / self.profile["patches"][0]).is_file())

    def test_only_head_binds(self):
        self.assertEqual(len(self.ranks), 4)
        for rank, argv in enumerate(self.ranks):
            self.assertEqual(argv[argv.index("--rank") + 1], str(rank))
            self.assertEqual(argv.count("--host"), int(rank == 0))
            self.assertEqual(argv.count("--port"), int(rank == 0))
        head = self.ranks[0]
        self.assertEqual(head[head.index("--host") + 1], "${PRIVATE_BIND}")
        self.assertEqual(head[head.index("--port") + 1], "8888")

    def test_dual_recipe(self):
        expected = {
            "--manifest": "bit280-spine-aware", "--draft": "auto", "--mtp": "auto",
            "--max-model-len": "262144", "--kv-cache-tokens": "655360",
            "--kv-dtype": "fp8", "--max-batch-rows": "8192", "--slots": "8",
            "--sums": "arx", "--sum-wire": "fp8", "--moe": "tp",
            "--served-model-name": "GLM-5.3-Flash-EXL3",
        }
        for argv in self.ranks:
            for flag, value in expected.items():
                self.assertEqual(argv.count(flag), 1)
                self.assertEqual(argv[argv.index(flag) + 1], value)
            self.assertEqual(argv.count("--shape"), 5)
            self.assertIn("--reuse-prefix", argv)
            self.assertIn("--spec-adaptive", argv)


if __name__ == "__main__":
    unittest.main()
