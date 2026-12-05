"""Opt-in offline smoke for the exact Qwen3-0.6B Q4_0 checkpoint."""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from bench import digest
from cacheperch import Engine, render

engine, model = (Path(arg).resolve(strict=True) for arg in sys.argv[1:3])
expected = "b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd"
if digest(model) != expected:
    raise ValueError("The file differs from the pinned Qwen3-0.6B Q4_0.")
subprocess.run([engine, "2", "8"], env=dict(os.environ, SNAP=str(model), GGUF_CHECK="1"),
               check=True, timeout=120)
with Engine(engine, model, threads=2, context=1024, wait="stock", timeout=240) as resident:
    answer, stats = resident.ask(render([("user", "Name one color.")]), 64)
    if not answer.strip() or stats["generated_tokens"] < 1:
        raise RuntimeError("The native engine completed without returning text.")
    print(answer)
