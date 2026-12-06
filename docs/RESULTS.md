# CPU results and release decision

## Grouped projections and indexed BPE

On the Intel Core i7-1165G7 Windows host, the two-thread short-request median was 0.7401 s stock and 0.7250 s grouped. All 45 response pairs matched. The primary reduction was 2.04% against a 10% requirement. One-thread follow-ups took 13.90% longer. Both Windows builds matched stock greedy IDs and logits at 1, 2 and 4 threads. Keep grouped projections opt-in. [Decision and all nine workload cells](../evidence/resident-v2/decision.json) · [Trained-model runs](../evidence/resident-v2/runs.jsonl)

On a 4,096-byte repeated-character input, whole-process tokenizer medians were 0.6773 s for the legacy scan and 0.0841 s for the heap. All 54 native tokenizer runs matched across nine inputs. The scope includes model tokenizer loading and excludes text generation. [Tokenizer observations](../evidence/resident-v2/tokenizer.json) · [Runtime coverage and open measurements](../evidence/resident-v2/coverage.json)

## Earlier scheduling experiment

**Keep the stock OpenMP wait policy.** At two threads the median short request took 0.708 s with stock and 0.908 s with passive waiting (+28.2%). The primary requirement was a reduction of at least 10%.

## Trained Qwen3-0.6B Q4_0 on Windows

The experiment used the pinned 382,156,480-byte GGUF on an Intel Core i7-1165G7. Both policies used the same GCC 13.2 host-tuned executable as the fixture benchmark. The worker ran offline, with one slot, greedy sampling, a 1,024-token context and a 16-token output cap. Stock ran first in blocks 1, 3 and 5, and passive ran first in blocks 2 and 4. All 90 measured requests completed. Each group below has five observations.

| Release criterion | Observed | Result |
|---|---|---|
| Two-thread short median decreases by at least 10% | +28.2% | Fail |
| Other resident medians increase by at most 5% | Largest change +28.4%, 2 threads, long | Fail |
| Engine peak working set increases by at most 5% | Largest change +0.21% | Pass |
| Equivalent greedy output and maximum absolute logit difference ≤ 1e-5 | 45/45 matching reply digests. Eight greedy IDs and 1,215,488 float logits per policy at each thread count. Largest absolute difference 0 | Pass |

Memory compares the largest observed engine working set in each group. Reply times run from SUBMIT to the matching DONE. First text is the first decoded nonempty chunk and can include a thinking marker. Chunk-gap p95 pools the intervals between native DATA frames. With five requests, nearest-rank p95 equals the observed maximum for first text and reply time.

| Threads | Prompt | Policy | First text p50 / p95 (s) | Reply p50 / p95 (s) | Gap p95 (ms) | Native rate p50 (tok/s) | Engine peak max (MiB) |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | short | stock | 0.243 / 0.301 | 0.857 / 1.105 | 56.5 | 26.32 | 528.9 |
| 1 | short | passive | 0.261 / 0.362 | 0.876 / 0.950 | 57.5 | 26.79 | 528.9 |
| 1 | long | stock | 3.458 / 3.862 | 4.960 / 5.325 | 115.3 | 10.65 | 541.2 |
| 1 | long | passive | 3.424 / 4.873 | 4.793 / 6.506 | 114.2 | 10.78 | 541.2 |
| 1 | followup | stock | 1.233 / 1.417 | 3.039 / 3.363 | 136.4 | 8.90 | 542.8 |
| 1 | followup | passive | 1.309 / 1.543 | 3.024 / 5.234 | 358.5 | 9.33 | 543.9 |
| 2 | short | stock | 0.224 / 0.260 | 0.708 / 0.871 | 43.0 | 32.62 | 528.9 |
| 2 | short | passive | 0.235 / 0.315 | 0.908 / 0.987 | 57.2 | 24.69 | 528.9 |
| 2 | long | stock | 2.335 / 3.447 | 3.808 / 4.937 | 114.3 | 10.81 | 541.0 |
| 2 | long | passive | 3.464 / 4.772 | 4.890 / 6.172 | 107.0 | 11.22 | 540.9 |
| 2 | followup | stock | 1.172 / 1.207 | 2.733 / 2.878 | 150.6 | 10.21 | 544.0 |
| 2 | followup | passive | 1.147 / 1.232 | 2.644 / 2.947 | 170.4 | 10.48 | 544.0 |
| 4 | short | stock | 0.211 / 0.252 | 0.707 / 0.783 | 37.1 | 32.23 | 529.0 |
| 4 | short | passive | 0.211 / 0.258 | 0.713 / 0.819 | 42.0 | 31.89 | 529.0 |
| 4 | long | stock | 1.941 / 2.852 | 3.322 / 4.269 | 105.6 | 10.87 | 541.0 |
| 4 | long | passive | 1.689 / 3.095 | 3.208 / 4.527 | 109.3 | 10.66 | 540.9 |
| 4 | followup | stock | 1.003 / 1.029 | 2.547 / 2.625 | 149.6 | 10.36 | 544.0 |
| 4 | followup | passive | 1.014 / 1.021 | 2.527 / 2.585 | 152.1 | 10.34 | 543.0 |

The longest measured request took 6.506 s (1 threads, passive, long). 90 of 90 benchmark replies reached the 16-token cap. These timings describe bounded generation. The separate conversation below evaluated answer completion.

[Raw observations](../evidence/qwen3-06b-q4_0-run1/runs.jsonl) · [Group statistics](../evidence/qwen3-06b-q4_0-run1/summary.json) · [Release arithmetic](../evidence/qwen3-06b-q4_0-run1/release-decision.json) · [Direct oracle](../evidence/qwen3-06b-q4_0-run1/oracle.json) · [Build and model identity](../evidence/qwen3-06b-q4_0-run1/manifest.json)

### Startup, native counters and client cost

Across five two-thread stock launches, process creation to READY had median 0.440 s and p95 0.630 s. The OS page cache was uncontrolled. On separate short and long one-shot launches the complete native process took 1.500 and 2.553 s. The native prefill counters recorded 18 tokens across 272 ms of timed phases for short and 105 tokens across 1506 ms for long.

The already-running Python pipe caller and fresh CLI each started a new native engine. Their median end-to-end wall times were 1.311 s and 1.564 s over five paired blocks, with identical output digests. The CLI measurement includes interpreter startup, argument parsing, printing and shutdown. [Direct counters](../evidence/qwen3-06b-q4_0-run1/direct-profile.json) · [Client pairs](../evidence/qwen3-06b-q4_0-run1/client-profile.json)

Before the portable checkpoint test, Windows reported 15.77 GiB physical RAM and 2.42 GiB available for an estimated 1.25 GiB budget. The probe returned uncertain because visibility into job limits was incomplete. No controlled memory limit was imposed by this experiment. Peak working sets above cover the native engine. [Preflight](../evidence/qwen3-06b-q4_0-run1/preflight.json)

### Trained-model conversation

The portable CTest verified the exact model digest, GGUF header, 310 tensors, tokenizer and a native text return. Its 64-token color response and the initial 96-token plain Japan question ended during generation. The separate terse chat reached model EOS on all three turns. It named Tokyo, identified Japan on the follow-up and returned the original text and token count after reset (25, 60, 25 prompt tokens). The follow-up text included an unmatched opening thinking marker. The raw transcript preserves it.

With a 512-token allowance and ordinary prompts, the first answer reached EOS after 168 tokens and ended with “The capital of Japan is **Tokyo**.” The follow-up reached EOS after 112 tokens and identified Japan. It also left its thinking marker open. Consumers that hide text inside those markers could hide the follow-up answer.

[Portable checkpoint CTest](../evidence/qwen3-06b-q4_0-run1/checkpoint-ctest.log) · [Terse conversation, reset and binary hashes](../evidence/qwen3-06b-q4_0-run1/smoke.json) · [Plain two-turn chat with 512-token cap](../evidence/qwen3-06b-q4_0-run1/plain-chat.json)

## Resident fixture latency

Each cell is median milliseconds from sending a rendered prompt to the native worker's DONE frame. Each pair used five repetitions per condition, alternating policy order after process startup and warm-up. All 90 requests succeeded and output digests matched within each workload and thread profile.

| CPU threads | Workload | Stock, ms | Passive, ms | Change |
|---:|---|---:|---:|---:|
| 1 | Short | 26.68 | 24.77 | −7.1% |
| 1 | Long | 188.85 | 191.97 | +1.7% |
| 1 | Follow-up | 57.22 | 59.06 | +3.2% |
| 2 | Short | 25.30 | 21.03 | −16.9% |
| 2 | Long | 140.48 | 134.87 | −4.0% |
| 2 | Follow-up | 48.96 | 57.20 | +16.8% |
| 4 | Short | 23.07 | 24.45 | +6.0% |
| 4 | Long | 125.43 | 121.06 | −3.5% |
| 4 | Follow-up | 58.62 | 57.12 | −2.6% |

On two-thread stock short requests, median first visible text arrived at 15.63 ms, p95 at 18.30 ms, p95 inter-chunk gap was 3.12 ms, median engine-reported decode rate was 422.61 tokens/s, and median engine peak working set was 11.14 MiB. In the one-thread stock short condition, p95 first text reached 1,147 ms. With five samples the nearest-rank p95 is the maximum. The raw data retains that outlier. [Summary with spreads and all conditions](../evidence/fixture/summary.json) · [Raw request records](../evidence/fixture/runs.jsonl)

## What each timing includes

| Observation | Measurement |
|---|---|
| Startup | Two-thread median stock process launch to READY was 39.33 ms. OS page-cache state was uncontrolled. |
| Prefill | Direct stock profiling counted 101 prefill tokens across 36 ms of timed native phases for the short prompt and 523 across 117 ms for the long prompt. These sums omit work outside the named counters. |
| Direct process | Separate one-shot native launches took 138 and 205 ms for short and long prompts respectively. Each measurement includes process launch, model initialization and generation. |
| Client cost | A separate five-pair experiment started a fresh native worker under both conditions. Median wall time was 96.49 ms from an already-running Python pipe caller and 437.90 ms through a fresh Python CLI process. The latter includes interpreter startup, argument parsing, terminal output and shutdown. |
| Memory | Peak working set covers the engine only. A live Windows probe recorded 16,936,132,608 bytes OS-visible total and 4,113,551,360 bytes available. It returned uncertain because all job limits could not be established. The 16 GiB total and 1 GiB available shortage case was a controlled test of the production logic. |

[Environment and hashes](../evidence/fixture/manifest.json) · [Native phase counters](../evidence/fixture/direct-profile.json) · [Client observations](../evidence/fixture/client-profile.json) · [Clean checkout and live probe](../evidence/fixture/clean-build.json)

## Reproduction

Start with step 2 in [the runbook](../02-STEPS.md) to generate the fixture. Build a separate `-DCACHEPERCH_NATIVE=ON` Release target for the host-tuned benchmark executable. Run the four step 4 commands against that binary and the generated fixture, using `--kind fixture` and a new output directory. The clean release ZIP carries the independently validated portable build. The two builds have separate hashes.

The first Windows static link failed to resolve libgomp's dynamic-loader symbols. The static CMake configuration now resolves MinGW's libdl archive and links the thread runtime after libgomp. The clean build passed five default CTest suites. The generated fixture also passed eight upstream converter tests, including a residual check against an F32 reference. [Native correctness](../evidence/fixture/native-correctness.json) · [Portable correctness](../evidence/fixture/portable-correctness.json)
