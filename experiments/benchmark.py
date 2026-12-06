#!/usr/bin/env python3
"""Quality-gated, paired CPU benchmark. Disk-cache state is an operator label."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import time

from context import _decode
from lookup import read_utf8
from qwen4_cpu import LocalServer, check_server, model_path, prepare_attachment, run_batch

DENSE_SHA = "b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd"


def suite(text):
    cases = _decode(text)
    if not isinstance(cases, list) or not 1 <= len(cases) <= 64:
        raise ValueError("Use 1–64 benchmark cases.")
    ids = set()
    for case in cases:
        if (not isinstance(case, dict) or set(case) != {"id", "question", "expected"}
                or type(case["id"]) is not str or not case["id"].strip() or case["id"] in ids
                or type(case["question"]) is not str or not case["question"].strip()
                or not isinstance(case["expected"], dict)
                or set(case["expected"]) != {"answer", "record_id"}
                or type(case["expected"]["record_id"]) is not str):
            raise ValueError("Invalid benchmark case; expected id, question and gold answer/record_id.")
        ids.add(case["id"])
    return cases


def same_json(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same_json(left[key], right[key]) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(same_json(a, b) for a, b in zip(left, right))
    return left == right


def score(record, gold):
    if record["status"] != "ok":
        return False
    try:
        result = _decode(record["answer"])
        return same_json(result, gold)
    except (ValueError, RecursionError, TypeError):
        return False


def proc_metric(pid, name, field):
    try:
        for line in Path(f"/proc/{pid}/{name}").read_text().splitlines():
            key, _, raw = line.partition(":")
            if key == field:
                return int(raw.split()[0])
    except (OSError, ValueError, IndexError):
        pass
    return None


def digest(path):
    result = sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(4 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def _duration(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def summarize(trials, ids, repeats):
    result = {}
    expected = {(mode, pair) for mode in ("off", "headroom") for pair in range(1, repeats + 1)}
    seen = [(t["mode"], t["pair"]) for t in trials]
    complete_cases = len(seen) == len(expected) and set(seen) == expected
    complete_timing = True
    for mode in ("off", "headroom"):
        selected = [t for t in trials if t["mode"] == mode]
        records = [r for t in selected for r in t["records"]]
        complete_cases = complete_cases and all([r["id"] for r in t["records"]] == ids
                                                for t in selected)
        # This latency excludes process spawn and includes shared preparation
        # amortized over the batch. Missing results never pass the quality gate.
        observed = []
        for trial in selected:
            overhead = trial["preparation"]["compression_s"]
            for record in trial["records"]:
                latency = record.get("metrics", {}).get("request_ttft_s")
                if _duration(overhead) and _duration(latency):
                    observed.append(latency + overhead / len(ids))
                else:
                    complete_timing = False
        observed.sort()
        result[mode] = {"correct": sum(r["correct"] for r in records), "total": len(ids) * repeats,
                        "received": len(records), "timed": len(observed),
                        "median_ttft_s": statistics.median(observed) if observed else None,
                        "p95_ttft_s": observed[math.ceil(.95 * len(observed)) - 1] if observed else None}
    passed = complete_cases and all(v["total"] > 0 and v["correct"] == v["total"] for v in result.values())
    baseline, candidate = (result[mode]["median_ttft_s"] for mode in ("off", "headroom"))
    timing_gate = "blocked_by_quality"
    if passed:
        timing_gate = ("incomplete_timing" if not complete_timing else
                       "eligible_for_followup" if baseline and candidate is not None
                       and candidate <= .95 * baseline else "no_measured_gain")
    return {"quality_gate": "passed" if passed else "failed", "timing_gate": timing_gate,
            "measurements": result}


def benchmark(runner, cases, original, repeats, cap):
    questions = [(x["id"], x["question"] +
                  '\nReply with one JSON object, keys "answer" and "record_id", and no other text.')
                 for x in cases]
    gold = {x["id"]: x["expected"] for x in cases}
    prepared = {mode: prepare_attachment(original, mode) for mode in ("off", "headroom")}
    trials = []
    for n in range(repeats):
        for mode in (("off", "headroom") if n % 2 == 0 else ("headroom", "off")):
            context, prep = prepared[mode]
            begin = time.perf_counter()
            pid = runner.proc.pid
            before = proc_metric(pid, "io", "read_bytes")
            records = list(run_batch(runner, questions, context, cap))
            duration = time.perf_counter() - begin
            after = proc_metric(pid, "io", "read_bytes")
            for record in records:
                record["correct"] = record["id"] in gold and score(record, gold[record["id"]])
            trials.append({"pair": n + 1, "mode": mode, "batch_request_s": duration,
                           "process_read_bytes": None if before is None or after is None else after-before,
                           "process_peak_rss_kib": proc_metric(pid, "status", "VmHWM"),
                           "preparation": prep, "records": records})
    return dict(summarize(trials, list(gold), repeats), trials=trials)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    model = p.add_mutually_exclusive_group(required=True)
    model.add_argument("--model-dir", type=Path)
    model.add_argument("--dense-smoke-model", type=Path, help="Exact pinned Qwen3; not a Qwen4 benchmark.")
    p.add_argument("--server", type=Path, required=True)
    p.add_argument("--attachment", type=Path, required=True)
    p.add_argument("--suite", type=Path, required=True)
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--ctx", type=int, default=2048)
    p.add_argument("--cap", type=int, default=64)
    p.add_argument("--timeout", type=float, default=900)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if not (2 <= args.repeats <= 24 and 1 <= args.threads <= 64 and
            256 <= args.ctx <= 32768 and 8 <= args.cap <= 512 and args.cap < args.ctx
            and 0 < args.timeout <= 86400):
        p.error("Provide valid repetition, thread, context, output and timeout settings.")
    try:
        fixture = read_utf8(args.suite)
        cases = suite(fixture)
        if 2 * args.repeats * len(cases) > 256:
            raise ValueError("At most 256 recorded requests per paired report.")
        original = read_utf8(args.attachment)
        binary = args.server.resolve(strict=True)
        check_server(binary)
        if args.dense_smoke_model:
            path = args.dense_smoke_model.resolve(strict=True)
            if digest(path) != DENSE_SHA:
                raise ValueError("Dense smoke model does not match the pinned Qwen3 checkpoint.")
            profile = "qwen3-dense-smoke"
        else:
            path = model_path(args.model_dir, verify=True)
            profile = "qwen4-pinned"
        with LocalServer(binary, path, args.threads, args.ctx, args.timeout) as runner:
            report = benchmark(runner, cases, original, args.repeats, args.cap)
            report.update(profile=profile, server_load_s=runner.load_s, seed=1, threads=args.threads,
                          ctx=args.ctx, output_cap=args.cap, cache_state="resident-server/os-cache-uncontrolled",
                          prompt_cache=False, attachment_sha256=sha256(original.encode()).hexdigest(),
                          suite_sha256=sha256(fixture.encode()).hexdigest())
        args.out.write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        p.exit(2, f"{exc}\n")
    print(json.dumps({"profile": profile, "quality_gate": report["quality_gate"],
                      "timing_gate": report["timing_gate"],
                      "measurements": report["measurements"]}))
    return 0 if report["quality_gate"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
