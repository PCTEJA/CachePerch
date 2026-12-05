# CachePerch CPU release decision

## Experiment registered before running the comparison

The primary outcome is request-to-DONE elapsed time on the short, held-out, resident Qwen3-0.6B Q4_0 workload, two threads, one slot. Compare the identical Colibri executable with its normal OpenMP wait policy and with OMP_WAIT_POLICY=PASSIVE. Waiting workers can yield CPU time on a heavily occupied laptop. Waking them for the many short parallel regions in decode could instead slow the reply. This is a native scheduling experiment. The model, compiled code and generation settings are common to both sides.

Require a 10% decrease in median full reply time, equivalent greedy output and no greater engine peak working set beyond a preregistered 5% measurement allowance. No other resident condition may regress more than 5% in median reply time. Report 1, 2 and 4 threads where feasible, five paired blocks per profile after warm-up, reversing order on alternate blocks. Compare short questions, a longer prompt and a follow-up that includes the previous answer. Keep startup and direct stream measurements separate. The fixture is a correctness and instrumentation control. Its timings cannot promote a policy. A missing checkpoint, unstable timings or missing correctness evidence retain stock behavior.

## Integration decisions

| Choice | User benefit | Cost and failure modes | Decision |
|---|---|---|---|
| Stock Colibri CPU engine | Offline inference, native tokenizer, checkpoint validation, streamed responses and reuse of prior prompt tokens | Checkpoint, working memory and a compatible engine are required | Keep the original math, routing, sampler and native entry point |
| CachePerch CLI and memory preflight | One command to ask a question, a clear fit estimate, and local benchmark evidence | The optional client does framing and UTF-8 decoding. Report its wall time separately from engine counters | Build the client around the existing local protocol |
| DeepSeek model-provider boundary and explicit stream completion | A truncated reply must surface as a failure, even after text has appeared | A full Cordis profile adds a Node runtime, package graph, and lifecycle services. Measure client overhead using the same stream directly | Reimplement only request identity and terminal completion in the optional client |
| DeepSeek tool registry, command tools, retries and persistent sessions | Support autonomous agent workflows outside the one-user chat workload | Schema tokens, dispatch, persistence, cancellation and permission handling | Omit from this release |

The native fit probe accepts explicit weights, KV, scratch, gateway and reserve estimates in MiB. It takes the tighter of host availability and known process or group ceilings. A known shortage still rules out a launch when another limit is hidden. A fit result is an estimate at the time of the probe. Unmeasured components, other processes and file-backed working sets can change actual demand.

The native engine uses its existing CPU dense path. The optional client sets one slot, preserves the user-specified prompt template for its documented model, and leaves tools and telemetry out of the request. The MoE prefetch implementation remains upstream. A dense run cannot justify an expert eviction or prefetch change.
