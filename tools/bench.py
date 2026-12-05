"""Paired CPU-only native-pipe benchmark. Writes one recoverable JSON record per turn."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cacheperch import Engine, render

SHORT = "Name one gas that plants absorb during photosynthesis."
LONG = ("A town measured its park temperature at dawn and noon for seven days. "
        "Trees shaded the north bench, while the south bench faced the sun. ") * 3
LONG += "Summarize the difference between the two benches in one sentence."
FOLLOW = "Which bench would you choose at noon, and why?"


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1<<20),b""): h.update(block)
    return h.hexdigest()


def peak(proc):
    if sys.platform.startswith("linux"):
        try:
            for line in Path(f"/proc/{proc.pid}/status").read_text().splitlines():
                if line.startswith("VmHWM:"): return int(line.split()[1])*1024
        except OSError: pass
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes as w
        class Counters(ctypes.Structure):
            _fields_=[("cb",w.DWORD),("faults",w.DWORD)]+[(x,ctypes.c_size_t) for x in
                ("peak_ws","ws","peak_paged","paged","peak_nonpaged","nonpaged","pagefile","peak_pagefile")]
        fn=ctypes.windll.psapi.GetProcessMemoryInfo
        fn.argtypes=[w.HANDLE,ctypes.POINTER(Counters),w.DWORD]
        c=Counters()
        c.cb=ctypes.sizeof(c)
        if fn(int(proc._handle),ctypes.byref(c),c.cb): return c.peak_ws
    return None


def quantile95(values):
    return sorted(values)[math.ceil(.95*len(values))-1] if values else None


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--engine",type=Path,required=True)
    ap.add_argument("--model",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--kind",choices=["fixture","checkpoint"],required=True)
    ap.add_argument("--compare", choices=("wait", "projections"), default="wait")
    ap.add_argument("--repeats",type=int,default=5)
    ap.add_argument("--threads",nargs="+",type=int,choices=[1,2,4],default=[1,2,4])
    ap.add_argument("--ctx",type=int,default=1024)
    ap.add_argument("--cap",type=int,default=16)
    a=ap.parse_args()
    if a.repeats<1: ap.error("Use at least one repeat.")
    a.out.mkdir(parents=True,exist_ok=True)
    raw=a.out/"runs.jsonl"
    if raw.exists(): ap.error("Use a fresh output directory to preserve prior runs.")
    policies = ("stock", "grouped") if a.compare == "projections" else ("stock", "PASSIVE")
    manifest=dict(kind=a.kind,comparison=a.compare,engine_sha256=digest(a.engine),model_sha256=digest(a.model),
                  model=a.model.name,engine=a.engine.name,system=platform.platform(),
                  processor=platform.processor(),threads=a.threads,context=a.ctx,output_cap=a.cap,
                  repeats=a.repeats,sampler="greedy; top_p=1; SEED=1",slot=0,prompt_sha256=[
                      hashlib.sha256(t.encode()).hexdigest() for t in (SHORT,LONG,FOLLOW)],
                  affinity="OS default, inherited by each member of each pair",
                  page_cache="No OS cache flush; process start to READY includes loading",
                  peak_scope="engine only; Win32 peak working set or Linux VmHWM")
    (a.out/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n","utf8")
    rows=[]
    with raw.open("x",encoding="utf8",buffering=1) as out:
        def save(row):
            rows.append(row)
            out.write(json.dumps(row)+"\n")
        for threads in a.threads:
            for rep in range(a.repeats):
                order=policies if rep%2==0 else policies[::-1]
                for order_ix,policy in enumerate(order):
                    base=dict(threads=threads,repeat=rep,order=order_ix,policy=policy)
                    condition="startup"
                    try:
                        engine = Engine(a.engine, a.model, threads, a.ctx,
                                        wait="stock" if a.compare == "projections" else policy)
                        engine.env["CACHEPERCH_PROJECTIONS"] = "1" if policy == "grouped" else "0"
                        engine.env["CACHEPERCH_HEAP_BPE"] = "0"
                        with engine as e:
                            e.ask(render([("user","Give one color.")]),a.cap)
                            history=[]
                            for condition,q in (("short",SHORT),("long",LONG),("followup",FOLLOW)):
                                turns=(history if condition=="followup" else [])+[("user",q)]
                                reply,m=e.ask(render(turns),a.cap)
                                history=turns+[("assistant",reply)]
                                save(dict(**base,condition=condition,ok=True,
                                          process_ready_s=e.load_s,peak_engine_bytes=peak(e.proc),**m))
                    except (OSError,ValueError,RuntimeError) as exc:
                        save(dict(**base,condition=condition,ok=False,error=str(exc)))
    groups=[]
    for th in a.threads:
        for condition in ("short","long","followup"):
            for policy in policies:
                group=[r for r in rows if r["ok"] and (r["threads"],r["condition"],r["policy"])==(th,condition,policy)]
                if not group: continue
                def stats(k):
                    values=[r[k] for r in group if r[k] is not None]
                    return None if not values else dict(median=statistics.median(values),p95=quantile95(values),
                                                        min=min(values),max=max(values))
                groups.append(dict(threads=th,condition=condition,policy=policy,n=len(group),
                                   response_s=stats("request_s"),first_text_s=stats("first_text_s"),
                                   decoded_tokens_per_s=stats("engine_decode_tok_s"),peak_bytes=stats("peak_engine_bytes"),
                                   p95_chunk_gap_s=quantile95([v for r in group for v in r["chunk_gaps_s"]])))
    (a.out/"summary.json").write_text(json.dumps(groups,indent=2)+"\n","utf8")
    failures=[r for r in rows if not r["ok"]]
    print(f"{len(rows)-len(failures)} successful turn records; {len(failures)} failed runs.")
    return int(bool(failures))


if __name__=="__main__": sys.exit(main())
