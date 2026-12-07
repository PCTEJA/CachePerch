# CachePerch: CPU-first local AI

I built **CachePerch** to make small AI models practical on ordinary CPU hardware. Its stable runtime integrates Colibri with a pinned 4-bit Qwen3-0.6B checkpoint for offline, multi-turn chat after setup. I added model checksum verification, a memory preflight check, and tests for conversation state and reset. Linux CI verified the pinned configuration with networking disabled and a **1 GiB container memory limit**; that result is specific to this checkpoint and test.

**What it’s useful for:** trying short local chat and text tasks without a GPU or cloud API, evaluating CPU inference under memory constraints, and exploring Python errors with the separate **Trace Inspector**. The inspector finds traceback frames, filters them to a project, and copies source locations. It processes input in the browser and does not run a model or edit code.

[Try the Trace Inspector](https://cacheperch-trace-inspector.netlify.app/#example-iterator) · [Hugging Face Space](https://huggingface.co/spaces/pcteja/cacheperch-trace-inspector)

## My Hugging Face model releases

- **[PocketRoute Tiny v2](https://huggingface.co/pcteja/PocketRoute-Tiny-v2):** I updated the weights of a distilled 4.4M-parameter BERT-Tiny classifier for local intent routing, including training examples for negation, quotations, and mixed requests.
- **[PocketRoute 135M](https://huggingface.co/pcteja/PocketRoute-135M):** I built and published a LoRA adapter on SmolLM2 for offline calendar, reminder, and task intent classification.
- **[InvoiceLine 135M](https://huggingface.co/pcteja/InvoiceLine-135M):** I fine-tuned a SmolLM2 adapter to propose invoice-column mappings and integrated it into a CPU-first OCR pipeline with deterministic checks and human review.
- **[Gemma 4 E2B CPU Optimized](https://huggingface.co/pcteja/Gemma-4-E2B-CPU-Optimized):** I built and benchmarked the low-memory CPU runtime profiles. This release mirrors an existing Unsloth quantization byte-for-byte; it is **not** a new Gemma fine-tune.

These model projects are separate releases under my Hugging Face profile. CachePerch itself integrates an existing Qwen checkpoint rather than claiming new Qwen weights.
