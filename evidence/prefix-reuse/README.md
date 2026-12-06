# Same-attachment prefix reuse

Astra recommended targeting repeated prefill rather than training weights or
keeping a shared process alive between unrelated batches. CachePerch keeps
a single authenticated loopback worker and one fixed, uncompressed attachment.
It stores no cross-batch cache. The upstream RAM prompt-cache pool and KV-shift
cache reuse are disabled; the opt-in path reuses the active slot's prefix only.

## Reproduce on the pinned dense Qwen3 proxy

```sh
python experiments/prefix_benchmark.py \
  --server /path/to/llama-server \
  --dense-smoke-model /path/to/Qwen3-0.6B-Q4_0.gguf \
  --repeats 2 --lines 20 --out dense-report.json
```

This uses three fresh-worker arms: current question-first layout without
caching, attachment-first without caching, and byte-identical attachment-first
with caching. It rotates arm order, reverses question order, and changes the
canary value in fresh batches. It includes a small Python result question,
a math question and lookup of the supplied canary. This is a transport and
prefill smoke test, not a coding-capability benchmark.

The report records exact prompt hashes, completion status, individual
answers, cache hits and freshly evaluated tokens, first/warm TTFT, total
request wall time for the batch, startup time, and process peak RSS where
available. Answers must be correct in all three arms; same-layout outputs
must match byte-for-byte. A fresh worker must show no hit on the first
request. Warm requests must show positive hits and at least half the
baseline tokens saved, with repeatable lower batch elapsed time against
both the layout-only control and the current default. The strict format
gate separately rejects prose where a bare integer was requested. Dense
results never qualify the Qwen4 build for promotion.

Use `--model-dir /data/qwen4` for the same test with the pinned Qwen4 shards
on an adequately provisioned SSD host. Validate realistic tasks as well
before using it broadly. No Qwen4 speed, memory or cache behavior is claimed
from the dense result.

## Observed dense result

The [recorded run](dense-report.json) had two repeats, two attachment values,
and three fresh-worker arms (36 requests). The report was rescored after
Astra's follow-up review to add a default-layout timing comparison and a
strict output-format check; the captured answers and timings are unchanged.

| Dense Qwen3, three questions | Current default | Same layout, cache off | Same layout, cache on |
| --- | ---: | ---: | ---: |
| Batch request wall time, median | 6.87 s | 7.61 s | 3.45 s |
| First-response TTFT, median | 2.25 s | 2.31 s | 2.11 s |
| Warm response TTFT, median | 2.10 s | 2.16 s | 0.25 s |
| Freshly evaluated tokens, warm median | 414.5 | 416.5 | 28.5 |

The cache-on worker reused a median of **388 tokens** on warm requests.
Cold worker requests reported zero hits, both attachment values were
returned correctly, and cache-on/off answers matched byte-for-byte with
identical prompt layout. Both prefix arms got all 12 basic facts correct;
the default arm missed the Python question twice. The strict quality gate
still **failed**: the model used prose or a worked expression where only
an integer was requested. This demonstrates real prefill savings for the
fixture, not readiness to enable the setting by default or evidence of
full Qwen4 performance.
