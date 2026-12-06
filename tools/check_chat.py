"""Verify the pinned checkpoint through the public interactive CLI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from projection_gate import MODEL

ROOT = Path(__file__).resolve().parents[1]
FIRST = "What is the capital of Japan? Give only the city name. /no_think"
FOLLOW = "In which country is that city? Give only the country name. /no_think"


def process_limit():
    if sys.platform.startswith("linux"):
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        return {"soft": None if soft == resource.RLIM_INFINITY else soft,
                "hard": None if hard == resource.RLIM_INFINITY else hard}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a fresh evidence path.")
    with args.model.open("rb") as model:
        model_hash = hashlib.sha256()
        for chunk in iter(lambda: model.read(1 << 20), b""):
            model_hash.update(chunk)
    if model_hash.hexdigest() != MODEL:
        parser.error("Checkpoint differs from the pinned model.")
    env = dict(os.environ)
    for key in tuple(env):
        if key.startswith(("COLI_", "Q36_", "GOMP_", "OMP_", "CACHEPERCH_")):
            env.pop(key)
    run = subprocess.run(
        [sys.executable, str(ROOT / "cacheperch.py"), "chat", "--bin-dir", str(args.bin_dir.resolve()),
         "--model", str(args.model.resolve()), "--threads", "2", "--ctx", "1024",
         "--max-tokens", "96", "--stats"],
        input="\n".join([FIRST, FOLLOW, "/reset", FIRST, "/exit", ""]),
        capture_output=True, encoding="utf8", env=env, timeout=240,
    )
    if run.returncode:
        raise RuntimeError(f"Chat exited {run.returncode}: {run.stderr.strip()[-4000:]}")
    stats = [json.loads(line) for line in run.stderr.splitlines() if line.startswith("{")]
    turns = [x.strip() for x in re.split(r"(?m)^(?:> )+", run.stdout) if x.strip()]
    if len(turns) != 3 or len(stats) != 3:
        raise ValueError(f"Expected three completed turns, got {len(turns)} answers and {len(stats)} records.")
    if not all(row["generated_tokens"] > 0 and not row["limited"] for row in stats):
        raise ValueError("A chat turn was empty or reached the output cap.")
    if not re.search(r"\bTokyo\b", turns[0], re.I) or not re.search(r"\bJapan\b", turns[1], re.I):
        raise ValueError(f"Unexpected chat answers: {turns[:2]!r}")
    if turns[0] != turns[2] or stats[0]["output_sha256"] != stats[2]["output_sha256"]:
        raise ValueError("The first and reset answers must match exactly.")
    if stats[1]["prompt_tokens"] <= stats[0]["prompt_tokens"]:
        raise ValueError("The follow-up did not include the conversation history.")
    if stats[0]["prompt_tokens"] != stats[2]["prompt_tokens"]:
        raise ValueError("Reset did not restore the initial prompt length.")
    with args.out.open("x", encoding="utf8") as report:
        json.dump(dict(model_sha256=MODEL, threads=2, context=1024, cap=96, turns=turns,
                       process_address_space_limit_bytes=process_limit(), stats=stats), report, indent=2)
        report.write("\n")
    print("Verified Tokyo, Japan, and a byte-identical answer after /reset.")


if __name__ == "__main__":
    main()
