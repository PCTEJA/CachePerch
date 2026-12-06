# Linux correctness and offline validation

This extends the immutable four-stage kit at `16e20e41a7d4130f4445b684eea849034e289059`.
The portable and host-tuned builds used Debian 13, x86-64 Linux 6.18.64, GCC
14.2.0, CMake 3.31.10, Ninja 1.11.1, and the pinned Qwen3-0.6B Q4_0 checkpoint.
The guest reports a Xeon Platinum 8573C with 9 logical CPUs and 9.7 GiB RAM.
That visibility is not a dedicated-machine guarantee. The portable build
omits host-native flags; the tuned build uses `-march=native`. Both passed all
nine suites including the actual checkpoint. The four focused C tests also
passed AddressSanitizer and UndefinedBehaviorSanitizer; LeakSanitizer could
not run in this traced sandbox, so the successful rerun disabled leak checking.

The [Colibri main revision observed for this run](https://github.com/JustVugg/colibri/commit/2a89b1db88c2dac71d365c11385522da45e2e3b3)
matched the kit pin. We did not update or rewrite vendored source. The Linux
oracles exercise both grouped call sites at 1, 2, and 4 threads. Test and
performance numbers are not pooled with Windows.

## Run a real conversation

Acquire the SHA-pinned GGUF before going offline; keep it out of Git. From
a fresh source checkout, with CMake, Ninja, GCC/OpenMP and Python 3.10+:

```bash
model="$(realpath ../models/Qwen3-0.6B-Q4_0.gguf)"
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_TEST_MODEL="$model"
cmake --build build --parallel 2
CACHEPERCH_PROJECTIONS=1 CACHEPERCH_HEAP_BPE=1 ctest --test-dir build --output-on-failure
python3 tools/check_chat.py --model "$model" --bin-dir build --out chat.json
```

The transcript validator drives the public CLI over stdin. It checks Tokyo,
Japan, conversation history, and an exact first-answer repeat after `/reset`.
All three turns must finish without reaching the token cap. A Linux host that
permits user/network namespaces can add this prefix for a network-isolated
offline test with a per-process virtual address-space limit:

```bash
unshare --user --map-root-user --net prlimit --as=1073741824:1073741824 -- ...
```

A per-process address-space limit is **not** a one-GiB cgroup memory budget. The
optional `checkpoint` input to `CPU correctness` performs the distinct cgroup
test on an authorized GitHub runner. It runs the CLI inside a network-disabled
container that verifies the kernel's one-GiB limit, records peak memory and
memory events, and checks for an OOM kill. The separate preflight test rejects
a deliberately impossible estimate; it does not establish end-to-end fit.
Download the build-specific CI artifacts for the log, oracle, conversation,
image digest, limits and memory events. Until the workflow actually completes,
do not report the cgroup result as passed.
