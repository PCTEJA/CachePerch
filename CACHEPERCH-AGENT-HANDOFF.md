# CachePerch | Start here

## Assignment for the receiving agent

You own the next engineering stages of CachePerch, an offline CPU inference tool for one interactive user. Start with the supplied kit. Restore the Git repository, verify the checkpoint and executable, reproduce the tests, and push each completed stage to the user's designated GitHub repository. Use the four supplied stage refs in order. After each later stage, publish its reviewed commit and verify the remote SHA before beginning the next stage. Report commit links, test outcomes, benchmark conditions and remaining gaps. A measured negative result is a completed experiment.

The priority order is correctness, interactive latency, bounded memory, setup and new features. The target is an ordinary x86-64 machine with 8–16 GiB installed RAM, one slot, and one or two CPU threads. Four threads are a separate measured condition. The release runs the existing Colibri C engine and an optional Python streaming client. DeepSeek Harness supplied design references for request identity and stream completion. TinyColibri, model training, a Node tool framework and a public deployment are outside this assignment. The user has authorized stage pushes to their intended repository. Preserve that repository's visibility, protections and existing work.

## 1. Restore from the files in this kit

Download `CachePerch-Agent-Kit.zip`. The separate Markdown download is a convenience copy of this file. Keep the outer ZIP intact for another handoff. Its five essential entries are listed below. A packaging verification receipt may accompany them.

| Entry | When and how to use it |
|---|---|
| `CACHEPERCH-AGENT-HANDOFF.md` | Read first. The historical numbered handoffs describe earlier releases. Use this file for the current assignment. |
| `KIT-MANIFEST.json` | Records the release HEAD, base branch, four stage refs, archive hashes and executable hashes. Use the full SHA from this manifest when reporting a stage. |
| `restore_kit.py` | Run with Python 3.10+ and Git on PATH. It verifies the inner ZIPs, imports Git objects without contacting a remote, restores the stage refs, checks repository integrity and installs the two Windows builds. |
| `Source-and-History.zip` | Contains the tracked source snapshot under `source/` and a self-contained `history.bundle` at the ZIP root. The snapshot is convenient for reading. Restore the bundle for edits, stage pushes and reviews. |
| `Windows-x64.zip` | Contains `build/qwen36.exe`, `build/cacheperch-preflight.exe`, the tested laptop-specific engine in `build-measured/`, and runtime notices. Use the portable build on another Windows x86-64 machine. Build locally on Linux or when comparing host-tuned kernels. |

From a directory containing the outer ZIP, use a new destination for each restore. These commands work with Python on Windows and Linux. Substitute `python3` where appropriate.

```text
python -m zipfile -e CachePerch-Agent-Kit.zip kit
python kit/restore_kit.py checkout
cd checkout
git status --short --branch
git rev-parse HEAD
git log --oneline --decorate -8
git fsck --full --no-dangling
```

Expect branch `cacheperch/resident-cpu`, no working-tree changes, and HEAD equal to the manifest. No GitHub credentials or remote URL are carried in the bundle. The base branch `cacheperch/cpu` ends at `32bc65aad43f3c7eac6acedac979c0aa3a8ae04b`. The restore script itself contains the exact bundle verification and recovery sequence. If the destination already exists, use a fresh empty name. If hashes differ, obtain a fresh copy before loading executables.

## 2. Load the only external runtime asset

Use the upstream Qwen3-0.6B Q4_0 GGUF. Place it in a `models` folder beside `checkout`, or pass its absolute local path. Its byte count is **382,156,480** and its SHA-256 is **b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd**. The kit carries complete engine code and evidence. The checkpoint is distributed separately under the upstream model terms. A model with the same name and a different hash invalidates comparisons. [Pinned GGUF download](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/233b3855f89029f46416b3e8fe5970c79b2ad25d/Qwen3-0.6B-Q4_0.gguf?download=true) · [Model card and license](https://huggingface.co/Qwen/Qwen3-0.6B)

In PowerShell, from `checkout`:

```powershell
$model = (Resolve-Path ../models/Qwen3-0.6B-Q4_0.gguf).Path
if ((Get-FileHash $model -Algorithm SHA256).Hash -ne 'b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd') { throw 'Checkpoint mismatch' }
./build/cacheperch-preflight.exe --weights-mib 512 --kv-mib 64 --scratch-mib 128 --gateway-mib 64 --reserve-mib 512
if ($LASTEXITCODE -eq 2) { throw 'Insufficient available memory' }
python cacheperch.py ask 'What is the capital of Japan? Give only the city name. /no_think' --model "$model" --threads 2 --ctx 1024 --max-tokens 96 --stats
python cacheperch.py chat --model "$model" --threads 2 --ctx 1024 --max-tokens 96
```

The recorded answer contains “Tokyo.” In chat, ask a follow-up, type `/reset`, repeat the first question, then type `/exit`. For a known memory shortage use a suitable host or a smaller configuration. Exit 3 from preflight means some limits were unavailable. Its five budgets are estimates. Account for executable, KV, scratch and reserve when changing the model or context. For a direct native example without Python, see the README's “Direct native command.”

## 3. Build and validate the release

Use Python 3.10+, CMake, Ninja, a C11 compiler with OpenMP, pthreads and Git. The tested Windows toolchain was MinGW GCC 13.2.0. From `checkout`, build into fresh directories, leaving the distributed binaries available as references.

```powershell
cmake -S . -B build-local -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_STATIC_WINDOWS=ON "-DCACHEPERCH_TEST_MODEL=$model"
cmake --build build-local --parallel 2
$env:CACHEPERCH_PROJECTIONS='1'
$env:CACHEPERCH_HEAP_BPE='1'
ctest --test-dir build-local --output-on-failure
Remove-Item Env:CACHEPERCH_PROJECTIONS,Env:CACHEPERCH_HEAP_BPE
cmake -S . -B build-tuned -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_NATIVE=ON -DCACHEPERCH_STATIC_WINDOWS=ON "-DCACHEPERCH_TEST_MODEL=$model"
cmake --build build-tuned --parallel 2
```

For Linux use the following commands in Bash. Download and hash-check the same checkpoint first.

```bash
model="$(realpath ../models/Qwen3-0.6B-Q4_0.gguf)"
printf '%s  %s\n' b7b25e3da47d2ed5dadb412377bf82f29414b379c87e6404e808dd29f1cf06bd "$model" | sha256sum -c -
cmake -S . -B build-local -G Ninja -DCMAKE_BUILD_TYPE=Release -DCACHEPERCH_TEST_MODEL="$model"
cmake --build build-local --parallel 2
CACHEPERCH_PROJECTIONS=1 CACHEPERCH_HEAP_BPE=1 ctest --test-dir build-local --output-on-failure
python3 cacheperch.py ask "Name one color. /no_think" --model "$model" --bin-dir build-local --threads 2 --max-tokens 96
```

Without the trained checkpoint, omit the CMake model option. Eight default test suites cover the merge heap, projections, memory arithmetic, prefetch ring, sampler, release decision, cgroup/CLI integration and stream protocol. The ninth suite checks the pinned checkpoint. The optional fixture generator needs NumPy. Fixture tokens exercise plumbing and cannot establish model quality. For sanitizers on Linux, configure a separate Debug build with `-DCMAKE_C_FLAGS="-fsanitize=address,undefined -fno-omit-frame-pointer"` and `-DCMAKE_EXE_LINKER_FLAGS="-fsanitize=address,undefined"`, then run the focused C tests. Record actual executions.

## 4. Technical map and evidence

| Need | Source or command | What to verify |
|---|---|---|
| Understand the entire request | `01-ARCHITECTURE.md`, `cacheperch.py`, `upstream/colibri/c/qwen36.c` | Rendered ChatML → tokenizer → prefill/KV reuse → decode → identified DATA and terminal DONE |
| Review or change the projection algorithm | `docs/ALGORITHMS-AND-RESEARCH.md`, `upstream/colibri/c/cacheperch_projection.h`, `tests/projections.c` | Stock math and output ordering. Disjoint output columns, one activation per group, fallback before writes |
| Review or change BPE | `upstream/colibri/c/cacheperch_bpe.h`, `bpe_piece` in `qwen36.c`, `tests/bpe_heap.c`, `tools/check_tokenizer.py` | Identical token IDs, rank/leftmost ties, byte boundaries, special tokens and the 32-byte threshold |
| Try either implementation | Append `--group-projections` or `--heap-bpe` to `cacheperch.py ask` or `chat` | Both default off. Direct native equivalents are `CACHEPERCH_PROJECTIONS=1` and `CACHEPERCH_HEAP_BPE=1`. `CACHEPERCH_TRACE=1` prints first grouped dispatches on native stderr |
| Inspect trained measurements | `evidence/resident-v2/manifest.json`, `runs.jsonl`, `summary.json`, `decision.json` | Model/binary hashes, per-request timings, output digests, latency distributions and release decision |
| Check correctness and startup | `oracle.json`, `portable-oracle.json`, `chat.json`, `tokenizer.json`, `*-ctest.log` in that evidence directory | Three thread profiles, dispatch traces, phase-independent correctness, real answer, tokenizer cases and suite counts |
| Find bottlenecks or unsupported claims | `stock-phases.json`, `grouped-phases.json`, `coverage.json` in that directory | One-shot native phase counters, comparisons attempted, limitations and exact blockers |
| Trace memory and routing | `src/capacity.c`, `src/cgroup.c`, `src/host.c`, `upstream/colibri/c/qwen36_prefetch_ring.h`, `expert_store.h` in the same folder | Available memory, nested limits, expert slot leases, mandatory reads and eviction ownership |
| Check upstream provenance | `docs/UPSTREAM-AUDIT.md`, `docs/upstream-lock.json`, `docs/audit-coverage.tsv`, `upstream/` | All 27,178 archive entries inventoried. Historical audit marked eight files fully read. Full Colibri source plus the nine cited DeepSeek reference files and license are supplied |
| Review earlier results | `evidence/fixture/`, `evidence/qwen3-06b-q4_0-run1/`, `docs/RESULTS.md` | The older experiment evaluated passive OpenMP waiting. Its baseline timings belong to that run |

**Release decision.** On the measured Windows laptop, five paired blocks per thread profile produced 90 successful requests and 45 matching output pairs. The two-thread short median moved from 0.7401 s to 0.7250 s (2.04% lower), below the required 10%. One-thread follow-ups regressed by 13.90%. Maximum engine working set was 569,151,488 bytes stock and 569,393,152 bytes grouped. Maximum absolute logit difference was 0 in both builds at 1, 2 and 4 threads. Keep stock projection dispatch and stock OpenMP waiting. Both algorithms are available for explicit experiments.

The tokenizer completed 1,000 deterministic reference tests and 54 native executions over nine checkpoint cases. For 4,096 copies of one character, median start-to-tokenized-exit fell from 0.6773 s to 0.0841 s over three runs per arm. This includes tokenizer loading and describes a single long pretoken. Ordinary chat latency requires its own experiment.

## 5. Reproduce the measurements

Use the same binary for both arms, no other builds or benchmarks while timing, and a new directory. The tools reject existing raw results. The following commands use PowerShell. On Linux substitute the locally tuned executable and `python3`. Clear any pre-existing Colibri or OpenMP experimental settings in your shell and use the stock wait policy.

```powershell
$engine = (Resolve-Path build-tuned/qwen36.exe).Path
$out = 'evidence/replication-01'
python tools/bench.py --compare projections --kind checkpoint --engine "$engine" --model "$model" --threads 1 2 4 --repeats 5 --ctx 1024 --cap 16 --out "$out"
python tools/check_native.py --compare projections --engine "$engine" --model "$model" --out "$out/oracle.json"
python tools/projection_gate.py "$out"
python tools/check_tokenizer.py --engine "$engine" --model "$model" --out "$out/tokenizer.json"
```

Run `tools/profile_cpu.py` twice with the projection switch set to 0 and 1 and distinct `--out` files. Use `tools/profile_client.py --engine ... --model ... --out ...` to isolate client overhead. Timed stream gaps are chunk gaps. Process start to READY includes model loading from the prevailing OS cache. Reply times use a fixed token cap. A capped response demonstrates timing, while `chat.json` demonstrates a completed answer.

The gate reconciles the full paired matrix, settings, digests, generated/prompt counts, registered metric, memory, logits and real dispatch. A malformed or incomplete run stops the evaluation. A complete negative run writes `retain_stock` and is valid evidence. A passing run writes `eligible_for_replication`. Review spread and replicate on the intended host before shipping a default. See `docs/RESIDENT-EXPERIMENT.md` for the registered conditions.

## 6. Push each stage to GitHub

Discover the intended owner/repository using the user's supplied destination or the current authenticated GitHub context. If several repositories are plausible, obtain the exact owner/name. The bundle contains no canonical GitHub destination. Use the existing authenticated account, existing repo visibility and the user's configured author identity. Historical commits already carry their authors. Do not rewrite them.

```text
gh auth status
gh repo view OWNER/REPO --json nameWithOwner,url,visibility,defaultBranchRef
git remote add github https://github.com/OWNER/REPO.git
git remote -v
git fetch github --prune
git branch -r
```

Substitute the resolved destination. Reuse a correct remote already configured. Inspect existing branches and common ancestry first. For an empty repo or matching history, use the staging branch `cacheperch/resident-cpu`. Run the following commands **individually**, verifying success, inspecting the stage diff, and recording the SHA and remote link for each. A push failure stops the sequence.

| Order | Ref | Stage acceptance before push |
|---|---|---|
| 1 | `cacheperch-v2-stage-1` | Review the opt-in grouped Q4 path and registered projection experiment. Check its tracked difference from the base. Reproduce its direct oracle if the destination toolchain differs. |
| 2 | `cacheperch-v2-stage-2` | Review the tokenizer and run its heap differential suite. Confirm the native switch and regression coverage. |
| 3 | `cacheperch-v2-stage-3` | Verify nine Windows suites when the model is available, inspect raw trained evidence, reproduce the release decision and run the target platform CI. |
| 4 | `cacheperch-v2-stage-4` | Check the handoff, package tools, manifests and restoration. Confirm the final remote SHA matches kit HEAD. |

```text
python tools/push_stage.py cacheperch-v2-stage-1 --remote github
python tools/push_stage.py cacheperch-v2-stage-2 --remote github
python tools/push_stage.py cacheperch-v2-stage-3 --remote github
python tools/push_stage.py cacheperch-v2-stage-4 --remote github
```

The helper pushes exactly one reviewed commit to the named integration branch and reads the remote SHA back. A retried earlier stage reports `already_in_history` when a later stage is already present locally and on the remote. Keep the JSON receipt for each stage. A GitHub commit link is `https://github.com/OWNER/REPO/commit/FULL_SHA`. On a blocked or diverged branch, fetch, inspect and integrate in a new review branch. Use a normal PR into the user's intended target. For unrelated existing history, start from its target branch, import the reviewed project under an agreed path in stage order, resolve collisions explicitly and test each resulting commit. Publish those integration SHAs. Preserve existing files and avoid force-pushing. When differing histories require a repository-layout decision from the owner, send the exact collision and proposed mapping.

For subsequent stages use `git diff --check`, run stage-specific tests, add explicit changed paths, commit the stage, then run `python tools/push_stage.py HEAD --remote github` (use `--branch cacheperch/NAME` if needed). Check the Actions status and record the result. Only source, tests, small evidence, documentation and notices belong in review commits. Keep model weights, credentials, local builds and user conversations out of Git. Push to the designated integration branch, open a PR where appropriate, and follow the repository's merge policy. [Git bundle semantics](https://git-scm.com/docs/git-bundle) · [Git push and fast-forwards](https://git-scm.com/docs/git-push)

## 7. Remaining engineering stages

| Stage | Run and decide | Evidence required to close and push |
|---|---|---|
| Linux and memory-limited execution | Start with the included Ubuntu workflow. It builds portable and native variants, runs the local Git transport rehearsal, and exercises preflight in a 1 GiB Docker cgroup. On an authorized runner opt into the pinned model using the workflow's `checkpoint` input. | CI URL, CPU/compiler, limits seen by the process, nine model-enabled tests, oracle and an actual conversation. A controlled preflight is distinct from end-to-end constrained inference. Run ASan/UBSan for the changed C paths. |
| External comparison | Build or obtain an official CPU llama.cpp server from a recorded commit; retain binary/library versions. Run `python tools/compare_llama.py --engine PATH --llama-server PATH --model PATH --out NEW.json`. It supplies the same rendered prompts, two threads, f16 KV, one slot, eight-token greedy cap, a warm-up pair and five measured pairs for short/long workloads. | Preserve prompt and greedy ID equality, emitted text digests, token counts, process readiness, request latency and peak working set. If outputs or stop rules differ, report the mismatch and timings separately. The local Ollama-distributed server loaded the model; Windows denied the client's loopback connection (10013). No matched comparison was obtained here. |
| Portable CPU performance | Use a second x86-64 machine. Rebuild locally. Reproduce the registered nine-cell matrix and separately measure the portable SSE2 path against its own stock implementation. | Raw pairs, independent oracle, loaded layouts, unchanged sampler and reviewer-visible numerical gate. Keep explicit switches on hosts lacking positive evidence. For the tokenizer, add representative long real-world documents with consent or public test data. |
| Routed MoE and disk stalls, conditional | First obtain a supported routed checkpoint with license, hash, router traces and a genuine constrained storage run. The supplied Qwen is dense. The upstream `QWEN36_PREFETCH` path depends on its backend and `experts.qc` layout. Inspect the compiled branch and actual dispatch log before drawing conclusions. | Capture mandatory reads, useful/unused copies, queue waits, cache hits/misses, physical I/O, p95 token stalls and effective memory. Run the existing ownership tests. Consider demand-first bounded prefetch only if traces show material disk stalls. Require identical routes and outputs, no harmful resident regression and at least 15% lower p95 token stalls. Record inapplicability when prerequisites are absent. |
| Release | Verify new work from a fresh clone. Re-run the portable quickstart with network disconnected after asset acquisition. Review README, license notices, default decision and raw evidence. | Clean build, test logs, kit checksum, exact remote commit per stage and PR links. The supplied packaging tool is locked to these four stage refs and tested binary identities. For a later release explicitly version its refs, manifest and oracle evidence before packaging. |

At the beginning of each stage consult the current upstream implementation and release notes, pin the specific revision you evaluated and write down what changed since the handoff. Keep the pinned baseline reproducible and change one variable per controlled experiment. The research references and algorithm invariants are in `docs/ALGORITHMS-AND-RESEARCH.md`. No claim of global optimality follows from one Windows laptop.

## 8. Failure recovery

| Symptom | First action |
|---|---|
| Git for Windows reports `NtCreateDirectoryObject` during clone | Use the included restore script, which calls the native bundle reader. For actual remote pushes move the restored branch to a Git environment with working transports. |
| Model or runtime hash differs | Match the manifest and pinned GGUF before benchmarking. A fresh local compilation has its own executable hash; regenerate its oracle alongside that run. |
| The native oracle reports no grouped dispatch | Confirm the pinned model, executable and switch. Check direct stderr for both `grouped=2` and `grouped=3`. Unsupported layouts fall back intentionally. |
| Reusing an output directory fails | Keep the old evidence and choose a new path. Inspect failed records and rerun complete paired blocks with unchanged controls. |
| Model checks are missing from CTest | Configure with the absolute `CACHEPERCH_TEST_MODEL` path; inspect `ctest --test-dir build-local -N`. Install Python before configuring. |
| A host-tuned binary fails on another CPU | Use the portable Windows binary or rebuild with host tuning on that machine. Use identical builds within each experiment. |
| Socket, WSL, cgroup permissions or GitHub branch protection block a stage | Preserve the exact error, finish independent work, and rerun on a host or integration branch with the required capability. Record the item as open until the actual invocation passes. |

Completion means a restored, reproducible offline tool, tested claims, stage-by-stage remote receipts and a clear record of unresolved hardware-dependent measurements. Every result needed to begin is present in the kit, apart from the separately licensed checkpoint and the receiving agent's GitHub destination and credentials.
