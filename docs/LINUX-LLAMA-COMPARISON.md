# Matched Linux comparison with llama.cpp

Used the [official b13023 Ubuntu x64 CPU build](https://github.com/ggml-org/llama.cpp/releases/tag/b13023)
at revision `7258196bf3df9cd7d78e8a00111f5412cf8c55da`; the release archive
matched SHA-256 `f5bdd1bd1d7eec4619564063e03dbfb6ed454bc504bd6f93d1ba49d69504c648`.
The b13023 server reports version 1.1.1-dev, GNU 11.4.0, Linux x86-64.
Library binaries were those supplied alongside the server in that archive.
The existing comparator was used without modifications; it completed the
loopback request that was blocked on the earlier Windows host.

The native arm used the host-tuned Linux build and **stock** projection and
wait policies. Both engines received the same rendered ChatML, same GGUF,
two CPU threads, one fresh slot, 1,024 context, f16 KV, and an eight-token
greedy cap. Five paired observations per workload followed one warm-up pair.
All ten measured pairs matched prompt IDs, greedy IDs, text digests and
token counts. Both arms started a fresh process per observation.

| Workload | Native median request | llama.cpp median request |
| --- | ---: | ---: |
| Short | 0.328 s | 0.424 s |
| Long | 0.587 s | 0.946 s |

The largest engine VmHWM recorded was 598,974,464 bytes for native and
822,321,152 bytes for llama.cpp. Request timing excludes process readiness;
the raw evidence includes readiness separately. Native pipe and loopback
HTTP are different transports; this is an end-to-end comparison of these
specific entry points, not a kernel-only speed comparison. The OS page cache
was not flushed. These short capped requests do not establish relative
performance for every deployment or unrestricted output length.

See [all paired observations and binary hashes](../evidence/linux-llama/paired.json).
