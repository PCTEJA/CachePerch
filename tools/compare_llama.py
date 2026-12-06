"""Same-checkpoint, fresh-slot comparison against a local llama.cpp server."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import socket
from statistics import median
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request

from bench import SHORT, LONG, Engine, digest, peak, render
from check_native import run, tokens
from projection_gate import MODEL

CAP = 8
HTTP = build_opener(ProxyHandler({}))


def request(url, payload=None, timeout=60):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    with HTTP.open(req, timeout=timeout) as response:
        return json.load(response)


@contextlib.contextmanager
def server(exe, model, log_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    args = [exe, "-m", model, "--host", "127.0.0.1", "--port", str(port), "-ngl", "0",
            "--device", "none", "-np", "1", "-t", "2", "-tb", "2", "-c", "1024",
            "-ctk", "f16", "-ctv", "f16", "--no-warmup"]
    with log_path.open("w", encoding="utf8") as log:
        start = time.perf_counter()
        proc = subprocess.Popen(args, stdout=log, stderr=log)
        try:
            health_detail = "no response"
            while time.perf_counter() - start < 90 and proc.poll() is None:
                try:
                    health = request(url + "/health", timeout=1)
                    health_detail = repr(health)
                    if health.get("status") == "ok":
                        break
                except (URLError, TimeoutError) as exc:
                    health_detail = str(exc)
                    if isinstance(getattr(exc, "reason", None), PermissionError):
                        raise RuntimeError("Loopback connection denied: " + health_detail) from exc
                time.sleep(.1)
            else:
                raise RuntimeError("llama-server readiness failed: " + health_detail + "\n"
                                   + log_path.read_text(errors="replace")[-1500:])
            yield url, proc, time.perf_counter() - start
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def native_reference(engine, model, prompt, root):
    env = dict(os.environ, SNAP=str(model), Q36_MAXT="1024", Q36_KV="f16",
               OMP_NUM_THREADS="2", COLI_NO_OMP_TUNE="1", SEED="1", USAGE_SAVE="0",
               Q36_MTP="0", COLI_LOOKUP="0", COLI_CUDA="0", COLI_VULKAN="0",
               COLI_METAL="0", CACHEPERCH_PROJECTIONS="0", CACHEPERCH_HEAP_BPE="0")
    path = root / "prompt.txt"
    path.write_bytes(prompt.encode())
    cmd = [engine, "2", "8"]
    ids = list(map(int, run([*cmd, path], dict(env, TOK_ONLY="1")).stdout.split()))
    ref = root / "ref.json"
    ref.write_text(json.dumps(dict(prompt_ids=ids, full_ids=ids + [0]*CAP)))
    return ids, tokens(run([*cmd, ref], env, expected=(0, 1)), CAP)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("engine", "llama-server", "model", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--repeats", type=int, default=5)
    a = ap.parse_args()
    if a.repeats < 1 or a.out.exists():
        ap.error("Use a positive repeat count and a fresh output file.")
    model, exe, engine = a.model.resolve(), a.llama_server.resolve(), a.engine.resolve()
    if digest(model) != MODEL:
        ap.error("Checkpoint hash differs from the registered model.")
    version = subprocess.run([exe, "--version"], capture_output=True, check=True, timeout=15)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for condition, question in (("short", SHORT), ("long", LONG)):
            prompt = render([("user", question)])
            ids, reference = native_reference(engine, model, prompt, root)
            for rep in range(-1, a.repeats):
                for arm in (("native", "llama") if rep % 2 == 0 else ("llama", "native")):
                    if arm == "native":
                        session = Engine(engine, model, 2, 1024, wait="stock")
                        session.env.update(Q36_KV="f16", CACHEPERCH_PROJECTIONS="0", CACHEPERCH_HEAP_BPE="0",
                                           Q36_MTP="0", COLI_LOOKUP="0")
                        with session:
                            answer, stats = session.ask(prompt, CAP)
                            obs = dict(request_s=stats["request_s"], ready_s=session.load_s,
                                       prompt_count=stats["prompt_tokens"], output_count=stats["generated_tokens"],
                                       peak_bytes=peak(session.proc))
                    else:
                        with server(exe, model, root / "server.log") as (url, proc, ready):
                            encoded = request(url + "/tokenize", dict(content=prompt, add_special=False, parse_special=True))
                            start = time.perf_counter()
                            result = request(url + "/completion", dict(prompt=prompt, n_predict=CAP,
                                temperature=0, seed=1, repeat_penalty=1.0, cache_prompt=False, return_tokens=True))
                            elapsed = time.perf_counter() - start
                            answer = result["content"]
                            obs = dict(request_s=elapsed, ready_s=ready, prompt_count=result["tokens_evaluated"],
                                       output_count=result["tokens_predicted"], peak_bytes=peak(proc),
                                       same_prompt_ids=encoded["tokens"] == ids,
                                       same_greedy_ids=result["tokens"] == reference,
                                       reference_ids=reference, llama_ids=result["tokens"])
                    if rep >= 0:
                        rows.append(dict(condition=condition, repeat=rep, arm=arm, **obs,
                                         output_sha256=hashlib.sha256(answer.encode()).hexdigest()))
    cells = []
    for condition in ("short", "long"):
        sides = [[r for r in rows if r["arm"] == arm and r["condition"] == condition] for arm in ("native", "llama")]
        paired = all(b["same_prompt_ids"] and b["same_greedy_ids"] and
                     all(x[k] == b[k] for k in ("output_sha256", "prompt_count", "output_count"))
                     for x, b in zip(*sides))
        cells.append(dict(condition=condition, equivalent=paired,
                          native_median_s=median(r["request_s"] for r in sides[0]),
                          llama_median_s=median(r["request_s"] for r in sides[1])))
    info = dict(model_sha256=MODEL, native_sha256=digest(engine), llama_server_sha256=digest(exe),
                llama_version=(version.stdout + version.stderr).decode(errors="replace").strip(),
                scope="fresh CPU process and slot per observation; request excludes startup; native pipe / loopback HTTP; OS cache uncontrolled",
                threads=2, context=1024, cap=CAP, kv="f16", repetitions=a.repeats, cells=cells, rows=rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("x", encoding="utf8") as f:
        json.dump(info, f, indent=2)
    print(json.dumps(cells))


if __name__ == "__main__":
    main()
