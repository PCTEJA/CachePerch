# Qwen4 CPU iteration: design and promotion gates

GPT-6.2 Astra reviewed the current implementation and proposed the three
ordered gates below. Qwen4 is the primary GitHub development line. The
released Colibri/Qwen3 CPU implementation is retained separately.

| Stage | Implementation | Evidence required |
| --- | --- | --- |
| 1. Exact structured queries | Bounded, strictly parsed JSON attachment → exact typed ID → one unambiguous field. Bypass inference only when the caller explicitly selects lookup. | Correct rare row and preserved long numbers. Reject malformed trailing data, duplicates, incompatible types, and missing values. |
| 2. Resident worker | One pinned CPU llama-server, one preparation per attachment/mode, independent JSONL questions, no implicit prompt cache. Separate startup from per-request TTFT. | Both questions correct and identical to independent starts; record actual starts and paired elapsed time. Surface errors and incomplete/capped streams. |
| 3. Quality-gated compression | Alternate raw/Headroom on the same pinned resident server with identical settings and independent questions. Require the generated typed answer and cited ID, not just fewer tokens. | All golds correct in both arms; a 5% median TTFT improvement only makes an optimization eligible for larger replication. Fail closed on any incorrect, missing, or truncated answer. |

## Separate quality lanes

- Exact lookup is deterministic structured processing. Its success never
  counts toward a Qwen4 or Qwen3 generation score.
- Generative prompts are not rewritten into lookup specifications. The
  verifier independently compares generated JSON to held-out gold values.
- Headroom can reduce prefill work, not resident weights or decode compute.
  Reusing a worker can eliminate redundant startup, not accelerate a
  single model token. Measure those effects separately.

## Full-model gate, pending

Run the same launcher and harness with all three pinned Qwen4 shards on a
host with suitable SSD capacity and RAM. Start with verified routing and
answer golds; then measure CPU-only memory limits, p95 latency, repeated
warm trials and separate cold-cache trials. Cache eviction or SSD telemetry
should only be performed on a dedicated test host. The automatic harness
reports process I/O and high-water RSS, not physical SSD reads or an
independently verified cold cache. Collect device read deltas and cgroup
memory/swap alongside it. Do not promote Headroom or speculative
expert/embedding prefetch unless correct answers hold and the gain
replicates within a predeclared memory and I/O budget.

## Repeated-context optimization

Astra recommended reusing only the attachment prefix within a single
isolated worker before attempting cross-batch caching or changing model
weights. Validate the current layout, then isolate cache effect using
byte-identical prompts with reuse off and on. Track the first request,
warm TTFT, evaluated input tokens, answer parity and a conflicting
attachment in a fresh batch. Cache evidence from a dense smoke model does
not validate Qwen4's hybrid model state.
