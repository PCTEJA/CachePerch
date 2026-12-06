# Quality and latency evidence

See the [design and promotion gates](../../experiments/PLAN.md).

## Exact lookup

```sh
python experiments/lookup.py evidence/qwen4-iteration/records.json \
  --key facility_identifier --id-json '"F-03"' --field scheduled_status --type string
```

This returns `{"mode":"exact_lookup","status":"ok","row":3,"value":"closed"}`.
It reads the original data, so it needs no Qwen checkpoint or context
compression. Lookup abstains on ambiguous IDs, malformed data or a wrong
field type; its answer is not a model benchmark result.

## Resident-worker smoke

Run with the verified b13023 executable and the pinned dense Qwen3 checkpoint:

```sh
python evidence/qwen4-iteration/resident-smoke.py /path/to/llama-server \
  /path/to/Qwen3-0.6B-Q4_0.gguf > dense-resident.json
```

The [microtest](dense-resident.json) alternates two fresh processes with one
process for two independent simple prompts, three times. It tests startup
amortization including process teardown; it is not a token throughput or
storage-cache claim. The initial stricter run surfaced a non-stop finish
at the short output cap on the second prompt, which the harness refused to
score as correct. A separate [rejected fixture](dense-resident-rejected.json)
answered a yes/no question incorrectly in both modes. The final transport
smoke returned identical complete factual answers in all six trials, with
median batch wall time of 2.06 s for two starts versus 1.14 s for one
resident server. These are tiny dense smoke measurements, not Qwen4 results.

## Paired Headroom gate

```sh
python experiments/benchmark.py --server /path/to/llama-server \
  --dense-smoke-model /path/to/Qwen3-0.6B-Q4_0.gguf \
  --attachment evidence/qwen4-iteration/records.json \
  --suite evidence/qwen4-iteration/suite.json \
  --repeats 2 --ctx 2048 --cap 48 --out dense-paired.json
```

The [recorded report](dense-paired.json) is from a single resident Qwen3
CPU server and real Headroom 0.45.0. Identical settings, alternate mode order,
two cases per arm/pair and whole-batch preparation are used. Result: **0/4
gold answers per arm**. The lower measured latency is blocked by quality,
not promoted as a win. The actual answers and finish reasons are retained.
Reports require every case in every pair, exact typed values and citations,
and valid timings. Nested object field order does not affect the score.

On a capable host, replace `--dense-smoke-model PATH` with
`--model-dir /data/qwen4`. That uses the same harness and verifies all three
pinned hashes. It reports steady resident-worker trials; genuine cold
measurements require a dedicated host and the separate cold-trial procedure.
No full Qwen4 run was performed for these results.
