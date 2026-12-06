# Verification boundary: Qwen4 + Headroom

- GPT-6.2 Astra completed the architecture review and drafted the initial
  chunking approach. The implementation adapted it to whole JSON rows plus
  independent typed-table validation. A second Astra review led to tagged
  block framing, hash verification before timed launches, and finish-reason
  reporting.
- Source: Qwen4-35B-A3B Q4_K_M at GGML revision
  `06c1bf24df22f0045948928730f4ac8169a81f30`. The 10,948,032-byte first
  shard matched SHA-256 `3541f3a49fa532033534566924d059f408365636fb0bb7e43743e3a1868e972c`;
  its GGUF metadata identifies `qwen4exp`. Missing-shard preflight refused
  the full run. No claims about live Qwen4 routing, memory or performance.
- Fresh CMake/CTest: 10/10 passed, including the unchanged Colibri dense
  Qwen3-0.6B checkpoint test and the new pure-Python checks for chunking,
  unsupported/failing input, table fidelity, shard validation and the
  child environment.
- Actual headroom-ai 0.45.0 and official llama.cpp b13023 were smoke-tested
  with the pinned **dense Qwen3-0.6B** on the loopback API. CPU text streaming
  answered “Japan” on a basic no-attachment test.
- [Six synthetic fixture trials](dense-smoke.json), reproduced by
  [dense-smoke.py](dense-smoke.py), switched compression on/off on the same
  loaded dense model with prompt caching disabled: 860 to 312 prompt
  tokens, 3,364 to 1,142 attachment bytes. Median preparation plus TTFT
  was 6.09 s raw and 2.15 s compressed in this small smoke, not a controlled
  benchmark. Both arms incorrectly answered “open” for the “closed” row in
  all runs. This is evidence of compression and transport, **not** a
  successful retrieval or performance claim. Qwen4 must pass separate
  answer-quality and system resource gates before promotion.
- Loopback binding and local inputs were exercised; this host did not
  permit configuring a separate loopback-only namespace or syscall tracing.
  No OS-level isolated-network proof is claimed for the new path.
