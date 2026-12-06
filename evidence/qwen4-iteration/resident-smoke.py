"""Compare per-question launches vs one batch on the pinned dense model."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments"))
from benchmark import DENSE_SHA, digest
from qwen4_cpu import LocalServer, check_server, run_batch


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("server", type=Path)
    p.add_argument("model", type=Path)
    args = p.parse_args()
    server, model = args.server.resolve(strict=True), args.model.resolve(strict=True)
    check_server(server)
    if digest(model) != DENSE_SHA:
        p.error("Expected the pinned Qwen3-0.6B model.")
    questions = [("tokyo", "Only one word. Tokyo is the capital of what country?"),
                 ("rome", "Only one word. Rome is the capital of what country?")]
    gold = ({"japan"}, {"italy", "rome is the capital of italy"})
    results = []
    for pair in range(3):
        for mode in (("separate", "resident") if pair % 2 == 0 else ("resident", "separate")):
            start = time.perf_counter()
            calls = [questions] if mode == "resident" else [[q] for q in questions]
            records = []
            for batch in calls:
                with LocalServer(server, model, 2, 1024, 30) as runner:
                    records.extend(run_batch(runner, batch, "", 24))
            seconds = time.perf_counter() - start
            correct = len(records) == len(gold) and all(
                r["status"] == "ok" and r["answer"].strip().rstrip(".").lower() in expected
                for r, expected in zip(records, gold))
            results.append({"pair": pair + 1, "mode": mode, "starts": len(calls),
                            "batch_wall_s": seconds, "correct": correct, "records": records})
    equal = len({tuple(r.get("answer") for r in t["records"]) for t in results}) == 1
    passed = all(x["correct"] for x in results) and equal
    print(json.dumps({"profile": "qwen3-dense-smoke", "quality_gate": "passed" if passed else "failed",
                      "answers_identical": equal,
                      "median_batch_wall_s": {mode: statistics.median(x["batch_wall_s"] for x in results
                                                                       if x["mode"] == mode)
                                              for mode in ("separate", "resident")},
                      "trials": results}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
