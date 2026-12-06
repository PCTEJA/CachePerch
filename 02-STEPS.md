# CachePerch continuation steps

These commands reproduce the earlier CPU scheduling experiment. For current archive names, restore steps, staged Git refs and resident algorithms, use [the agent handoff](CACHEPERCH-AGENT-HANDOFF.md).

The first trained-model run is in [the checkpoint evidence](evidence/qwen3-06b-q4_0-run1). Use steps 1 and 2 on a new machine. Steps 3 and 4 reproduce the smoke test and scheduling comparison. The [handoff](03-HANDOFF.md) identifies remaining work.

## 1. Open the implementation

The continuation checkout on the test laptop is `C:\Users\pctej\Documents\ChatGPT\cacheperch\CachePerch`. The release ZIP extracts to `CachePerch` with the code, evidence, executables and Git bundle. To restore the branch on another machine, open PowerShell in the extracted folder and run:

```powershell
git clone -b cacheperch/cpu .\history.bundle ..\CachePerch-checkout
Set-Location ..\CachePerch-checkout
git status --short --branch
git log -3 --oneline
```

If Git for Windows reports a sandbox error containing `NtCreateDirectoryObject`, use the native bundle reader in a new directory. From the extracted release folder:

```powershell
$bundle = (Resolve-Path .\history.bundle).Path
$target = '..\CachePerch-recovered'
git init "$target"
$line = git -C "$target" bundle unbundle "$bundle" | Select-String 'refs/heads/cacheperch/cpu$'
if (-not $line) { throw 'Expected branch missing from bundle' }
$tip = ($line.ToString() -split '\s+')[0]
git -C "$target" checkout -b cacheperch/cpu $tip
Set-Location "$target"
```

**Exit condition:** the checkout contains `docs/audit-coverage.tsv`, `evidence/fixture/runs.jsonl`, and `upstream/colibri/c/qwen36.c`. The bundle includes committed source and evidence. The ready-to-run executables are in the extracted ZIP's `build` folder.

## 2. Verify the baseline without a trained model

```powershell
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_STATIC_WINDOWS=ON
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
```

The five default CTest suites cover capacity arithmetic, prefetch ownership, the sampler, CLI/cgroup limits, and stream framing. For the generated fixture, Python must also have NumPy available. Choose a new output path. The generator refuses to overwrite an existing file.

```powershell
python tools/make_fixture.py ..\fixtures\tiny.gguf
$fixture = (Resolve-Path ..\fixtures\tiny.gguf).Path
python cacheperch.py ask "Name one color." --model "$fixture" --ctx 256 --max-tokens 8 --stats
python tools/check_native.py --engine .\build\qwen36.exe --model "$fixture" --out ..\fixture-oracle-new.json
```

**Exit condition:** CTest passes, the smoke reaches a terminal native completion, and the oracle passes at 1, 2 and 4 threads. Random fixture text validates computation and plumbing. It cannot demonstrate instruction following.

## 3. Verify the trained Qwen3 checkpoint and run a conversation

The test laptop has the verified file in `..\models` beside the checkout. On another machine, place the pinned file there or substitute its local path below. [Pinned checkpoint](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/233b3855f89029f46416b3e8fe5970c79b2ad25d/Qwen3-0.6B-Q4_0.gguf?download=true)

```powershell
$model = (Resolve-Path '..\models\Qwen3-0.6B-Q4_0.gguf').Path
$sha = 'b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd'
if ((Get-FileHash $model -Algorithm SHA256).Hash -ne $sha) { throw 'Checkpoint hash mismatch' }
.\build\cacheperch-preflight.exe --weights-mib 512 --kv-mib 64 --scratch-mib 128 --gateway-mib 64 --reserve-mib 512
cmake -S . -B build "-DCACHEPERCH_TEST_MODEL=$model"
ctest --test-dir build -L model --output-on-failure
python cacheperch.py ask "What is the capital of Japan?" --model "$model" --threads 2 --ctx 1024 --max-tokens 96 --stats
python cacheperch.py chat --model "$model" --threads 2 --ctx 1024 --max-tokens 96
```

Adjust the example memory budgets to the machine and measured allocations. On a known shortage, free RAM or move the run to a suitable CPU before loading. On an uncertain result, inspect the reported headroom and visible limits. In chat, ask a question, follow up on its answer, then try `/reset` and `/exit`. Record the model hash, CPU, actual answer, completion status, and process-memory scope. The opt-in test verifies the hash, GGUF header/tokenizer and native text return. Inspect the answer for instruction following separately.

**Exit condition:** a completed trained-model CPU reply plus a successful follow-up and documented machine conditions. If the bytes are still unavailable, record that blocker and retain the fixture-only label.

## 4. Measure trained-model performance against stock

Run 1 reused the host-tuned executable from the fixture benchmark. The ZIP includes that binary for the test laptop in `build-native`; it requires the MinGW runtimes on PATH. On other hosts, configure a new Release build with `-DCACHEPERCH_NATIVE=ON` to tune for the local CPU. Use the same binary for both policies and a fresh evidence directory. Keep model, context, sampling, warm-up and output caps fixed. Run the timing tools sequentially with no competing builds or benchmarks.

```powershell
$engine = (Resolve-Path .\build-native\qwen36.exe).Path
$out = 'evidence/qwen3-06b-q4_0-run2'
python tools/bench.py --engine "$engine" --model "$model" --kind checkpoint --threads 1 2 4 --repeats 5 --ctx 1024 --cap 16 --out "$out"
python tools/check_native.py --engine "$engine" --model "$model" --out "$out/oracle.json"
python tools/profile_cpu.py --engine "$engine" --model "$model" --out "$out/direct-profile.json"
python tools/profile_client.py --engine "$engine" --model "$model" --out "$out/client-profile.json"
```

**Exit condition:** reconcile all expected records and failures, compare greedy IDs and logits (maximum absolute tolerance 1e-5), and report median and p95 first text, total reply time, p95 chunk gaps, engine decode counters and peak working set. Report process startup to READY separately from disk-cold load. Separate client startup from native inference. Record physical RAM, available RAM and any controlled memory limit.

## 5. Make the release decision and hand it forward

The registered gate is at least 10% lower two-thread median short-request latency on the **trained checkpoint**, equivalent greedy output, at most 5% more peak engine memory, and no more than 5% slower median reply time on the other resident conditions. Review raw outliers, sample sizes and failure counts. If evidence is mixed or incomplete, retain stock. [Preregistered design](docs/DESIGN.md)

Update `docs/RESULTS.md`, the README, and `03-HANDOFF.md` with the exact new evidence paths, tested commands and remaining gaps. Keep generated or downloaded weights outside the deliverable. Validate the final branch from a clean checkout and regenerate the bundle. Public publication requires a separate instruction.
