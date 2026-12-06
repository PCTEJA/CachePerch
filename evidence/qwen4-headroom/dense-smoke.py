import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'experiments'))
from qwen4_cpu import LocalServer, check_server
from context import headroom_transform, prepare
import json, time
parser = argparse.ArgumentParser(description='Re-run the Qwen3 transport smoke; not a Qwen4 benchmark.')
parser.add_argument('server', type=Path)
parser.add_argument('dense_model', type=Path)
args = parser.parse_args()
server = args.server.resolve(strict=True)
check_server(server)
model = args.dense_model.resolve(strict=True)
data=[{"facility_identifier":f"F-{i:02}", "scheduled_status":"closed" if i==3 else "open",
       "division_name":"Documentation Operations","verification_method":"manual review"} for i in range(20)]
src=json.dumps(data,ensure_ascii=False,indent=2)
result=[]
with LocalServer(server,model,2,2048,60) as runner:
 for mode in ["headroom","off","off","headroom","headroom","off"]:
  start=time.perf_counter()
  compressed,n=prepare(src,headroom_transform() if mode=="headroom" else None)
  elapsed=time.perf_counter()-start
  out=[]
  metrics=runner.ask('What is the scheduled_status of facility F-03? Answer only open or closed.',
                     compressed,8,out.append,elapsed)
  result.append(dict(mode=mode,answer=''.join(out),blocks=n,bytes=len(compressed.encode()),**metrics))
print(json.dumps(result,indent=2))
