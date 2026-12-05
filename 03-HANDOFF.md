# CachePerch handoff for the next model

**Resume at step 3 of [02-STEPS.md](02-STEPS.md).** The missing result is an offline CPU reply from the trained Qwen3-0.6B Q4_0 checkpoint. The native engine, Python client, capacity probe, audit and fixture measurements already exist. Use the provided Colibri and DeepSeek Harness source revisions. The user explicitly removed TinyColibri from scope.

## Last verified checkpoint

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
| Model acquisition | The pinned trained GGUF was identified, but its bytes were unavailable to the build workspace. | Trained-checkpoint smoke, answer quality and trained-model A/B remain open. Source ZIPs and the generated fixture serve different purposes. |
| “Connection interrupted, waiting for the complete answer” | This was a user-visible response-delivery message. The available history records an interrupted turn during handoff preparation. The clean-build and runtime checks had already finished. The architecture and steps files were on disk when the task resumed. There is no browser or service transport trace identifying the cause of the banner. | Work resumed from the files on disk. A DNS failure is confirmed for the earlier ZIP transfer only. There is no evidence tying it to the chat banner or showing loss of a completed benchmark run. |

## Working locations

- Original repository: `C:\Users\pctej\Documents\Codex\2026-12-04\new-chat-3\work\cacheperch`
- Original extracted archives: `work\inputs\colibri-main\colibri-main` and `work\inputs\deepseek-harness-master\deepseek-harness-master`, relative to the workspace one level above `work`.
- Original generated fixture: `work\fixture\tiny.gguf`. Its SHA-256 is `28013a90800b4cbb45c489052aac3002b2e7a4b4780addd9dd0c4f385a369f30`. A new machine can generate it from source.
- For another machine, use the supplied release ZIP, including the Git bundle, and follow the restoration section in [02-STEPS.md](02-STEPS.md).

## First assignment for the next model

1. Open [01-ARCHITECTURE.md](01-ARCHITECTURE.md), inspect the active Git branch and check for any newer user changes. Preserve them.
2. Locate the pinned Qwen3-0.6B Q4_0 file, verify its SHA-256 and run the opt-in model test. Check that an actual answer and a multi-turn follow-up complete. Record the machine, available RAM, model hash and native binary hash.
3. Run the paired trained-model benchmarks in step 4. Keep raw records in a new directory. Keep the stock/OpenMP comparison on the same executable. Preserve the existing fixture measurements.
4. Apply the preregistered threshold and update the results. Keep stock if any release condition fails. Linux hardware, constrained MoE disk performance, OS-cache-cold load and comparison against llama.cpp remain unverified. The project has no public push or external deployment.

The durable continuation point is the tested CPU implementation plus its source and evidence. The next engineering decision depends on trained-model results.
