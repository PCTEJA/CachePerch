"""Run the read-only fallback with the same CPU engine and handpicked input."""
from pathlib import Path
import os
import resource
import subprocess
import sys
import time
import json

root = Path(__file__).resolve().parent
(case,) = sys.argv[1:]
assert case in {"click", "pluggy"}
assert len(Path("/proc/net/route").read_text().splitlines()) == 1, "disable network first"
source = (root / f"{case}.handpicked.prompt").read_text()
_, separator, evidence = source.partition("Read-only reproduction and compatibility checks:")
if not separator or "<|turn>" in evidence or "<turn|>" in evidence:
    raise SystemExit("unexpected input")
prompt = root / f"{case}.diagnose.formatted"
prompt.write_text(
    "<|turn>user\nExplain why this Python regression happens in three short bullet points. "
    "Name the function responsible, explain the mechanism, and suggest where the maintainer "
    "should look next. Base it on the evidence below. Do not produce or apply a patch.\n"
    + evidence.strip() + "<turn|>\n<|turn>model\n"
)
exe = root.parent / "upstream-check/llama-b13023/llama-completion"
model = root.parent / "models/gemma-4-E2B_q4_0-it.gguf"
argv = [str(exe), "--offline", "-m", str(model), "-ngl", "0", "-t", "4", "-tb", "4",
        "-c", "4096", "-no-cnv", "--no-display-prompt", "--temp", "0", "-n", "180",
        "-f", str(prompt)]
t = time.monotonic()
run = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                     env={"PATH": os.defpath, "HOME": str(root)}, timeout=90)
answer = run.stdout.strip().removesuffix("[end of text]").rstrip()
result = {"case": case, "answer": answer, "returncode": run.returncode,
          "wall_s": round(time.monotonic() - t, 3),
          "max_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}
(root / f"{case}.diagnose.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result), flush=True)
raise SystemExit(run.returncode)
