# CachePerch

**Starting from the agent kit?** Extract the outer ZIP and run `python kit/restore_kit.py checkout` as shown in the [current handoff](CACHEPERCH-AGENT-HANDOFF.md). The checkout includes a portable Windows runtime. Linux users can build from source.

The resident CPU branch adds two opt-in native paths. Use `--group-projections` to share quantized activations between Q4_0 projections, and `--heap-bpe` to accelerate long tokenizer pieces. All 45 trained-model response pairs matched. Grouped projections missed the 10% latency threshold, so stock remains the default. [Algorithm details](docs/ALGORITHMS-AND-RESEARCH.md) · [Raw runs and decision](evidence/resident-v2)

Run a local Qwen chat on an x86-64 CPU with the Colibri C engine. The optional Python client supports streaming and multi-turn conversations. Once the model and executables are present, both entry points operate offline.

## Quickstart on Windows

Open PowerShell in the restored checkout and use Python 3.10 or later for the client. The portable Windows x86-64 executables are in `build`. Source-only checkouts can build them with the commands below.

1. Acquire the **Qwen3-0.6B Q4_0** GGUF once. The tested file is 382,156,480 bytes. The offline model test validated its 310 tensors and tokenizer. A two-turn chat on the test laptop answered “Tokyo” and “Japan,” and repeating the first prompt after `/reset` reproduced its output. [Pinned download](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/233b3855f89029f46416b3e8fe5970c79b2ad25d/Qwen3-0.6B-Q4_0.gguf?download=true) · [Recorded conversation](evidence/qwen3-06b-q4_0-run1/smoke.json) · [Model card and license](https://huggingface.co/Qwen/Qwen3-0.6B)
2. Set the local path and verify the full SHA-256.

```powershell
$model = (Resolve-Path '..\models\Qwen3-0.6B-Q4_0.gguf').Path
$expected = 'b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd'
if ((Get-FileHash $model -Algorithm SHA256).Hash -ne $expected) { throw 'Checkpoint hash mismatch' }
```

3. Ask a question or start an interactive session. Type `/reset` to clear the current conversation and `/exit` to quit.

```powershell
python cacheperch.py ask "What is the capital of Japan? Give only the city name. /no_think" --model "$model" --threads 2 --ctx 1024 --max-tokens 96
python cacheperch.py chat --model "$model" --threads 2 --ctx 1024 --max-tokens 64
```

The CLI renders Qwen ChatML and defaults to greedy generation. A small output cap may cut off an answer, especially when the model emits reasoning. Use `--stats` for local timing on stderr. Start with one or two threads. The format header, repacked matrices, KV cache, scratch, worker and OS reserve all compete for memory. A machine with 16 GiB installed can still have too little available memory to load safely.

## Direct native command

This path needs a rendered UTF-8 text file, the executable and the GGUF. Run in a fresh PowerShell session.

```powershell
$env:SNAP = (Resolve-Path '..\models\Qwen3-0.6B-Q4_0.gguf').Path
$env:OMP_NUM_THREADS = '2'
$env:COLI_NO_OMP_TUNE = '1'
$env:Q36_MAXT = '1024'
$env:N_NEW = '64'
$env:USAGE_SAVE = '0'
$prompt = "<|im_start|>user`nName one color.<|im_end|>`n<|im_start|>assistant`n"
[IO.File]::WriteAllText((Join-Path $PWD 'prompt.txt'), $prompt, [Text.UTF8Encoding]::new($false))
.\build\qwen36.exe 2 8 prompt.txt
```

## Build from source

Use CMake, Ninja and a GCC toolchain with OpenMP and pthreads. The Windows build used MinGW-w64 GCC 13.2.0, CMake 3.29.2 and Ninja 1.12.0. For this toolchain the following option links its runtime libraries into the Windows executables.

```powershell
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_STATIC_WINDOWS=ON
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
```

On Linux use the same commands with the static Windows option omitted. Linux cgroup parsing was exercised with controlled fixtures on Windows. Linux execution and hardware other than the test laptop remain unverified. The default compiler target omits `-march=native`. Use a separate build with `-DCACHEPERCH_NATIVE=ON` for a locally tuned binary.

## Memory preflight

Run the probe independently or pass the same five MiB estimates to `cacheperch.py` through `--budget-mib WEIGHTS KV SCRATCH GATEWAY RESERVE`. Weights and reserve must be positive. The following numbers illustrate the interface. They require calibration for a given model, context and machine.

```powershell
.\build\cacheperch-preflight.exe --weights-mib 512 --kv-mib 64 --scratch-mib 128 --gateway-mib 64 --reserve-mib 512
```

Exit 0 means estimated fit, 2 means insufficient available memory, 3 indicates incomplete information, and 64 indicates invalid input. The CLI stops before loading on exit 2. A fit estimate does not reserve memory.

## Evidence and continuation

The trained checkpoint completed 90 of 90 benchmark requests. At two threads the median short request took 0.708 s with stock and 0.908 s with passive waiting (+28.2%). CachePerch keeps stock. [Results, release thresholds and raw measurements](docs/RESULTS.md)

Read [the architecture](01-ARCHITECTURE.md), [execution steps](02-STEPS.md), and [handoff](03-HANDOFF.md). The archive also includes `history.bundle`, which restores the local branch and its history. The full Colibri source and notices are under `upstream/colibri`. The selected DeepSeek Harness source and MIT license are under `upstream/deepseek-harness`. New CachePerch code uses Apache-2.0. Model weights are obtained separately.

### Linux replication

- [Linux correctness, offline chat, and memory limits](docs/LINUX-VALIDATION.md)
- [Matched CPU comparison with llama.cpp](docs/LINUX-LLAMA-COMPARISON.md)
- [Projection and tokenizer benchmark settings and evidence](docs/LINUX-PERFORMANCE.md)
