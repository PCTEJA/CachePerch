<div align="center">
  <h1><img src="docs/assets/cacheperch-banner.png" width="560" alt="CachePerch"></h1>

  <p><strong>Local Qwen chat on a CPU. No server to run.</strong></p>

  <p>
    <a href="https://github.com/PCTEJA/CachePerch/actions/runs/47611380927"><img alt="Stable Qwen3 Linux checkpoint validation" src="https://img.shields.io/badge/Linux_checkpoint-validation-1f9d81"></a>
    <a href="docs/GITHUB-CPU-VALIDATION.md"><img alt="Offline chat verified in a 1 GiB container" src="https://img.shields.io/badge/offline_chat-1_GiB_container-167d9a"></a>
    <a href="LICENSE"><img alt="Apache 2.0 license" src="https://img.shields.io/badge/license-Apache_2.0-556270"></a>
  </p>

  <p><a href="#quickstart">Quickstart</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="#benchmarks">Benchmarks</a> · <a href="01-ARCHITECTURE.md">Architecture</a></p>
</div>

CachePerch runs a pinned **Qwen3-0.6B Q4_0 GGUF** on an **x86‑64 CPU** using the Colibri C engine. The optional Python client streams text and keeps a multi-turn conversation over a local pipe. After build and model setup, inference needs no GPU, API key, Internet connection, or HTTP server. This branch is the stable Qwen3 path. The `Q4_0` suffix is its 4-bit quantization format, not the Qwen4 model family.

| Platform | Evidence |
| --- | --- |
| Linux x86-64, GCC/OpenMP | [Current validation guide](docs/QWEN3-VALIDATION.md), plus portable and host-tuned [Linux checkpoint evidence](docs/GITHUB-CPU-VALIDATION.md). |
| Windows x86-64, MinGW-w64 | [Historical GCC 13.2/i7-1165G7 results](docs/RESULTS.md); build instructions below. The current branch was not revalidated on Windows. |

CachePerch builds on Colibri v2.3.0 and focuses on a reproducible, single-user dense CPU workflow. Upstream Colibri covers a much broader set of models and CPU/GPU/SSD configurations. This is not a drop-in replacement or a claim of overall higher speed.

> **中文简介**：CachePerch 是一个面向 x86‑64 CPU 的本地推理项目。下载模型并完成构建后，即可离线运行 Qwen3-0.6B，进行流式、多轮对话。[查看简体中文快速入门 →](README.zh-CN.md)

## Try the browser UI

[**Open Trace Inspector**](https://cacheperch-trace-inspector.netlify.app/) · [Load an example](https://cacheperch-trace-inspector.netlify.app/#example-iterator) · [Hugging Face Space](https://huggingface.co/spaces/pcteja/cacheperch-trace-inspector) · [Project overview and Hugging Face models](CachePerch-Overview.md)

The read-only inspector lists Python traceback frames and lets you copy a file location. It runs in your browser: no source uploads, no model calls, and no install. It is separate from the Qwen runtime below.

## Quickstart

### 1. Build the runtime

On Linux, install Git, Python 3.10+, CMake 3.20+, Ninja, and a GCC toolchain with OpenMP and pthreads. From a terminal:

```bash
git clone --branch cacheperch/qwen3-cpu https://github.com/PCTEJA/CachePerch.git &&
  cd CachePerch &&
  cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release &&
  cmake --build build --parallel 2 &&
  ctest --test-dir build --output-on-failure
```

This is the **portable x86‑64 build**. With Python available and testing enabled, expect **9 source suites**. Reconfigure with the verified checkpoint below for **10 suites**. The branch can advance; use the [immutable v0.3.0 tag and source kit](docs/RELEASE-CLOSURE.md) to reproduce the earlier release exactly.

<details>
<summary><strong>Windows: use the agent kit or build with MinGW-w64</strong></summary>

For a portable Windows build, follow the [agent kit restore instructions](CACHEPERCH-AGENT-HANDOFF.md#1-restore-from-the-files-in-this-kit). A Git clone contains source, not the packaged Windows binaries. To build from source, open PowerShell with MinGW-w64 GCC, Git, CMake, and Ninja on your PATH:

```powershell
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_STATIC_WINDOWS=ON
if ($LASTEXITCODE -ne 0) { throw 'CMake configure failed' }
cmake --build build --parallel 2
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
ctest --test-dir build --output-on-failure
if ($LASTEXITCODE -ne 0) { throw 'Source tests failed' }
```

</details>

### 2. Download and verify the model

The [pinned Unsloth GGUF](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/blob/233b3855f89029f46416b3e8fe5970c79b2ad25d/Qwen3-0.6B-Q4_0.gguf) is **382,156,480 bytes**. It is distributed separately under the [model's terms](https://huggingface.co/Qwen/Qwen3-0.6B). The helper uses Python's standard library and does not need a Hugging Face login.

```bash
model="$(python3 tools/model_setup.py --fetch)" &&
  cmake -S . -B build -DCACHEPERCH_TEST_MODEL="$model" &&
  ctest --test-dir build --output-on-failure
```

`--fetch` contacts Hugging Face only if the file is missing; the helper checks
size and SHA-256 before installing it. If you already saved the GGUF elsewhere,
run `python3 tools/model_setup.py --path "/path/to/Qwen3-0.6B-Q4_0.gguf"` to verify
it offline. It will not replace an existing file on a failed check. On a
filesystem that cannot safely install via hard link, download manually and
then verify with `--path`. Stop if verification fails.

The pinned SHA-256 is
`b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd`.

<details>
<summary>PowerShell checkpoint verification</summary>

```powershell
python tools/model_setup.py --fetch
if ($LASTEXITCODE -ne 0) { throw 'Checkpoint setup failed' }
$model = (Resolve-Path '.\models\Qwen3-0.6B-Q4_0.gguf').Path
cmake -S . -B build "-DCACHEPERCH_TEST_MODEL=$model"
if ($LASTEXITCODE -ne 0) { throw 'CMake configure failed' }
ctest --test-dir build --output-on-failure
if ($LASTEXITCODE -ne 0) { throw 'Checkpoint tests failed' }
```

</details>

### 3. Ask a question or start a chat

```bash
python3 cacheperch.py ask "What is the capital of Japan? Give only the city name. /no_think" --model "$model" --threads 2 --ctx 1024 --max-tokens 96
python3 cacheperch.py chat --model "$model" --threads 2 --ctx 1024 --max-tokens 96
```

On Windows, use `python` in place of `python3`. The checkpoint test requires a completed reply containing **Tokyo**. The [full chat check](docs/QWEN3-VALIDATION.md#verify-chat-and-reset) also tests the follow-up and reset. In chat, try asking which country it’s in. Use `/reset` to clear the conversation and `/exit` to quit. Add `--stats` for timing and token counts on stderr. A small output cap can cut off a reply.

**Keep a long chat within a small context.** Chat keeps all completed exchanges by default. If a new question doesn't fit, the session stays open and keeps its history. Use `/drop` to remove the oldest question-and-answer pair, or `/reset` to clear all history, then resend. Shorten a question that still won't fit on its own.

For tasks that don't need the entire conversation, add `--keep-turns 2` to the chat command to carry only the last two completed exchanges into the next question. Use `--keep-turns 0` for independent prompts. This can reduce the prompt token count; it does not change `--ctx`, compress model weights, or guarantee faster replies. Older exchanges outside the window are no longer available to the model.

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

On Windows, in PowerShell after verifying the checkpoint:

```powershell
$model = (Resolve-Path '.\models\Qwen3-0.6B-Q4_0.gguf').Path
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
| [Offline chat in a 1 GiB container](docs/GITHUB-CPU-VALIDATION.md) | In that historical run, both Linux builds passed 9/9 suites and completed chat without a network or OOM kill. Whole-container peaks: **550 MiB portable**, **580 MiB host-tuned**. |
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

## Scope and other branches

The stable path does not integrate Headroom, route MoE experts, or implement disk prefetch. Prompt-compression, attachment-cache and Qwen4 experiments remain on the [separate research branch](https://github.com/PCTEJA/CachePerch/tree/cacheperch/qwen4-headroom); the full Qwen4 checkpoint is not validated.

## Credits and licensing

CachePerch builds on [Colibri v2.3.0](https://github.com/JustVugg/colibri/releases/tag/v2.3.0), and its matched CPU comparison uses [llama.cpp](https://github.com/ggml-org/llama.cpp). The source and notices for the pinned Colibri snapshot are in [`upstream/colibri`](upstream/colibri). The selected DeepSeek Harness references and their MIT license are in [`upstream/deepseek-harness`](upstream/deepseek-harness). New CachePerch code is [Apache-2.0](LICENSE). Model weights are not included.
