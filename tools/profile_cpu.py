"""Time the native one-shot entry point and retain Colibri's own CPU phase counters."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from bench import SHORT, LONG, digest, render


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",type=Path,required=True)
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    env=dict(os.environ,SNAP=str(a.model.resolve()),Q36_MAXT="1024",N_NEW="16",USAGE_SAVE="0",
             SEED="1",COLI_TIMERS="1",COLI_NO_OMP_TUNE="1",OMP_NUM_THREADS="2",
             COLI_VULKAN="0",COLI_CUDA="0",COLI_METAL="0")
    env.pop("OMP_WAIT_POLICY",None)
    results=[]
    with tempfile.TemporaryDirectory() as d:
        prompt=Path(d)/"prompt.txt"
        for name,q in [("short",SHORT),("long",LONG)]:
            prompt.write_bytes(render([("user",q)]).encode())
            start=time.perf_counter()
            r=subprocess.run([str(a.engine.resolve()),"2","8",str(prompt)],env=env,capture_output=True,timeout=180)
            wall=time.perf_counter()-start
            log=r.stderr.decode("utf8","replace")
            if r.returncode: raise RuntimeError("Native profile failed with exit "+str(r.returncode))
            counters=[line for line in log.splitlines() if line.startswith(("[timers]","TTFT:","Speed:","PEAK RSS:"))]
            if not counters: raise ValueError("Engine timing counters are missing.")
            pat=r"prefill: (\d+) tokens\s+dn=([\d.]+) attn=([\d.]+) moe=([\d.]+).*?head=([\d.]+) ms"
            x=re.search(pat,log)
            calls=int(x[1]) if x else None
            phase_ms=sum(float(v) for v in x.groups()[1:]) if x else 0
            results.append(dict(condition=name,complete_process_s=wall,engine_counters=counters,
                                prompt_sha256=digest(prompt),prefill_tokens=calls,
                                prefill_counted_phase_ms=phase_ms if x else None,
                                counted_prefill_tok_s=calls*1000/phase_ms if calls and phase_ms else None))
    with a.out.open("x",encoding="utf8") as out: json.dump(results,out,indent=2)


if __name__=="__main__": main()
