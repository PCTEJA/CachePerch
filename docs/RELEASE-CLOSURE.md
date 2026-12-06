# CachePerch v0.3.0: handoff closure

This release closes the handoff for **offline dense CPU inference**. It does
not enable either experimental algorithm by default. The immutable Git stage
map is [releases/v0.3.0-stages.json](../releases/v0.3.0-stages.json); the release
kit manifest supplies the final release SHA and the hashes of its evidence.

| Handoff stage | Disposition | Checkable evidence |
| --- | --- | --- |
| 1–4: grouped projections, heap BPE, trained validation, initial kit | Published in order; historical commits retained | [Stage map](../releases/v0.3.0-stages.json), [original handoff and baseline](../CACHEPERCH-AGENT-HANDOFF.md) |
| Linux and memory-limited execution | Completed for the pinned dense checkpoint | [Hosted portable and native tests and offline 1 GiB chat](GITHUB-CPU-VALIDATION.md); [local correctness and sanitizer evidence](LINUX-VALIDATION.md). ASan/UBSan passed the four focused tests; leak detection was unavailable in the local traced sandbox. |
| External CPU comparison | Completed for the registered two workloads | [Pinned llama.cpp CPU build, ten matching pairs, timings and limits](LINUX-LLAMA-COMPARISON.md). No cross-model or general speed claim. |
| Portable CPU performance | Completed separate portable profile; eligible for further replication, not for changing the default | [Hosted 90 requests, 45 matching pairs and numerical gate](GITHUB-CPU-VALIDATION.md#portable-projection-timing); [local tuned profile and representative tokenizer documents](LINUX-PERFORMANCE.md). Stock remains the default. |
| Routed MoE and disk stalls | **Not applicable to this checkpoint and CPU target** | See applicability decision below. No routed performance or disk-stall claim. |
| Release | Source kit includes complete Git history, immutable refs and final clean-clone proof | Verify the ZIP alongside `SHA256SUMS`, then read its `START-HERE.md`. The release proof ties the tested binary hashes, verified checkpoint, nine-suite run, reset conversation and portable oracle to the final source commit. |

## Upstream pins and applicability

The release review checked Colibri [v2.3.0 release notes](https://github.com/JustVugg/colibri/releases/tag/v2.3.0)
and [main at 2a89b1d](https://github.com/JustVugg/colibri/commit/2a89b1db88c2dac71d365c11385522da45e2e3b3),
which still matched the committed source pin. It checked the llama.cpp
[v1.1.1 release](https://github.com/ggml-org/llama.cpp/releases/tag/v1.1.1)
and [current source revision](https://github.com/ggml-org/llama.cpp/commit/7258196bf3df9cd7d78e8a00111f5412cf8c55da).
The comparison remains pinned to the **b13023 CPU binary** and recorded
digest; the later release label is not a replacement benchmark.

The Qwen3-0.6B GGUF identifies a dense, 28-layer model. The tracked
[Colibri prefetch implementation](../upstream/colibri/c/qwen36.c) puts the
`QWEN36_PREFETCH` path behind the Metal graph build and requires a mapped
`experts.qc` and a global expert cache. The packaged CPU build does not
enable that backend; setting the variable would not exercise that path.
The native ownership/ring test is useful but is not evidence of real routing
or physical I/O.

To reopen this stage, obtain a supported, licensed routed checkpoint with
a pinned hash, a compatible backend and expert layout, and a measured
storage-constrained runner. First verify real dispatch and meaningful stall
time, then compare against stock with identical routes and outputs. Require
no harmful resident regression and at least **15% lower p95 token stalls**
before recommending a prefetch change.

## Package and verify

The old Windows agent kit remains separately reproducible at
`cacheperch-v2-stage-4`. This release is a **source kit**, not a newly built
Windows installer. It contains no executables or model weights. The runtime
source is unchanged from the verified historical engine; Linux and Windows
build instructions remain in the [README](../README.md).

The release packager consumes the exact evidence files listed in
[`tools/package_source_release.py`](../tools/package_source_release.py).
Build from a clean clone of the release commit with the pinned checkpoint,
record the binary hashes and nine test results, run `tools/check_native.py`
on that portable executable, then run `tools/check_chat.py` in an isolated
network namespace. Verify the namespace has only loopback and no default
route, and preserve the recorded output. Run:

```sh
python3 tools/package_source_release.py --version v0.3.0 --evidence /path/to/verified-proof --out /path/to/new-output
```

The packager rejects mismatched tags, incomplete proof, a different source
or binary identity, and missing dispatch or numerical equivalence. The
archive bundles complete history plus proof, so the recipient can restore
the exact commit offline after acquiring the archive and model. The host
memory limit is not inferred from the local isolated run: the separate
GitHub Actions container run verifies the 1 GiB result.
