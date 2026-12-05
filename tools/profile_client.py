"""Time complete CLI invocations against the same pipe request from a resident Python caller."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from bench import SHORT, Engine, digest, render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    engine, model = args.engine.resolve(), args.model.resolve()
    client = Path(__file__).resolve().parents[1] / "cacheperch.py"
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("OMP_WAIT_POLICY", None)
    prompt = render([("user", SHORT)])
    records = []
    for repeat in range(5):
        order = ("pipe", "cli") if repeat % 2 == 0 else ("cli", "pipe")
        for mode in order:
            start = time.perf_counter()
            if mode == "pipe":
                with Engine(engine, model, threads=2, context=1024, wait="stock") as session:
                    _, stats = session.ask(prompt, 16)
            else:
                proc = subprocess.run([sys.executable, client, "ask", SHORT, "--bin-dir",
                                       engine.parent, "--model", model, "--ctx", "1024",
                                       "--threads", "2", "--max-tokens", "16", "--stats"],
                                      env=env, capture_output=True, timeout=180, check=True)
                stats = json.loads(proc.stderr.decode("utf-8").strip().splitlines()[-1])
            records.append(dict(repeat=repeat, mode=mode, wall_s=time.perf_counter()-start,
                                request_s=stats["request_s"], output_sha256=stats["output_sha256"]))
    if len({r["output_sha256"] for r in records}) != 1:
        raise ValueError("Reply digests differed between invocation modes.")
    with args.out.open("x", encoding="utf8") as out:
        json.dump(dict(engine_sha256=digest(engine), model_sha256=digest(model), runs=records),
                  out, indent=2)


if __name__ == "__main__":
    main()
