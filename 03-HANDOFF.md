# CachePerch handoff

This document records the earlier trained-checkpoint release. For the current kit, use [the agent handoff](CACHEPERCH-AGENT-HANDOFF.md).

**The December 5, 2026 release keeps stock.** The trained-checkpoint smoke, follow-up, reset, paired benchmark, oracle and profiles are complete on Windows. At two threads the median short request took 0.708 s with stock and 0.908 s with passive waiting (+28.2%).

| Item | Verified result | Evidence |
|---|---|---|
| Checkpoint | Qwen3-0.6B Q4_0, SHA-256 `b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd` | [Portable CTest](evidence/qwen3-06b-q4_0-run1/checkpoint-ctest.log) |
| Conversation | Tokyo, then Japan on a history-dependent follow-up. Reset reproduced the first answer. | [Transcript and metrics](evidence/qwen3-06b-q4_0-run1/smoke.json) · [Plain chat](evidence/qwen3-06b-q4_0-run1/plain-chat.json) |
| Measurement | 90/90 requests, five paired blocks at 1, 2 and 4 threads | [Manifest](evidence/qwen3-06b-q4_0-run1/manifest.json) · [Requests](evidence/qwen3-06b-q4_0-run1/runs.jsonl) |
| Correctness | 45/45 matching pairs. Maximum logit difference 0 | [Oracle](evidence/qwen3-06b-q4_0-run1/oracle.json) |
| Release gate | See all four criteria, their thresholds and numerical results | [Decision](evidence/qwen3-06b-q4_0-run1/release-decision.json) · [Results](docs/RESULTS.md) |

The current checkout is `C:\Users\pctej\Documents\ChatGPT\cacheperch\CachePerch`. The verified weights are in its sibling `models` folder. The release ZIP contains the portable executables, the separate host-tuned benchmark engine, complete source, evidence and Git history. It can be restored using [the runbook](02-STEPS.md).

## Prior fixture checkpoint

| Item | Verified state | Evidence |
|---|---|---|
| Repository | Local branch `cacheperch/cpu`. Colibri source import `d245d87`. Tested implementation commit `ab1548071ecfc0e4ee8236ea13d03cda0b1afc32`. Later handoff files and evidence accompany that implementation. | `git log --oneline`, [clean-build record](evidence/fixture/clean-build.json) |
| Source inputs | Colibri `2a89b1db88c2dac71d365c11385522da45e2e3b3` and DeepSeek Harness `841f76d3c51966375ebed9b25512ebce4ac02079`. Every one of the 27,178 source-archive paths is inventoried. Eight files are marked fully read. The ledger identifies partial reviews and unreviewed files. | [Upstream lock](docs/upstream-lock.json), [coverage](docs/audit-coverage.tsv), [call flows](docs/UPSTREAM-AUDIT.md) |
| Clean build | Windows x86-64, MinGW GCC 13.2, portable CPU target. All five CTest suites passed from a checkout restored from a Git bundle. | [Clean-build record](evidence/fixture/clean-build.json) |
| Runtime | A 56-tensor generated GGUF validated. A real native process streamed fixture output. Two turns followed by reset produced prompt counts of 29, 67 and 29 tokens. After reset the first answer digest matched again. A known shortage blocked launch. A truncated GGUF failed validation. | [Runtime and error checks](evidence/fixture/clean-build.json) |
| Correctness | At 1, 2 and 4 threads, greedy token IDs and the 2,048 float logits matched between stock and passive scheduling within each build. The sampler and prefetch ring passed upstream tests. | [Native oracle](evidence/fixture/native-correctness.json), [portable oracle](evidence/fixture/portable-correctness.json) |
| Timing | 90 of 90 fixture requests finished. Five repetitions per policy, workload and thread count. At two threads the passive policy reduced short requests from 25.30 to 21.03 ms and slowed follow-ups from 48.96 to 57.20 ms. Keep stock. | [Raw observations](evidence/fixture/runs.jsonl), [results](docs/RESULTS.md), [promotion rule](docs/DESIGN.md) |

## Where the interruption occurred

| Event | What can be established | Recovery or remaining effect |
|---|---|---|
| Initial source transfer | Both source ZIPs were visible, but the download host failed DNS resolution in the Windows build workspace. This happened before the local source import. | The user extracted both archives into `work\inputs`. The audit subsequently completed, and regenerating its ledger produced identical bytes. Source acquisition is complete. |
| Local Git clone | A later fresh-clone attempt reached Git for Windows' shell and failed creating an MSYS named object with status `0xC0000022`. | The local bundle unpacked with `git bundle unbundle`. Checkout, compilation, CTest and fixture chat subsequently succeeded. The recovery commands are in step 1. |
| Model acquisition | The pinned trained GGUF was identified, but its bytes were unavailable to the build workspace. | Resolved on December 5. The user downloaded the pinned file, and its local SHA-256 matched before inference. |
| “Connection interrupted, waiting for the complete answer” | This was a user-visible response-delivery message. The available history records an interrupted turn during handoff preparation. The clean-build and runtime checks had already finished. The architecture and steps files were on disk when the task resumed. There is no browser or service transport trace identifying the cause of the banner. | Work resumed from the files on disk. A DNS failure is confirmed for the earlier ZIP transfer only. There is no evidence tying it to the chat banner or showing loss of a completed benchmark run. |

## Working locations

- Original repository: `C:\Users\pctej\Documents\Codex\2026-12-04\new-chat-3\work\cacheperch`
- Original extracted archives: `work\inputs\colibri-main\colibri-main` and `work\inputs\deepseek-harness-master\deepseek-harness-master`, relative to the workspace one level above `work`.
- Original generated fixture: `work\fixture\tiny.gguf`. Its SHA-256 is `28013a90800b4cbb45c489052aac3002b2e7a4b4780addd9dd0c4f385a369f30`. A new machine can generate it from source.
- For another machine, use the supplied release ZIP, including the Git bundle, and follow the restoration section in [02-STEPS.md](02-STEPS.md).

## Remaining measurements

The Windows results cover one laptop, one dense checkpoint and capped performance workloads. Linux execution, a controlled low-memory routed-model disk workload, OS-cache-cold loading and a matched llama.cpp comparison remain open. For replication, select a fresh evidence directory in step 4 and retain the existing fixture and trained records. The project remains local.
