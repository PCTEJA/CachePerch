"""Compare both native BPE paths using the checkpoint's own merge table."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
import time

from bench import digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rng = random.Random(41)
    cases = {
        "below_threshold": "x" * 31, "threshold": "x" * 32, "over_threshold": "x" * 33,
        "overlapping": "abababa" * 103, "punctuation": "!?-." * 129,
        "multilingual": "తెలుగు தமிழ் 日本語 café🙂" * 12,
        "special": "<|im_start|>user\n" + "abc" * 69 + "<|im_end|>\n",
        "random_letters": "".join(rng.choices("abcdef", k=2048)), "long_repeat": "m" * 4096,
    }
    rows = []
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "input.txt"
        for name, text in cases.items():
            path.write_bytes(text.encode())
            expected = None
            for rep in range(3):
                for mode in ((0, 1) if rep % 2 == 0 else (1, 0)):
                    env = dict(os.environ, SNAP=str(args.model.resolve()), TOK_ONLY="1",
                               CACHEPERCH_HEAP_BPE=str(mode), OMP_NUM_THREADS="2", COLI_NO_OMP_TUNE="1")
                    start = time.perf_counter()
                    p = subprocess.run([args.engine.resolve(), "2", "8", path], env=env,
                                       capture_output=True, timeout=180, check=True)
                    elapsed = time.perf_counter() - start
                    ids = list(map(int, p.stdout.split()))
                    if not ids or (expected is not None and ids != expected):
                        raise ValueError(f"Native token ID mismatch for {name}")
                    expected = ids
                    rows.append(dict(case=name, repeat=rep, heap=mode, ids=len(ids),
                                     ids_sha256=hashlib.sha256(str(ids).encode()).hexdigest(),
                                     process_s=elapsed))
    data = dict(model_sha256=digest(args.model), engine_sha256=digest(args.engine), rows=rows,
                timing_scope="process start through TOK_ONLY exit, includes GGUF tokenizer load",
                long_repeat_median_s={str(i): statistics.median(r["process_s"] for r in rows
                                       if r["case"] == "long_repeat" and r["heap"] == i) for i in (0, 1)})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8") as out:
        json.dump(data, out, indent=2)
    print(f"{len(rows)} native tokenizer executions matched.")


if __name__ == "__main__":
    main()
