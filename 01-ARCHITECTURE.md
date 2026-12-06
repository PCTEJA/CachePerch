# CachePerch architecture flow

The resident CPU extension adds grouped Q4_0 projections and an indexed BPE merge heap to the engine shown below. [Implementation, selection rules and invariants](docs/ALGORITHMS-AND-RESEARCH.md)

CachePerch runs one local conversation on a CPU. Colibri owns checkpoint loading, tokenization, prefill, inference and sampling. A small optional client renders a Qwen chat prompt, streams a response, and keeps conversation history in memory. DeepSeek Harness contributed the rule for when a turn is complete. TinyColibri is outside the current scope.

## From a question to a completed turn

```mermaid
flowchart TD
    U["Local user"] --> C["Optional ask or chat client"]
    C --> B{"Memory budget supplied?"}
    B -->|Yes| P["Native capacity probe"]
    P -->|Insufficient| X["Return before loading weights"]
    P -->|Estimated fit or reported uncertainty| E["Colibri CPU worker"]
    B -->|No| E
    U --> N["Native prompt-file command"]
    N --> E
    G["Local GGUF and tokenizer"] --> E
    E --> K["Reuse matching prefix and prefill suffix"]
    K --> D["Decode and sample"]
    D --> S["Stream reply"]
    S --> F{"Matching completion received?"}
    F -->|Yes, client mode| H["Commit turn to chat history"]
    F -->|EOF or error| A["Report incomplete turn"]
```

The native prompt-file command prints its own output and exits. Request IDs, completion frames and in-memory history apply to the resident pipe client. The direct executable can run offline with local weights and a rendered prompt. Network serving, plugins and tool execution are outside this release.

## Ownership and interfaces

| Component | Owns | Interface or invariant |
|---|---|---|
| `src/main.c`, `capacity.c`, `host.c`, `cgroup.c` | Available-memory estimate and checked budget arithmetic | Sum weights, KV, scratch, gateway and reserve. A known shortage wins even if another ceiling is hidden. Exit 0 estimates fit, 2 signals insufficient memory, 3 means uncertain, and 64 means invalid input. |
| `cacheperch.py` | CLI, UTF-8 rendering and a single worker | Sends a length-prefixed SUBMIT. Requires matching ACCEPT, DATA and terminal DONE. Keeps the prior completed turns for follow-ups. EOF, refused requests and interrupted streams fail the current turn. |
| `upstream/colibri/c/qwen36.c` | GGUF model, tokenizer, CPU kernels, KV/prefix state, greedy or stochastic sampling and output frames | The tested path uses one slot and greedy generation. The benchmark sets 1, 2 or 4 CPU threads at worker creation. Stock wait policy is the release default. |
| `upstream/deepseek-harness/.../assistant-stream.ts` | Source reference for attempt identity and terminal completion | CachePerch implements the lifecycle rule against Colibri's actual pipe protocol. The Node and Cordis runtime is outside the inference path. |
| `tools/bench.py`, `check_native.py`, `profile_cpu.py`, `profile_client.py` | Reproducible observations and comparisons | Record the model and engine identity, separate native counters from client wall time, and keep fixture evidence separate from checkpoint measurements. |

## Memory and state

**Before load.** The standalone probe reports OS-visible total RAM separately from available RAM. Windows uses physical availability and known process or job ceilings. Linux reads MemAvailable plus visible cgroup v1/v2 limits and usage up the hierarchy. Hidden limits yield uncertainty. The optional client runs the probe when given all five budgets, stops on a known shortage and prints uncertainty before proceeding. These budgets are estimates supplied by the caller.

**During a conversation.** Each chat process owns one model worker and one KV slot. A follow-up includes completed history, letting Colibri reuse the matching token prefix. `/reset` clears the client history. Colibri still checks token equality before reusing a cached prefix. Closing the client closes the worker. Local `--stats` and explicitly invoked benchmark scripts are the reporting surfaces.

**Routed models.** Colibri already implements router selection, demand reads, expert leases and bounded asynchronous prefetch. CachePerch has preserved those paths. The release experiment uses a dense fixture and a dense trained Qwen3 checkpoint. Changes to routed prefetch require a routed checkpoint, evidence of disk stalls, ownership tests and separate measurement.

## Release decision

The native scheduling experiment compares the normal OpenMP wait policy with `OMP_WAIT_POLICY=PASSIVE` on the same executable. At two threads the median short request took 0.708 s with stock and 0.908 s with passive waiting (+28.2%). The release keeps stock. [Measured conditions and decision](docs/RESULTS.md)

For the exact source revisions and call sites, read [the upstream audit](docs/UPSTREAM-AUDIT.md). For the preregistered decision rule, read [the design](docs/DESIGN.md). Continue with [the execution steps](02-STEPS.md) and [the model handoff](03-HANDOFF.md).
