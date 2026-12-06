"""Confirm missing, duplicated and mismatched evidence cannot qualify a release."""
import copy
import hashlib
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from projection_gate import evaluate, MODEL, THREADS, CONDITIONS, ARMS, SHORT, LONG, FOLLOW


class Gate(unittest.TestCase):
    def setUp(self):
        sha = "a" * 64
        self.m = dict(kind="checkpoint", comparison="projections", model_sha256=MODEL, engine_sha256=sha,
                      threads=THREADS, repeats=5, context=1024, output_cap=16, slot=0,
                      sampler="greedy; top_p=1; SEED=1",
                      prompt_sha256=[hashlib.sha256(p.encode()).hexdigest() for p in (SHORT, LONG, FOLLOW)])
        self.rows = [dict(ok=True, threads=t, repeat=r, condition=c, policy=a,
                          order=ARMS.index(a) ^ (r % 2), request_s=.85 if a == "grouped" else 1.,
                          output_sha256=sha, prompt_tokens=9, generated_tokens=8, limited=True,
                          peak_engine_bytes=1234) for t, r, c, a in product(THREADS, range(5), CONDITIONS, ARMS)]
        self.oracle = [dict(threads=t, policy=a, model_sha256=MODEL, engine_sha256=sha, greedy_ids=list(range(8)),
                            logit_floats=128, max_absolute_difference=0.,
                            dispatch=["grouped=2 active", "grouped=3 active"]) for t,a in product(THREADS, ARMS)]

    def test_complete_and_negative(self):
        self.assertEqual(evaluate(self.m, self.rows, self.oracle)["decision"], "eligible_for_replication")
        self.rows[1]["output_sha256"] = "b" * 64
        self.assertEqual(evaluate(self.m, self.rows, self.oracle)["decision"], "retain_stock")

    def test_incomplete_and_duplicate(self):
        for rows in (self.rows[:-1], self.rows[:-1] + [self.rows[0]]):
            with self.assertRaises(ValueError):
                evaluate(self.m, rows, self.oracle)

    def test_wrong_input_and_inactive_candidate(self):
        for key, value in (("model_sha256", "b"*64), ("dispatch", [])):
            oracle = copy.deepcopy(self.oracle)
            oracle[1][key] = value
            with self.assertRaises(ValueError):
                evaluate(self.m, self.rows, oracle)

    def test_bad_measurements(self):
        self.rows[0]["request_s"] = float("nan")
        with self.assertRaises(ValueError):
            evaluate(self.m, self.rows, self.oracle)


if __name__ == "__main__":
    unittest.main()
