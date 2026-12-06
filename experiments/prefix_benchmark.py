#!/usr/bin/env python3
"""Exercise measured CPU prefix reuse, answer parity, and batch isolation."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import statistics
import time

from benchmark import DENSE_SHA, digest, proc_metric
from qwen4_cpu import LocalServer, check_server, model_path, render_content, run_batch


ARMS = ("question-first", "prefix-off", "prefix-on")


def fixture(label, lines):
    notes = [f"Note {i}: The archive contains plain paper. The catalog has a separate alphabetical index."
             for i in range(lines)]
    return "\n".join(notes) + f"\nProject name: {label}.\n"


def correct(record, accepted):
    return (record["status"] == "ok" and record.get("answer", "").strip().lower().rstrip(".")
            in accepted)


def score_trial(trial):
    label = trial["label"].lower()
    exact = {"attachment": {label}, "python": {"3"}, "math": {"5"}}
    factual = dict(exact, math={"5", "2 + 3 = 5"}, python={"3", "the integer returned is: 3",
                "the integer returned by `len([1, 2, 3])` is:\n\n```\n3\n```"})
    records = trial["records"]
    complete = len(records) == len(exact) and {r["id"] for r in records} == exact.keys()
    trial["answers_correct"] = complete and all(correct(r, factual[r["id"]]) for r in records)
    trial["format_correct"] = complete and all(r["status"] == "ok" and
        r.get("answer", "").strip().lower() in exact[r["id"]] for r in records)


def metrics_of(trials, mode):
    group = [t for t in trials if t["arm"] == mode]
    warm = [r["metrics"] for t in group for r in t["records"][1:] if "metrics" in r]
    def median(rows, field):
        values = [r[field] for r in rows if r.get(field) is not None]
        return statistics.median(values) if values else None
    return {"warm_ttft_s": median(warm, "request_ttft_s"),
            "warm_cached_tokens": median(warm, "cached_prompt_tokens"),
            "warm_evaluated_tokens": median(warm, "evaluated_prompt_tokens"),
            "first_ttft_s": median([t["records"][0].get("metrics", {}) for t in group], "request_ttft_s"),
            "batch_request_s": median(group, "batch_request_s")}


def run(binary, model, args):
    trials = []
    for repeat in range(args.repeats):
        for label in ("Cedar", "Maple"):
            attachment = fixture(label, args.lines)
            cases = [
                ("attachment", "What is the project name given in the attachment? Answer with just the name."),
                ("python", "In Python, what does len([1, 2, 3]) return? Reply with only the integer."),
                ("math", "What is 2 plus 3? Reply with only the integer."),
            ]
            if (repeat + (label == "Maple")) % 2:
                cases.reverse()
            rotated = (repeat + (label == "Maple")) % len(ARMS)
            for arm in ARMS[rotated:] + ARMS[:rotated]:
                prefix_first = arm != "question-first"
                prompt_hashes = [sha256(render_content(q, attachment, prefix_first).encode()).hexdigest()
                                 for _, q in cases]
                with LocalServer(binary, model, args.threads, args.context, args.timeout,
                                 reuse_prefix=arm == "prefix-on", attachment_first=prefix_first) as runner:
                    start = time.perf_counter()
                    records = list(run_batch(runner, cases, attachment, 48))
                    elapsed = time.perf_counter() - start
                    rss = proc_metric(runner.proc.pid, "status", "VmHWM")
                trials.append({"repeat": repeat, "label": label, "arm": arm, "records": records,
                               "prompt_sha256": prompt_hashes, "batch_request_s": elapsed,
                               "worker_startup_s": runner.load_s, "peak_rss_kib": rss})
    return summarize(trials, args.repeats, "qwen3-dense-smoke" if args.dense_smoke_model else "qwen4-pinned")


def summarize(trials, repeats, profile):
    for trial in trials:
        score_trial(trial)
    quality = all(t["answers_correct"] for t in trials)
    format_quality = all(t["format_correct"] for t in trials)
    counts_gate, parity_gate = True, True
    consistent_off, consistent_default = True, True
    for repeat in range(repeats):
        for label in ("Cedar", "Maple"):
            pair = {t["arm"]: t for t in trials if t["repeat"] == repeat and t["label"] == label}
            off, on = pair["prefix-off"], pair["prefix-on"]
            consistent_off &= on["batch_request_s"] < off["batch_request_s"]
            consistent_default &= on["batch_request_s"] < pair["question-first"]["batch_request_s"]
            parity_gate &= (off["prompt_sha256"] == on["prompt_sha256"] and
                            [r.get("answer") for r in off["records"]] ==
                            [r.get("answer") for r in on["records"]])
            cold = on["records"][0].get("metrics", {})
            counts_gate &= cold.get("cached_prompt_tokens") == 0
            for uncached, cached in zip(off["records"][1:], on["records"][1:]):
                uncached, cached = uncached.get("metrics", {}), cached.get("metrics", {})
                before = uncached.get("evaluated_prompt_tokens")
                after = cached.get("evaluated_prompt_tokens")
                reused = cached.get("cached_prompt_tokens")
                counts_gate &= (uncached.get("cached_prompt_tokens") == 0 and
                                type(reused) is int and reused > 0 and type(after) is int and
                                type(before) is int and after * 2 < before)
    summaries = {m: metrics_of(trials, m) for m in ARMS}
    off, on = summaries["prefix-off"], summaries["prefix-on"]
    speed = (consistent_off and off["batch_request_s"] is not None and on["batch_request_s"] is not None
             and on["batch_request_s"] <= .95 * off["batch_request_s"])
    default = summaries["question-first"]["batch_request_s"]
    default_speed = (consistent_default and default is not None and on["batch_request_s"] is not None
                     and on["batch_request_s"] <= .95 * default)
    passed = quality and format_quality and parity_gate and counts_gate and speed and default_speed
    promotion = ("not_qwen4" if profile != "qwen4-pinned" else
                 "eligible_for_followup" if passed else "blocked")
    return {"gate": "passed" if passed else "failed", "promotion_gate": promotion,
            "correctness": quality, "strict_format_correctness": format_quality,
            "same_layout_output_parity": parity_gate, "cache_counter_gate": counts_gate,
            "batch_timing_gate": speed, "default_timing_gate": default_speed,
            "summary": summaries, "trials": trials}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    model = p.add_mutually_exclusive_group(required=True)
    model.add_argument("--dense-smoke-model", type=Path)
    model.add_argument("--model-dir", type=Path)
    p.add_argument("--server", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--repeats", type=int, default=2)
    p.add_argument("--lines", type=int, default=20)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--context", type=int, default=1024)
    p.add_argument("--timeout", type=float, default=120)
    a = p.parse_args()
    if not (1 <= a.repeats <= 8 and 4 <= a.lines <= 100 and 1 <= a.threads <= 64
            and 256 <= a.context <= 32768 and 0 < a.timeout <= 3600):
        p.error("Invalid bounded benchmark settings.")
    try:
        binary = a.server.resolve(strict=True)
        check_server(binary)
        if a.dense_smoke_model:
            model = a.dense_smoke_model.resolve(strict=True)
            if digest(model) != DENSE_SHA:
                raise ValueError("Expected pinned dense Qwen3.")
        else:
            model = model_path(a.model_dir, verify=True)
        evidence = run(binary, model, a)
        evidence.update(profile="qwen3-dense-smoke" if a.dense_smoke_model else "qwen4-pinned",
                        threads=a.threads, ctx=a.context, repeats=a.repeats, fixture_lines=a.lines,
                        state="separate workers; OS file-cache state not controlled", seed=1)
        a.out.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k:v for k,v in evidence.items() if k != "trials"}))
        return 0 if evidence["gate"] == "passed" else 1
    except (OSError, ValueError, RuntimeError) as exc:
        p.exit(2, f"{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
