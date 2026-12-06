# Gemma 4 E2B offline repair feasibility

This is a diagnostic pilot, not a shipping coding agent. It asks whether the
model can turn two real Python regressions into narrowly scoped test-passing
edits with hand-picked code, before investing in an automatic selector.

## Cases

| Library | Pre-fix source | Historical fix |
| --- | --- | --- |
| pluggy | `313eace19509f6d5cff75836cad12a58e895c07e` | [pytest-dev/pluggy#504](https://github.com/pytest-dev/pluggy/pull/504) |
| Click | `36deba8a95a2585de1a2aa4475b7f054f52830ac` | [pallets/click#2940](https://github.com/pallets/click/pull/2940) |

The two dependency-free reproductions fail at those source revisions and pass
with the relevant module from the merged fix. The checks also exercise related
behavior: repeated/forced exceptions and normal results in pluggy, basic prompt
entry and EOF with visible and hidden input in Click. These are not complete
upstream suites or maintainer approvals.

## Comparison

Both conditions see the same reproduction and failure, with the same model,
runtime, output grammar, four CPU threads, 4,096-token context, and 640-token
output limit. Nearby gets the primary failure site and surrounding lines;
hand-picked gets the relevant class/method scopes, not the upstream patch.
Input length is not matched: this is an upper-bound probe, not evidence that
selection beats a same-budget baseline. A later test must use held-out tasks
and equal input budgets and count accepted fixes, not just parseable outputs.

Model: [Google's text Q4_0 checkpoint](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/blob/675cff42a74c774d6cb76f76d8eacb49b48c9b93/gemma-4-E2B_q4_0-it.gguf)
at `675cff42a74c774d6cb76f76d8eacb49b48c9b93`, SHA-256
`fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634`.
Runtime: [llama.cpp b13023](https://github.com/ggml-org/llama.cpp/releases/tag/b13023),
commit `7258196bf3df9cd7d78e8a00111f5412cf8c55da`. No multimodal add-on,
weights or binaries are included here.

## Replay

Use a disposable Linux workspace. Put the pinned model at
`../models/gemma-4-E2B_q4_0-it.gguf` and the unpacked llama.cpp binary and
its shared libraries at `../upstream-check/llama-b13023/`, relative to a
working copy of this folder. Verify the model hash before running. Place
the two pinned upstream trees in `pluggy/` and `click/` in the working copy.
Keep third-party checkouts and downloaded assets out of the CachePerch tree.

Disable networking for the inference step. Reproduce the failures from the
working copy (both commands should exit nonzero), then generate prompts:

```sh
PYTHONPATH="$PWD/pluggy/src" python3 -s check_pluggy.py > pluggy.failure 2>&1
PYTHONPATH="$PWD/click/src" python3 -s check_click.py > click.failure 2>&1
python3 prepare.py
for case in pluggy click; do
  for condition in nearby handpicked; do
    python3 run.py "$case" "$condition"
  done
done
```

The runner parses exact replacement strings against one designated module,
checks that the resulting Python parses, and writes a proposed diff as data.
It never applies a diff to a real checkout or executes generated code.
Review candidates before applying them to disposable copies for reproduction
and compatibility checks. A syntactically valid patch is not a passing fix.

## Observed result (2026-12-06)

| Case | Nearby lines | Hand-picked code | Nearby / hand-picked wall time |
| --- | --- | --- | --- |
| pluggy | Unchanged code | Ambiguous edit anchor | 7.9 s / 8.2 s |
| Click | Unchanged code | Produced invalid Python | 11.1 s / 12.6 s |

**No-go for automatic patching with this configuration:** 0/2 passing patches
in either condition. All four model invocations completed, but no proposed edit
was valid enough to run. Do not count framing markers as output errors: the
parser removes the single fixed llama.cpp end-of-text marker before reading JSON.
The unchanged reproductions failed on the historical sources and passed against
the relevant upstream-fixed modules before evaluating model output.

The timing is inference-process wall time, including model startup but not
download, review or testing. Peak inference process RSS was approximately
4.37 GiB in these four runs. The Linux x86-64 host had an AMD EPYC 9V74; this
is not an older-laptop or handheld result. See [evidence.json](evidence.json).
These two historical cases may be in model training data and cannot establish
general quality; they do not rule out other prompting or model configurations.

In a separate read-only probe (`python3 diagnose.py pluggy` or `click`),
Gemma explained pluggy's growing traceback, but pointed to the caller rather
than Click's faulty iterator. This was 1/2 on identifying the responsible
function and mechanism; no patch was requested. These remain exploratory results.

## Read-only fallback

The small model-free locator reports distinct project-local Python frames from
an existing traceback. It does not read source contents, claim to find the root
cause, invoke tests, or edit files:

```sh
python3 locate.py --root /path/to/project < traceback.txt
python3 -m unittest -v test_locate
```

On these fixtures it surfaced `Result.get_result` and
`_NamedTextIOWrapper.__next__`'s `__next__` frame. The next gate is a larger,
held-out pilot on ordinary Python failures, comparing this locator to searching
the traceback manually before adding model-generated explanations or edits.
