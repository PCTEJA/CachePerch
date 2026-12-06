"""Offline pilot. Candidate output is data; this script never executes it."""
import ast
import difflib
import json
import os
import re
import resource
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent
name, condition = sys.argv[1:]
paths = {"click": "src/click/testing.py", "pluggy": "src/pluggy/_result.py"}
if condition not in ("nearby", "handpicked") or name not in paths:
    raise SystemExit("usage: run.py {click,pluggy} {nearby,handpicked}")
source = root / name / paths[name]
run = root / f"{name}.{condition}"
prompt = run.with_suffix(run.suffix + ".prompt").read_text()
if "<|turn>" in prompt or "<turn|>" in prompt:
    raise SystemExit("unexpected control token in test fixture")
formatted = Path(str(run) + ".formatted")
formatted.write_text("<|turn>user\n" + prompt.rstrip() + "<turn|>\n<|turn>model\n")
model = root.parent / "models/gemma-4-E2B_q4_0-it.gguf"
exe = root.parent / "upstream-check/llama-b13023/llama-completion"
routes = Path("/proc/net/route").read_text()
if len(routes.splitlines()) > 1:
    raise SystemExit("benchmark environment has an IPv4 route")
argv = [str(exe), "--offline", "-m", str(model), "-ngl", "0",
        "-t", "4", "-tb", "4", "-c", "4096", "-no-cnv",
        "--no-display-prompt", "--temp", "0", "--seed", "42", "-n", "640",
        "--grammar-file", str(root / "response.gbnf"), "-f", str(formatted)]
t = time.monotonic()
p = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                   env={"PATH": os.defpath, "HOME": str(root)}, timeout=150)
result = {"case": name, "condition": condition, "returncode": p.returncode,
          "wall_s": round(time.monotonic() - t, 3),
          "max_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
          "argv": [Path(x).name if x.startswith(str(root.parent)) else x for x in argv],
          "ipv4_route_count": max(0, len(routes.splitlines()) - 1)}
Path(str(run) + ".stdout").write_text(p.stdout)
Path(str(run) + ".log").write_text(p.stderr)
result["metrics"] = [line.split("common_perf_print:", 1)[-1].strip()
                     for line in p.stderr.splitlines() if "common_perf_print:" in line]
if p.returncode == 0:
    try:
        obj = json.loads(p.stdout.strip().removesuffix("[end of text]").rstrip())
        edits = obj["edits"]
        if not 0 < len(edits) <= 10:
            raise ValueError("no edit or edit limit exceeded")
        src = source.read_text()
        updated = src
        for edit in edits:
            old, new = edit["old"], edit["new"]
            if not old or updated.count(old) != 1 or not old.strip() or old == new:
                raise ValueError("edit target missing, ambiguous, or unchanged")
            updated = updated.replace(old, new, 1)
        ast.parse(updated)
        Path(str(run) + ".proposal").write_text(updated)
        diff = difflib.unified_diff(src.splitlines(keepends=True), updated.splitlines(keepends=True),
                                   fromfile="a/" + paths[name], tofile="b/" + paths[name])
        Path(str(run) + ".diff").write_text("".join(diff))
        result["candidate"] = "syntax-valid; needs review and tests"
    except (ValueError, KeyError, TypeError, SyntaxError) as exc:
        result["candidate"] = f"rejected: {exc}"
else:
    result["candidate"] = "inference failed"
Path(str(run) + ".json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result), flush=True)
