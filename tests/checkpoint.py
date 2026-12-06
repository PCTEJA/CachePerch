"""Opt-in offline smoke for the exact Qwen3-0.6B Q4_0 checkpoint."""
import os
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "tools")]
from cacheperch import Engine, render
from model_setup import verify

engine, model = (Path(arg).resolve(strict=True) for arg in sys.argv[1:3])
verify(model)
subprocess.run([engine, "2", "8"], env=dict(os.environ, SNAP=str(model), GGUF_CHECK="1"),
               check=True, timeout=120)
with Engine(engine, model, threads=2, context=1024, wait="stock", timeout=240) as resident:
    question = "What is the capital of Japan? Give only the city name. /no_think"
    answer, stats = resident.ask(render([("user", question)]), 96)
    if not re.search(r"\bTokyo\b", answer, re.I) or stats["generated_tokens"] < 1 or stats["limited"]:
        raise RuntimeError(f"Expected a complete answer containing Tokyo, got {answer!r}.")
    print(answer)
