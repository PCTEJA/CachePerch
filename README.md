<div align="center">
  <img src="docs/assets/cacheperch-banner.png" width="960" alt="CachePerch wordmark beside a pixel-art kingfisher perched on CPU cache blocks">

  <h1>CachePerch</h1>

  <p><strong>Local Qwen chat on a CPU. No server to run.</strong></p>

  <p>
    <a href="https://github.com/PCTEJA/CachePerch/actions/runs/47593744404"><img alt="GitHub Actions: verified" src="https://img.shields.io/badge/CPU_validation-verified-1f9d81"></a>
    <a href="docs/GITHUB-CPU-VALIDATION.md"><img alt="Offline chat verified in a 1 GiB container" src="https://img.shields.io/badge/offline_chat-1_GiB_container-167d9a"></a>
    <a href="LICENSE"><img alt="Apache 2.0 license" src="https://img.shields.io/badge/license-Apache_2.0-556270"></a>
  </p>

  <p><a href="#quickstart">Quickstart</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="#benchmarks">Benchmarks</a> · <a href="01-ARCHITECTURE.md">Architecture</a></p>
</div>

CachePerch runs a pinned **Qwen3-0.6B Q4_0 GGUF** on an **x86‑64 CPU** using the Colibri C engine. The optional Python client streams text and keeps a multi-turn conversation over a local pipe. After the build and model download, inference works offline on Linux and Windows. No GPU, API key, or HTTP server is needed.

> **中文简介**：CachePerch 是一个面向 x86‑64 CPU 的本地推理项目。下载模型并完成构建后，即可离线运行 Qwen3-0.6B，进行流式、多轮对话。[查看简体中文快速入门 →](README.zh-CN.md)

**Primary development:** [Qwen4 + Headroom on CPU](experiments/README.md) · [Architecture and gates](experiments/PLAN.md). Full Qwen4 inference is not yet validated. For the released Colibri/Qwen3-0.6B build, use the [stable Qwen3 branch](https://github.com/PCTEJA/CachePerch/tree/cacheperch/qwen3-cpu) or [v0.3.0](https://github.com/PCTEJA/CachePerch/releases/tag/v0.3.0). The C build and original client below still run Qwen3.

## Quickstart

### 1. Build the runtime

On Linux, install Git, Python 3.10+, CMake, Ninja, and a GCC toolchain with OpenMP and pthreads. From a terminal:

```bash
git clone https://github.com/PCTEJA/CachePerch.git
cd CachePerch
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
```

This is the **portable x86‑64 build**. A source-only build runs eight suites; configure with `-DCACHEPERCH_TEST_MODEL="$model"` after setting the verified model path below to enable the ninth suite.

<details>
<summary><strong>Windows: use the agent kit or build with MinGW-w64</strong></summary>

For a portable Windows build, follow the [agent kit restore instructions](CACHEPERCH-AGENT-HANDOFF.md#1-restore-from-the-files-in-this-kit). A Git clone contains source, not the packaged Windows binaries. To build from source, open PowerShell with MinGW-w64 GCC, Git, CMake, and Ninja on your PATH:

```powershell
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_STATIC_WINDOWS=ON
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
```

</details>

### 2. Download and verify the model

Download the [pinned Qwen3-0.6B Q4_0 GGUF](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/233b3855f89029f46416b3e8fe5970c79b2ad25d/Qwen3-0.6B-Q4_0.gguf?download=true) into `models/` at the checkout root. The checkpoint is **382,156,480 bytes** and is distributed separately under the [model’s terms](https://huggingface.co/Qwen/Qwen3-0.6B).

```bash
model="$(realpath models/Qwen3-0.6B-Q4_0.gguf)"
printf '%s  %s\n' b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd "$model" | sha256sum -c -
```

<details>
<summary>PowerShell checksum</summary>

```powershell
$model = (Resolve-Path '.\models\Qwen3-0.6B-Q4_0.gguf').Path
$expected = 'b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd'
if ((Get-FileHash $model -Algorithm SHA256).Hash -ne $expected) { throw 'Checkpoint hash mismatch' }
```

</details>

### 3. Ask a question or start a chat

```bash
python3 cacheperch.py ask "What is the capital of Japan? Give only the city name. /no_think" --model "$model" --threads 2 --ctx 1024 --max-tokens 96
python3 cacheperch.py chat --model "$model" --threads 2 --ctx 1024 --max-tokens 96
```

On Windows, use `python` in place of `python3`. The recorded response contains **Tokyo**. In chat, try asking which country it’s in. Use `/reset` to clear the conversation and `/exit` to quit. Add `--stats` for timing and token counts on stderr. A small output cap can cut off a reply.

<details>
<summary><strong>Before loading on a memory-limited machine</strong></summary>

```bash
./build/cacheperch-preflight --weights-mib 512 --kv-mib 64 --scratch-mib 128 --gateway-mib 64 --reserve-mib 512
```

Use `build\cacheperch-preflight.exe` from Windows. These are examples, not a measured memory requirement. Exit codes: `0` estimated fit; `2` insufficient memory; `3` incomplete information; `64` invalid input. Pass the same five values to the client using `--budget-mib WEIGHTS KV SCRATCH GATEWAY RESERVE` to stop the launch on a known shortage. The probe estimates fit; it does not reserve RAM. The [architecture guide](01-ARCHITECTURE.md) explains how the budget and local worker fit together.

</details>

## Direct native command

<details>
<summary>Run the C engine without the Python client</summary>

On Linux, with the verified `$model` from the quickstart:

```bash
prompt="$(mktemp)"
printf '<|im_start|>user\nName one color. /no_think<|im_end|>\n<|im_start|>assistant\n' > "$prompt"
SNAP="$model" OMP_NUM_THREADS=2 COLI_NO_OMP_TUNE=1 Q36_MAXT=1024 N_NEW=64 USAGE_SAVE=0 \
  ./build/qwen36 2 8 "$prompt"
rm -f "$prompt"
```

On Windows, in a fresh PowerShell session with the verified `$model`:

```powershell
$env:SNAP = $model
$env:OMP_NUM_THREADS = '2'
$env:COLI_NO_OMP_TUNE = '1'
$env:Q36_MAXT = '1024'
$env:N_NEW = '64'
$env:USAGE_SAVE = '0'
$prompt = "<|im_start|>user`nName one color. /no_think<|im_end|>`n<|im_start|>assistant`n"
[IO.File]::WriteAllText((Join-Path $PWD 'prompt.txt'), $prompt, [Text.UTF8Encoding]::new($false))
.\build\qwen36.exe 2 8 prompt.txt
```

</details>

## Benchmarks

| Experiment | What we verified |
| --- | --- |
| [Offline chat in a 1 GiB container](docs/GITHUB-CPU-VALIDATION.md) | Both Linux builds passed 9/9 suites and completed chat without a network or OOM kill. Whole-container peaks: **550 MiB portable**, **580 MiB host-tuned**. |
| [Grouped projections](docs/GITHUB-CPU-VALIDATION.md#portable-projection-timing) | The hosted portable build matched **45/45** stock/grouped output pairs. Two-thread short-turn median: **11.163 → 9.716 s** (13.0% lower latency). The separate host-tuned experiment did not reproduce the gain, so grouping stays opt-in. |
| [Matched llama.cpp comparison](docs/LINUX-LLAMA-COMPARISON.md) | All ten output pairs matched for the tested prompts. With two threads and an eight-token cap, short-request medians were **0.328 s CachePerch** and **0.424 s llama.cpp**. Includes different transports and excludes startup; not a general speed ranking. |
| [Tokenizer and OpenMP experiments](docs/LINUX-PERFORMANCE.md#tokenizer-result) | Heap BPE sped up a synthetic long pretoken; gains were small and mixed on real documents. [Passive waiting](docs/RESULTS.md) regressed on the tested Windows host. Both defaults remain stock. |

Try `--group-projections` or `--heap-bpe` separately for experiments. The [registered gate](docs/RESIDENT-EXPERIMENT.md) compares latency, memory and output equivalence; an eligible result calls for replication, not a default change. The tested checkpoint is **dense**, so these runs do not establish routed MoE or disk-prefetch performance.

## How it works

```mermaid
flowchart LR
    U["Prompt or chat history"] --> C["Python CLI: renders ChatML"]
    C -->|"local pipe"| E["Colibri C worker: tokenize, prefill, decode"]
    M["Pinned GGUF on disk"] --> E
    E -->|"streamed text · completion stats"| C
    C --> U
```

- [Architecture and native entry point](01-ARCHITECTURE.md) · [Execution steps](02-STEPS.md) · [Continuation handoff](CACHEPERCH-AGENT-HANDOFF.md)
- [Algorithms and experimental invariants](docs/ALGORITHMS-AND-RESEARCH.md) · [Raw evidence](evidence) · [Upstream audit](docs/UPSTREAM-AUDIT.md) · [Release and stage status](docs/RELEASE-CLOSURE.md) · [Contributing](CONTRIBUTING.md)

## Credits and licensing

CachePerch builds on [Colibri](https://github.com/JustVugg/colibri), and its matched CPU comparison uses [llama.cpp](https://github.com/ggml-org/llama.cpp). The source and notices for the pinned Colibri snapshot are in [`upstream/colibri`](upstream/colibri). The selected DeepSeek Harness references and their MIT license are in [`upstream/deepseek-harness`](upstream/deepseek-harness). New CachePerch code is [Apache-2.0](LICENSE). Model weights are not included.
