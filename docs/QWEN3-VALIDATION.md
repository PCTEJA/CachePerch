# Stable Qwen3: what to verify

This guide is for the stable `cacheperch/qwen3-cpu` branch. It validates
one model: **Qwen3-0.6B, Q4_0 GGUF** from `unsloth/Qwen3-0.6B-GGUF` at revision
`233b3855f89029f46416b3e8fe5970c79b2ad25d`, file
`Qwen3-0.6B-Q4_0.gguf` (382,156,480 bytes). Q4_0 is a quantization format,
not the Qwen4 family. Model files and binaries are not part of the Git tree.

The engine is pinned [Colibri v2.3.0, commit 2a89b1d](https://github.com/JustVugg/colibri/commit/2a89b1db88c2dac71d365c11385522da45e2e3b3).
CachePerch adds the local chat client, memory preflight, test fixtures,
portable-build workflow, and opt-in CPU experiments for this narrower use
case. Upstream supports other model families and accelerator/storage paths;
this guide does not certify them.

## Reproduce a checkout

For the updated stable line, see the [quickstart](../README.md#quickstart)
and record `git rev-parse HEAD` alongside your logs. To reproduce the older
release, check out `v0.3.0` explicitly. It resolves to
`824053b0d2a8c1775ed6b80d439d9fe5387ee129` and has its own nine-test
[release evidence and source kit](RELEASE-CLOSURE.md). The stable branch is
allowed to advance without changing that tag, ZIP, or older observations.

## Verify chat and reset

Run this from the checkout root after the portable build:

```bash
model="$(python3 tools/model_setup.py)" &&
  python3 tools/check_chat.py --bin-dir build --model "$model" --out chat-proof.json
```

Provide a new output filename on each run. The check independently verifies
the model digest, launches the public client, expects **Tokyo** followed by
**Japan**, and requires the first answer and the post-reset answer to match
byte for byte with the original prompt token count. A truncated response,
a wrong answer, or lost conversation history fails the check.

| Check | What passing establishes | What it does not establish |
| --- | --- | --- |
| Standard CTest (9 suites with Python 3.10+) | Engine fixtures, memory preflight, client protocol, release gate, and checkpoint setup behavior without model weights | Real model generation |
| CTest with `CACHEPERCH_TEST_MODEL` (10 suites) | The exact model passes the C loader check and produces a completed answer containing Tokyo at 2 threads, 1,024 context tokens, and a 96-token cap. A separate 256-token CLI probe verifies recovery after a rejected turn and compares default prompt growth with `--keep-turns 1`. | Broad model accuracy, every GCC/CPU, a memory ceiling, or a latency improvement |
| Standalone chat check | Actual CLI follow-up and reset behavior under this specific prompt sequence | Network isolation unless you disable networking independently |
| Manual Linux CI checkpoint job | Adds tests with the real checkpoint to both builds and runs chat in a 1 GiB container with networking disabled | A Windows test, universal 1 GiB support, or real MoE/disk-prefetch results |

Routine GitHub CI does not download the model. In the same workflow,
`checkpoint=true` runs the downloader and real chat; `portable_benchmark=true`
is only for a separate speed experiment. The historical [hosted evidence](GITHUB-CPU-VALIDATION.md)
reports 550/580 MiB whole-container peaks on two specific Linux hosts;
the Windows results used a specific [MinGW GCC 13.2/i7-1165G7 setup](RESULTS.md).
Do not mix those memory measurements or treat them as guaranteed minimum RAM.

## Publication audit evidence

[Linux checkpoint run 47611380927](https://github.com/PCTEJA/CachePerch/actions/runs/47611380927)
tested source commit `c17f1d165026693db37085cef48ed14ed237c7e2`. The portable
and host-tuned builds passed all 10 suites. Both completed offline chat and
reset in separate 1 GiB containers with zero OOM kills. Observed whole-container
peaks were 576,614,400 bytes (portable) and 607,846,400 bytes (host-tuned).
See the [checked transcript and summary](../evidence/qwen3-cpu-47611380927/summary.json).
These are observations under the recorded settings, not minimum-RAM guarantees.
No new timing benchmark or Windows validation was performed in this audit.

## If a step does not pass

- Model missing or invalid: run the verifier with `--fetch` or explicitly
  point `--path` to the pinned file. A corrupt existing file is not replaced;
  move it aside yourself if you want a new download. A failed fetch never
  installs an unverified GGUF.
- CMake cannot find OpenMP or Threads: check that GCC/MinGW and their OpenMP
  and pthread runtimes are present and CMake uses the expected compiler.
  A plain MSVC build or ARM target is outside the evidence above.
- Linux startup fails or the memory probe says insufficient: use the portable
  build, start with context 1,024 and two threads, and recheck the capacity
  estimate. It is an estimate, not a reservation.
- Unexpected timing: record the checkpoint hash, branch SHA, host, context,
  output cap and compiler. The [comparison](LINUX-LLAMA-COMPARISON.md) uses
  matched requests but different transports; it is not a blanket ranking.

No Headroom dependency, Qwen4 inference, routed MoE, or SSD prefetch is
needed or claimed for this branch. See the separate Qwen4 branch for research.
