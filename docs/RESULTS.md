# CPU results and release decision

**Keep Colibri's stock OpenMP wait policy.** The two-thread short fixture request improved under passive waiting, while the two-thread follow-up regressed. The trained-checkpoint comparison is still open.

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

The trained Qwen checkpoint was unavailable on this host. No trained-model quality, production speedup, routed I/O result or cross-engine comparison has been established. The next measurement and the conditions for changing the default are in [the execution steps](../02-STEPS.md).
