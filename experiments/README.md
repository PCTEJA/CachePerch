# Qwen4 + Headroom on CPU (experimental)

**Status: integration prototype.** Alibaba released
[Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) on December 4,
2026. This is a routed 35B model with roughly 3B active parameters, not a
0.6B replacement and not a native Colibri loading target. The [pinned GGML
Q4_K_M checkpoint](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/tree/06c1bf24df22f0045948928730f4ac8169a81f30)
has three files totaling **32,897,838,496 bytes (30.64 GiB)**. llama.cpp
supports lazy reads for the large embedding tensor; neither sparse routing
nor lazy reads prove that Qwen4 fits or is fast on a low-memory CPU.

The stable path stays **Colibri + Qwen3-0.6B Q4_0** over pipes. The opt-in
path uses the model-native chat template in **llama.cpp** and checks for an
explicit stream completion marker, extending the existing
[DeepSeek Harness-inspired lifecycle](../01-ARCHITECTURE.md).
[Headroom Labs' SmartCrusher](https://github.com/headroomlabs-ai/headroom/tree/v0.45.0)
is an optional pre-inference step selected with `--compress headroom`.
It does not modify model weights, expert routing, or the KV cache.

## Prepare once with network access

1. Obtain the [b13023 Linux x86-64 CPU archive](https://github.com/ggml-org/llama.cpp/releases/tag/b13023)
   named `llama-b13023-bin-ubuntu-x64.tar.gz`. Its published SHA-256 is
   `f5bdd1bd1d7eec4619564063e03dbfb6ed454bc504bd6f93d1ba49d69504c648`.
   Extract the archive as a directory and keep its shared libraries next
   to `llama-server`. The launcher checks build 13023 and commit 7258196bf.
2. Download only the three Q4_K_M shards linked above to the same local SSD
   directory. Leave all names unchanged. Allow free space beyond the shard
   total for runtime and any download staging. Verify before inference:

   ```sh
   python experiments/qwen4_cpu.py --model-dir /data/qwen4 --verify
   ```

   Normal launch checks presence and size. `--stats` also verifies hashes
   before starting the server, outside the timed run.
3. Only if you want compression, install `headroom-ai==0.45.0` in a separate
   Python >=3.11 virtual environment before going offline. No ML extra is used.
   The uncompressed launcher needs only Python's standard library.
   Use an isolated VM or network namespace with **loopback up and no external
   routes** when independently verifying offline behavior.

## Run locally

```sh
python experiments/qwen4_cpu.py --model-dir /data/qwen4 \
  --llama-server /opt/llama-b13023/llama-server \
  --threads 2 --ctx 2048 --max-tokens 64 --stats \
  --question 'Explain why active parameters differ from stored parameters.'
```

This launches a temporary authenticated server bound only to
`127.0.0.1`. No remote URLs, cloud APIs, built-in agents, external tools,
Web UI, vision projector or automatic model downloads are used. GPU
offload is disabled; the server retains its upstream automatic lazy mode.
This path is text-only and does not add a new expert prefetch algorithm.

For explicit external data, add `--attachment records.json --compress headroom`.
Pass a UTF-8 JSON array of flat objects. The original question is never
compressed. The compressor groups whole records into byte-bounded arrays and
uses strict-lossless Headroom table mode, with feedback recording disabled.
CachePerch independently checks every field of every row in order for the
supported flat string, integer and boolean table formats. Unsupported formats,
invalid or oversized individual chunks, failures, marker output and
non-saving transformations fall back to original records. Tagged JSON blocks escape embedded delimiter text. The original
attachment file is never modified. Lossless records do **not** guarantee
equivalent model answers. Arbitrary prose, code, chat history and system
prompts are deliberately not transformed.

## Exact lookup and resident batches

For a known record ID and field, use exact lookup instead of asking an LLM:

    python experiments/lookup.py evidence/qwen4-iteration/records.json \
      --key facility_identifier --id-json '"F-03"' --field scheduled_status --type string

It returns the typed original value and zero-based row number without loading
weights. Missing, ambiguous, malformed and wrong-type inputs return a
structured error and a nonzero exit. It does not interpret natural language.

For independent generative questions, replace `--question` with
`--questions prompts.jsonl` (each line is `{"id":"one","question":"..." }`).
The server is started once, the attachment prepared once, and each question
gets a fresh context with prompt caching disabled. Output is one JSON object
per ID. A context overflow is isolated to that question; a broken worker
marks remaining requests unrun.

For two or more questions about the **same fixed attachment**, add
`--reuse-prefix --compress off`. This places the attachment before each
question and lets the local server reuse the attention state for unchanged
leading tokens instead of recomputing them. It is opt-in, uses one slot,
does not enable the auxiliary host cache or disk snapshots, and ends when
the batch worker exits. It does not share state across attachments or
independent batches. Per-question metrics include cached and freshly
evaluated token counts. Leave it off for unrelated questions or if it
changes answer quality. See the [three-arm prefix benchmark](../evidence/prefix-reuse/README.md).

[Architecture and promotion gates](PLAN.md) ·
[Reproducible paired quality and latency checks](../evidence/qwen4-iteration/README.md).

## Measure before promoting it

- Run matched `--compress off` and `--compress headroom` trials with the
  same checkpoint, attachment, prompt, CPU threads, context, output cap,
  and SSD cache state. Repeat in both orders. Collect prompt tokens,
  compressor time, request TTFT, combined preparation + TTFT, decode rate,
  peak memory and SSD read bytes. Server load time and the stop reason are reported separately. Stats mode
  buffers output so terminal rendering does not enter the timed request.
- Check exact answers and cited record IDs, including records near chunk
  boundaries. Test cold and warm separately, report median and p95, and
  include retrieval accuracy, regressions and jobs that do not fit. For a
  genuinely cold run, verify with `--verify` first, establish the cold
  cache state on a dedicated test host, then use `--stats` with
  `--preverified-cold-trial` so hashing does not warm the model files again.
- Compare Qwen4 against the same Qwen4 baseline before comparing against
  the smaller Qwen3. Compression targets prompt processing; it cannot
  remove the weight-storage or decode-compute cost of a 35B model.

The development host had approximately 9.7 GiB RAM and less free disk
than these shards require. The first Qwen4 shard was hash-verified and
identified as `qwen4exp`; the full checkpoint was **not** loaded. See
[evidence](../evidence/qwen4-headroom/README.md) for the separate Qwen3 transport
and compression checks. No Qwen4 latency or RAM results are claimed.
