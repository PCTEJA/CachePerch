"""Compare greedy token IDs and native float32 logits across OpenMP wait policies."""
import argparse
import array
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
from bench import digest


def run(args, env, expected=0):
    proc=subprocess.run(args,env=env,capture_output=True,timeout=180)
    if proc.returncode not in ((expected,) if isinstance(expected,int) else expected):
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1000:])
    return proc


def tokens(proc, n):
    line=re.search(rb"(?m)^C engine : ([0-9 ]+)",proc.stdout)
    if not line: raise ValueError("Missing native token-ID record.")
    ids=list(map(int,line.group(1).split()))
    if len(ids)!=n: raise ValueError("Short native token-ID record.")
    return ids


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",required=True,type=Path)
    p.add_argument("--model",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--compare", choices=("wait", "projections"), default="wait")
    a=p.parse_args()
    records=[]
    identity = {"model_sha256": digest(a.model), "engine_sha256": digest(a.engine)}
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        for threads in (1,2,4):
            cmd=[str(a.engine.resolve()),"2","8"]
            env=dict(os.environ,SNAP=str(a.model.resolve()),OMP_NUM_THREADS=str(threads),COLI_NO_OMP_TUNE="1",
                     SEED="1",Q36_MAXT="512",Q36_KV="f16",USAGE_SAVE="0",COLI_VULKAN="0",COLI_CUDA="0",
                     COLI_METAL="0",Q36_MTP="0",COLI_LOOKUP="0")
            env.pop("OMP_WAIT_POLICY",None)
            env.update(CACHEPERCH_PROJECTIONS="0", CACHEPERCH_HEAP_BPE="0")
            prompt=root/"prompt.txt"
            prompt.write_bytes(b"<|im_start|>user\nGive one color.<|im_end|>\n<|im_start|>assistant\n")
            encoded=run([*cmd,str(prompt)],dict(env,TOK_ONLY="1"))
            ids=list(map(int,encoded.stdout.split()))
            if not ids: raise ValueError("Empty tokenized prompt.")
            ref=root/"ref.json"
            ref.write_text(json.dumps(dict(prompt_ids=ids,full_ids=ids+[0]*8)))
            # First run obtains the stock reference. Its oracle compares against placeholders.
            base_ids=tokens(run([*cmd,str(ref)],env,expected=(0,1)),8)
            ref.write_text(json.dumps(dict(prompt_ids=ids,full_ids=ids+base_ids)))
            previous=None
            for policy in ("stock", "grouped" if a.compare == "projections" else "PASSIVE"):
                dump=root/(policy+".f32")
                dump.unlink(missing_ok=True)
                cfg=dict(env,DUMP=str(dump))
                if policy=="PASSIVE": cfg["OMP_WAIT_POLICY"]=policy
                if policy=="grouped": cfg.update(CACHEPERCH_PROJECTIONS="1", CACHEPERCH_TRACE="1")
                proc=run([*cmd,str(ref)],cfg)
                dispatch = [line for line in proc.stderr.decode(errors="replace").splitlines()
                            if line.startswith("[cacheperch] grouped=")]
                if policy == "grouped" and not all(any(f"grouped={n} " in line for line in dispatch)
                                                    for n in (2, 3)):
                    raise ValueError("Checkpoint must exercise both grouped projection call sites.")
                measured=tokens(proc,8)
                buf=dump.read_bytes()
                logits=array.array("f")
                logits.frombytes(buf)
                if not logits or not all(map(math.isfinite,logits)): raise ValueError("Invalid logits.")
                diff=None
                if previous is not None:
                    if len(logits)!=len(previous): raise ValueError("Logit shape changed.")
                    diff=max(abs(x-y) for x,y in zip(logits,previous))
                if measured!=base_ids or (diff is not None and diff>1e-5):
                    raise ValueError("Token IDs or logits differ beyond the 1e-5 absolute tolerance.")
                records.append(dict(**identity,threads=threads,policy=policy,greedy_ids=measured,
                                   logit_floats=len(logits),logit_sha256=hashlib.sha256(buf).hexdigest(),
                                   dispatch=dispatch, max_absolute_difference=diff))
                previous=logits
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf8") as f: json.dump(records,f,indent=2)
    print("Three matched thread profiles passed the direct native oracle.")


if __name__=="__main__": main()
