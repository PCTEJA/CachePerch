"""Offline Qwen chat over the Colibri native pipe protocol. Python 3.10+."""
import argparse
import codecs
import contextlib
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

MAX_PAYLOAD = 1024 * 1024


class ContextExceeded(RuntimeError):
    """The rendered prompt exceeds the input budget; no answer was started."""


def render(turns):
    return "".join(f"<|im_start|>{role}\n{text}<|im_end|>\n" for role, text in turns) + "<|im_start|>assistant\n"


def executable(directory, name):
    return Path(directory) / (name + ".exe" if os.name == "nt" else name)


class Engine:
    def __init__(self, binary, model, threads=2, context=1024, wait=None, timeout=120):
        self.binary, self.model = Path(binary).resolve(), Path(model).resolve(strict=True)
        self.timeout = timeout
        self.env = dict(os.environ, SNAP=str(self.model), SERVE="1", KV_SLOTS="1",
                        OMP_NUM_THREADS=str(threads), COLI_NO_OMP_TUNE="1", SEED="1",
                        Q36_MAXT=str(context), USAGE_SAVE="0", COLI_VULKAN="0", COLI_CUDA="0",
                        COLI_METAL="0")
        if wait == "stock":
            self.env.pop("OMP_WAIT_POLICY", None)
        elif wait is not None:
            self.env["OMP_WAIT_POLICY"] = wait
        self.queue = queue.Queue(maxsize=512)
        self.finished = threading.Event()
        self.request_id = 0
        self.proc = None

    def _put(self, value):
        while not self.finished.is_set():
            try:
                self.queue.put(value, timeout=.2)
                return
            except queue.Full:
                continue

    def _read(self):
        stream = self.proc.stdout
        try:
            while not self.finished.is_set():
                header = stream.readline(1024 * 1024)
                if not header.endswith(b"\n"):
                    raise RuntimeError("Engine stream ended before a complete protocol frame.")
                fields = header.rstrip(b"\r\n").split()
                data = None
                if fields and fields[0] in (b"DATA", b"ECHO"):
                    length = int(fields[2])
                    if not 0 <= length <= MAX_PAYLOAD:
                        raise ValueError("Invalid engine frame length.")
                    data = stream.read(length)
                    if len(data) != length or stream.read(1) != b"\n":
                        raise RuntimeError("Incomplete engine payload.")
                self._put((time.perf_counter(), fields, data))
        except (OSError, ValueError, RuntimeError, IndexError) as exc:
            self._put(exc)

    def _next(self, deadline):
        try:
            event = self.queue.get(timeout=max(0, deadline-time.perf_counter()))
        except queue.Empty as exc:
            raise TimeoutError("Timed out waiting for the native engine.") from exc
        if isinstance(event, Exception):
            raise event
        return event

    def __enter__(self):
        start = time.perf_counter()
        self.proc = subprocess.Popen([str(self.binary), "2", "8"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.env)
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()
        try:
            while True:
                ts, fields, _ = self._next(start+self.timeout)
                if fields == [b"\x01\x01READY\x01\x01"]:
                    self.load_s = ts-start
                    return self
        except BaseException:
            self.close()
            raise

    def close(self):
        if not self.proc:
            return
        self.finished.set()
        with contextlib.suppress(OSError):
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.thread.join(timeout=2)
        self.proc.stdout.close()

    def __exit__(self, *args):
        self.close()

    def ask(self, prompt, cap, emit=None):
        payload = prompt.encode("utf8")
        if len(payload) > MAX_PAYLOAD:
            raise ContextExceeded("The rendered prompt exceeds the 1 MiB input limit.")
        if not payload or "\x00" in prompt or not 1 <= cap <= 4096:
            raise ValueError("Use a nonempty UTF-8 prompt up to 1 MiB and an output cap of 1–4096.")
        self.request_id += 1
        ident = str(self.request_id).encode("ascii")
        msg = b"SUBMIT %s 0 %d %d 0 1\n" % (ident,len(payload),cap)
        times, texts, chunks = [], [], []
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        accepted = first_text = prof = None
        start = time.perf_counter()
        self.proc.stdin.write(msg + payload + b"\n")
        self.proc.stdin.flush()
        while True:
            ts, f, data = self._next(start+self.timeout)
            if not f:
                continue
            if f[0] == b"PROF":
                prof = [float(v) for v in f[1:]]
                continue
            if f[0] not in (b"ACCEPT", b"DATA", b"DONE", b"ERROR"):
                continue
            if len(f)<2 or f[1]!=ident:
                raise RuntimeError("Response belongs to a different request.")
            if f[0] == b"ERROR":
                if accepted is None and f[2:3] == [b"CONTEXT_EXCEEDED"]:
                    detail = b" ".join(f[3:]).decode("ascii", "replace")
                    raise ContextExceeded(f"No room for an answer in this context ({detail}).")
                raise RuntimeError("Engine refused the request: "+b" ".join(f[2:]).decode("utf8","replace"))
            if f[0] == b"ACCEPT":
                accepted=ts
            elif f[0] == b"DATA":
                if accepted is None:
                    raise RuntimeError("Engine sent data before accepting the request.")
                chunks.append(data)
                times.append(ts)
                piece=decoder.decode(data)
                if piece:
                    texts.append(piece)
                    if first_text is None: first_text=ts
                    if emit: emit(piece)
            else:
                if accepted is None or len(f)<9 or f[2]!=b"STAT":
                    raise RuntimeError("Incomplete engine completion record.")
                end=decoder.decode(b"",final=True)
                if end:
                    texts.append(end)
                    if first_text is None: first_text=ts
                    if emit: emit(end)
                gaps=[b-a for a,b in zip(times,times[1:])]
                metrics=dict(request_s=ts-start, accepted_s=accepted-start,
                             first_text_s=None if first_text is None else first_text-start,
                             prompt_tokens=int(f[7]), generated_tokens=int(f[3]),
                             engine_decode_tok_s=float(f[4]), engine_decode_s=prof[0] if prof else None,
                             chunk_gaps_s=gaps, output_sha256=hashlib.sha256(b"".join(chunks)).hexdigest(),
                             limited=bool(int(f[8])))
                return "".join(texts),metrics


def conversation(engine, *, cap, interactive, question=None, stats=False, keep_turns=None):
    history = []
    while True:
        try:
            current = input("> ") if interactive else question
        except EOFError:
            return
        if interactive and current == "/exit":
            return
        if interactive and current == "/reset":
            history.clear()
            continue
        if interactive and current == "/drop":
            if history:
                del history[:2]
                print("Dropped the oldest exchange. Send your question again.", file=sys.stderr)
            else:
                print("There are no saved exchanges to drop.", file=sys.stderr)
            continue
        if not current.strip():
            continue
        turns = history + [("user", current)]
        try:
            answer, metrics = engine.ask(render(turns), cap, lambda s: print(s, end="", flush=True))
        except ContextExceeded as exc:
            if not interactive:
                raise
            hint = " Use /drop or /reset and resend." if history else " Shorten your question and resend."
            print(f"CachePerch: {exc}{hint}", file=sys.stderr)
            continue
        print()
        if stats:
            print(json.dumps(dict(load_s=engine.load_s, **metrics)), file=sys.stderr)
        if not interactive:
            return
        history = turns + [("assistant", answer)]
        if keep_turns is not None:
            history = history[-2 * keep_turns:] if keep_turns else []


def main():
    p=argparse.ArgumentParser(description="Stream a local Qwen3 answer on the CPU.")
    p.add_argument("mode",choices=("ask","chat"))
    p.add_argument("question",nargs="?")
    p.add_argument("--model",required=True,type=Path)
    p.add_argument("--bin-dir",default=Path(__file__).resolve().parent/"build",type=Path)
    p.add_argument("--threads",type=int,choices=(1,2,4),default=2)
    p.add_argument("--ctx",type=int,default=1024)
    p.add_argument("--max-tokens",type=int,default=64)
    p.add_argument("--stats",action="store_true")
    p.add_argument("--keep-turns", type=int, metavar="N",
                   help="In chat, send only the last N complete exchanges (0 sends no history).")
    p.add_argument("--group-projections", action="store_true", help="Try grouped resident Q4_0 projections.")
    p.add_argument("--heap-bpe", action="store_true", help="Use the indexed merge heap for long tokenizer pieces.")
    p.add_argument("--budget-mib",type=int,nargs=5,metavar=("WEIGHTS","KV","SCRATCH","GATEWAY","RESERVE"),
                   help="Run the native capacity check before loading. A known shortage stops this launch.")
    a=p.parse_args()
    if a.ctx<2 or a.ctx>131072 or a.max_tokens<1 or a.max_tokens>=a.ctx or a.max_tokens>4096:
        p.error("Use 2–131072 context tokens and a smaller output cap of 1–4096.")
    if a.mode == "ask" and not (a.question and a.question.strip()):
        p.error("ask needs a nonempty question")
    if a.mode=="chat" and a.question is not None: p.error("chat takes questions on stdin")
    if a.keep_turns is not None and (a.mode != "chat" or a.keep_turns < 0):
        p.error("--keep-turns is a nonnegative integer for chat only")
    if a.budget_mib:
        names=["weights","kv","scratch","gateway","reserve"]
        args=[v for name,n in zip(names,a.budget_mib) for v in (f"--{name}-mib",str(n))]
        check=subprocess.run([executable(a.bin_dir,"cacheperch-preflight"),*args],capture_output=True,text=True)
        print((check.stdout or check.stderr).strip(),file=sys.stderr)
        if check.returncode not in (0,3): return check.returncode
    engine = Engine(executable(a.bin_dir,"qwen36"),a.model,a.threads,a.ctx)
    if a.group_projections:
        engine.env["CACHEPERCH_PROJECTIONS"] = "1"
    if a.heap_bpe:
        engine.env["CACHEPERCH_HEAP_BPE"] = "1"
    with engine as e:
        conversation(e, cap=a.max_tokens, interactive=a.mode == "chat",
                     question=a.question, stats=a.stats, keep_turns=a.keep_turns)
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError,ValueError,RuntimeError) as exc:
        print(f"CachePerch: {exc}",file=sys.stderr)
        sys.exit(1)
