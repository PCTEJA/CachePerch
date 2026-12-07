"""Opt-in offline smoke for the exact Qwen3-0.6B Q4_0 checkpoint."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "tools")]
from cacheperch import ContextExceeded, Engine, render
from model_setup import verify

engine, model = (Path(arg).resolve(strict=True) for arg in sys.argv[1:3])
verify(model)
subprocess.run([engine, "2", "8"], env=dict(os.environ, SNAP=str(model), GGUF_CHECK="1"),
               check=True, timeout=120)
with Engine(engine, model, threads=2, context=1024, wait="stock", timeout=240) as resident:
    try:
        resident.ask(render([("user", " test" * 1100)]), 96)
    except ContextExceeded:
        pass
    else:
        raise RuntimeError("Expected the native tokenizer to refuse a prompt beyond context.")
    question = "What is the capital of Japan? Give only the city name. /no_think"
    answer, stats = resident.ask(render([("user", question)]), 96)
    if not re.search(r"\bTokyo\b", answer, re.I) or stats["generated_tokens"] < 1 or stats["limited"]:
        raise RuntimeError(f"Expected a complete answer containing Tokyo, got {answer!r}.")
    print(answer)


def cli_chat(extra_args):
    run = subprocess.run(
        [sys.executable, str(root / "cacheperch.py"), "chat", "--bin-dir", str(engine.parent),
         "--model", str(model), "--threads", "2", "--ctx", "256", "--max-tokens", "1",
         "--stats", *extra_args],
        input="\n".join([question, question, " test" * 300, question, question, "/exit", ""]),
        capture_output=True, encoding="utf8", check=True, timeout=240,
    )
    answers = [text.strip() for text in re.split(r"(?m)^(?:> )+", run.stdout) if text.strip()]
    stats = [json.loads(line) for line in run.stderr.splitlines() if line.startswith("{")]
    if len(answers) != 4:
        raise RuntimeError(f"Unexpected post-recovery CLI answers: {answers!r}")
    if len(stats) != 4 or run.stderr.count("Use /drop or /reset and resend.") != 1:
        raise RuntimeError(f"Expected one refusal and four completed requests: {run.stderr}")
    if any(row["generated_tokens"] != 1 for row in stats):
        raise RuntimeError("Expected one generated token in each history bookkeeping probe.")
    return [row["prompt_tokens"] for row in stats]


full, bounded = cli_chat([]), cli_chat(["--keep-turns", "1"])
if not (full[:2] == bounded[:2] and full[1] < full[2] < full[3] and
        bounded[1] == bounded[2] == bounded[3]):
    raise RuntimeError(f"Unexpected rendered prompt counts: full={full}, keep_one={bounded}.")
print(f"Prompt tokens by completed turn: default={full}; keep_one={bounded}.")
