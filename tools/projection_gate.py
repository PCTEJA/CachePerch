"""Evaluate the registered resident experiment from raw records. Incomplete evidence fails closed."""
import argparse
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import re
from statistics import median

from bench import SHORT, LONG, FOLLOW

MODEL = "b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd"
THREADS = (1, 2, 4)
CONDITIONS = ("short", "long", "followup")
ARMS = ("stock", "grouped")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def evaluate(manifest, runs, oracle):
    require(manifest["kind"] == "checkpoint" and manifest["comparison"] == "projections"
            and manifest["model_sha256"] == MODEL, "Wrong checkpoint or experiment")
    require(set(manifest["threads"]) == set(THREADS) and manifest["context"] == 1024
            and manifest["output_cap"] == 16 and manifest["slot"] == 0
            and manifest["sampler"] == "greedy; top_p=1; SEED=1", "Run settings differ")
    require(manifest["prompt_sha256"] == [hashlib.sha256(p.encode()).hexdigest()
            for p in (SHORT, LONG, FOLLOW)], "Benchmark prompts differ")
    repeats = manifest["repeats"]
    require(type(repeats) is int and repeats >= 5, "At least five paired blocks required")
    require(len(runs) == 18 * repeats and all(r["ok"] is True for r in runs), "Incomplete run matrix")
    by_key = {(r["threads"], r["repeat"], r["condition"], r["policy"]): r for r in runs}
    require(set(by_key) == set(product(THREADS, range(repeats), CONDITIONS, ARMS)), "Missing or duplicate cell")
    for r in runs:
        require(r["order"] == (ARMS.index(r["policy"]) ^ (r["repeat"] % 2)), "Incorrect arm order")
        require(math.isfinite(r["request_s"]) and r["request_s"] > 0
                and isinstance(r["peak_engine_bytes"], int) and r["peak_engine_bytes"] > 0
                and re.fullmatch("[0-9a-f]{64}", r["output_sha256"])
                and r["prompt_tokens"] > 0 and 0 < r["generated_tokens"] <= 16, "Invalid observation")
    direct = {(r["threads"], r["policy"]): r for r in oracle}
    require(len(oracle) == 6 and set(direct) == set(product(THREADS, ARMS)), "Incomplete oracle matrix")
    for r in oracle:
        require(all(r[k] == manifest[k] for k in ("engine_sha256", "model_sha256")), "Mismatched oracle input")
    equivalence = True
    for th in THREADS:
        a, b = (direct[th, arm] for arm in ARMS)
        require(all(any(f"grouped={n} " in trace for trace in b["dispatch"]) for n in (2, 3)),
                "Real model did not dispatch both projections")
        diff = b["max_absolute_difference"]
        equivalence &= (len(a["greedy_ids"]) == 8 and a["greedy_ids"] == b["greedy_ids"]
                        and a["logit_floats"] == b["logit_floats"] > 0
                        and math.isfinite(diff) and 0 <= diff <= 1e-5)
    cells = []
    for th, workload in product(THREADS, CONDITIONS):
        a, b = ([by_key[th, i, workload, arm] for i in range(repeats)] for arm in ARMS)
        for x, y in zip(a, b):
            equivalence &= all(x[key] == y[key] for key in
                               ("output_sha256", "generated_tokens", "prompt_tokens", "limited"))
        old, new = (median(r["request_s"] for r in arm) for arm in (a, b))
        cells.append(dict(threads=th, workload=workload, stock_s=old, grouped_s=new,
                          change_pct=100 * (new / old - 1)))
    primary = next(row for row in cells if row["threads"] == 2 and row["workload"] == "short")
    peaks = {arm: max(r["peak_engine_bytes"] for r in runs if r["policy"] == arm) for arm in ARMS}
    checks = dict(primary_latency=primary["change_pct"] <= -10,
                  other_latencies=all(r["change_pct"] <= 5 for r in cells if r is not primary),
                  peak_memory=peaks["grouped"] <= 1.05 * peaks["stock"], equivalence=equivalence)
    return dict(pairs=len(runs)//2, criteria=checks, peak_engine_bytes=peaks, cells=cells,
                decision="eligible_for_replication" if all(checks.values()) else "retain_stock")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory
    def read(name):
        return json.loads((root / name).read_text(encoding="utf8"))
    runs = [json.loads(s) for s in (root / "runs.jsonl").read_text(encoding="utf8").splitlines()]
    result = evaluate(read("manifest.json"), runs, read("oracle.json"))
    with (root / "decision.json").open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
    print(result["decision"], result["criteria"])


if __name__ == "__main__":
    main()
