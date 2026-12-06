# Native algorithms and research decisions

## Grouped resident projections

In each attention layer, query, key and value projections consume the same normalized activation. The gate and up projections of the shared feed-forward layer also share an input. On the stock path each matrix constructs a quantized activation and launches its own OpenMP work. In the candidate, `cp_project` validates a group, quantizes the activation once, and gives a flat range of independent 16-column jobs to one OpenMP team. Prefix boundaries map a job to a matrix and a local output column. Each job writes disjoint columns of every activation row. The function releases the activation after the implicit barrier.

For input width I, batch S and output widths Oₖ, matrix work is still proportional to S × I × ΣOₖ. The proposal saves activation preprocessing passes and parallel-region entries. A static partition can underuse unequal cores and can give up a faster upstream prefill schedule. The benchmark measures that tradeoff. Temporary activation storage is O(SI), scoped to the group. Packed weights stay resident in their existing representation.

| Condition | Selected path |
|---|---|
| Native Q4_0 R16, width divisible by 16 and input divisible by 32 | Existing R16 microkernel and reduction order, one group of 16 outputs per job |
| Single-row plain Q4_0 on the portable x86-64 SSE2 target | Load 16 packed bytes. Extract low and high signed nibbles by subtracting 8. Widen both weights and activations to 16 bits. Pairwise multiply-add into 32-bit lanes. Reduce each 16-element half separately and apply the original float scale expression |
| Single-row plain Q4_0 on a build with the existing optimized row kernel | Upstream row kernel with the shared activation |
| Plain multi-row, incompatible dimensions or formats, scaled or rotated weights, device handles, deferred weights, exact mode, allocation failure, or switch off | Caller runs its original dispatch for the complete group. Eligibility and workspace allocation precede output writes |

Q4_0 packs 32 weights into 18 bytes, including the two-byte scale. The largest magnitude product here is 8 × 128. Each 16-element half fits comfortably in int32. Keeping the two half-scale operations matters to rounding. The complete-model oracle additionally checks layout, activation conversion, argument wiring and multi-thread dispatch. Review the original importer and the stock call sites before extending eligibility. Runtime helper, integration and focused tests are in `upstream/colibri/c/cacheperch_projection.h`, `upstream/colibri/c/qwen36.c` and `tests/projections.c`.

The ggml reference and x86 implementations provide a cross-check on packed integer dot products. CachePerch keeps Colibri's activation quantization and float reduction contract so the stock implementation remains the numerical reference. [ggml reference](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cpu/quants.c) · [x86 implementation](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cpu/arch/x86/quants.c)

## Indexed-heap BPE

The legacy tokenizer repeatedly scans adjacent pairs, chooses the lowest merge rank, breaks ties at the leftmost position and shifts the remaining array. CachePerch keeps the existing pretokenizer, byte alphabet, special-token handling and vocabulary lookups. With the option enabled, pieces at least 32 input bytes long go through an indexed binary min-heap. Short pieces retain the legacy path.

Each original byte has a stable node index, encoded byte span, previous and next links, and heap position. The ordering key is (merge rank, original left position). A merge removes the selected edge and its two neighbors, joins contiguous spans, then offers at most two edges. Every live, mergeable edge occurs exactly once. The result iterates the final linked list in order. Missing final vocabulary entries take the upstream fallback ID. The whole-piece vocabulary shortcut still runs first where the checkpoint enables it.

For n byte symbols there are at most n−1 merges and O(n log n) heap operations, plus string lookup costs. Candidate keys longer than the longest installed merge are skipped. With maximum key length L, key construction and hashing cost O(nL) under ordinary hash-table behavior. The encoded bytes, node array and heap use O(n) storage. Allocation failure leaves the output untouched and selects the legacy implementation. The model lookup tables remain read-only during requests. The whole-piece byte concatenation also uses a moving write pointer.

The standalone C differential test stresses ties, adjacent invalidation, repeated symbols and pseudo-random merge priorities. The model-backed test uses the real native tokenizer in two processes and compares every emitted ID for each case. For further tuning, keep the native differential checks and add workload-specific prompts before changing the threshold. [Hugging Face tokenizer implementation, version 0.23.2](https://docs.rs/crate/tokenizers/0.23.2/source/src/models/bpe/word.rs)

## Current research at every stage

1. Resolve each upstream branch to a full SHA using `git ls-remote <url> HEAD`. Record the date, SHA, tool/compiler versions, file permalink, license and the concrete change relevant to the stage. Preserve the two existing audit pins. Check the intervening diff for checkpoint loading, tokenization, kernels, cache ownership and changed flags.
2. Keep one alternative and a falsifiable prediction per experiment. Choose the simplest candidate with comparable accuracy and memory behavior on the actual target CPU. Compiler flags, hot caches, bundled runtime DLLs and thread placement affect results. Research notes alone cannot establish which version is fastest.
3. Keep prefill, decode, process startup, warmed request latency, physical reads and engine memory distinct. llama-bench can characterize prompt processing and generation separately. Its timings exclude tokenization and sampling. Use the included full-request comparator for an external served comparison. [llama-bench measurement definitions](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/llama-bench/README.md) · [llama.cpp server protocol](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
4. Check the local checkpoints that govern model formatting and resource accounting. For a new machine record effective memory limits and whether it actually performed I/O. Cgroup file refault counters indicate reclaimed file pages returning to the working set. Pair them with block-device I/O counters before attributing stalls to disk. [Qwen3-0.6B model card](https://huggingface.co/Qwen/Qwen3-0.6B) · [Linux cgroup v2 interfaces](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html)
