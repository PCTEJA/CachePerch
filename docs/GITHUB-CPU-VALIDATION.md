# GitHub Actions CPU validation

[GitHub Actions run 47593744404](https://github.com/PCTEJA/CachePerch/actions/runs/47593744404)
passed at commit `c6f2f8139df51e111930e92246f6a967e82e0700` with both
`checkpoint=true` and `portable_benchmark=true`. Both jobs passed all nine
suites using the pinned Qwen3-0.6B Q4_0. Both finished a real chat with no
network in a Docker cgroup capped at 1 GiB, answered Tokyo and Japan, then
repeated the first answer exactly after `/reset`. Neither had an OOM kill.

| Build | Hosted CPU (2 logical CPUs visible per job) | Kernel | Peak cgroup memory during offline chat |
| --- | --- | --- | ---: |
| Portable (native tuning off) | AMD EPYC 9V74 | 7.0.0-1020-azure | 576,585,728 bytes (550 MiB) |
| Host-tuned | Intel Xeon 6975P-C | 7.0.0-1018-aws | 607,924,224 bytes (580 MiB) |

Both used Ubuntu 24.04, GCC 13.3.0 and CMake 3.31.6. These are whole-container
memory peaks, not engine-only high-water marks. The container base digest,
package versions, actual limits, transcripts, and test logs are in the
[evidence directory](../evidence/github-cpu-47593744404). This is distinct
from the earlier per-process limit on the Debian cloud machine.

## Portable projection timing

The hosted portable matrix completed 90 requests in five paired blocks per
thread count (1, 2, 4), using context 1,024 and a 16-token greedy cap. The
matrix ran on the runner, not inside the constrained chat container. Four
software threads shared two visible logical CPUs. The two-thread short median
fell from 11.163 s to 9.716 s (13.0% faster); the other workload medians did not
regress. All 45 output pairs matched. Both grouped dispatches occurred, and
maximum absolute logit difference was zero at all three thread counts. Peak
engine VmHWM was 571,248,640 bytes stock versus 571,113,472 bytes grouped.

Recomputing the gate from the downloaded observations and oracle reproduced
`eligible_for_replication` byte for byte. This is a positive result on one
portable profile, not a change to the default. The earlier host-tuned Xeon
8573C comparison retained stock. Continue to ship stock and repeat the portable
result on a comparable host before considering a different default.

The pinned checkpoint is dense, so this run does not supply routed-expert
storage or token-stall evidence.
