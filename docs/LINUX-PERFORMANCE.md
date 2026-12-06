# Linux CPU projection and tokenizer replication

Compared grouped versus stock projections independently for tuned and portable
Linux executables; neither arm enables heap BPE or changes OpenMP waiting.
Each completed matrix uses five alternating paired blocks per thread setting
(1, 2, 4), three workloads per block, the same Qwen3-0.6B Q4_0 checkpoint,
context 1,024, greedy output, and a 16-token cap. The registered threshold
is at least 10% lower two-thread short-turn latency and no more than 5%
regression in any other cell or in peak engine memory. The page cache was
not flushed, and shared-host timing is descriptive rather than a universal
CPU performance claim.

## Host-tuned result

All 90 observations completed and all 45 output pairs matched. The direct
oracle reproduced greedy IDs and zero maximum absolute logit difference at
1, 2 and 4 threads. The short two-thread median was 0.3619 s stock and
0.3645 s grouped (+0.72%); the long four-thread workload was +5.75%. Maximum
engine VmHWM was 603,197,440 bytes stock and 603,222,016 bytes grouped. The
registered gate returned `retain_stock`; do not make grouping the default.

## Portable correctness and timing

The Linux portable direct oracle matched greedy IDs and logits (maximum
absolute difference 0) for all three team sizes. For a durable separate timing
run, dispatch the CPU correctness workflow with both `checkpoint` and
`portable_benchmark` enabled. The portable job runs the full matrix against
its own stock arm and attaches all observations, both oracle arms and the
gate result. Do not infer a portable latency result from the tuned matrix. The
[verified hosted portable result](GITHUB-CPU-VALIDATION.md) is
`eligible_for_replication`, not a reason to change stock defaults.

## Tokenizer result

Tested the native heap against the stock tokenizer using all nine existing
cases and three real, public Colibri Markdown documents from the pinned
source. All 72 executions returned matching IDs, with content hashes and
token-ID hashes in the evidence. The synthetic 4,096-character single
pretoken went from 0.444 s to 0.053 s median (3 observations per arm).
For the three real documents (63–278 KB), effects were small and mixed:
approximately -3.4%, +4.2%, and +1.3%. Each timing includes process startup
and tokenizer loading. This reproduces the pathological-case improvement
but does not justify enabling heap BPE by default for chat.

```bash
python3 tools/check_tokenizer.py --engine build/qwen36 --model "$model" \
  --out tokenizer-docs.json --document upstream/colibri/README.md \
  --document upstream/colibri/docs/qwen36.md --document upstream/colibri/docs/ENVIRONMENT.md
```

## Routed MoE

The supplied Qwen3-0.6B checkpoint is dense. No licensed routed checkpoint,
actual expert dispatch, or constrained storage run was supplied. The
ownership/ring tests pass, but they are not storage measurements. This stage
is not applicable to the supplied asset; do not change the prefetch policy or
report a p95 disk-stall speedup.
