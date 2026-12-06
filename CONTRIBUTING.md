# Contributing to CachePerch

Thanks for helping make offline CPU inference easier to reproduce. Start with the [quickstart](README.md#quickstart) and the [architecture guide](01-ARCHITECTURE.md).

## Fixes and small improvements

1. Open an issue or describe the user-visible problem in your pull request. For a bug, include the operating system, compiler, build settings, model identifier and hash, and a minimal reproduction.
2. Keep the change focused. For changes to the C runtime or Python client, build and run `ctest --test-dir build --output-on-failure`. If you change model output or loading, also run the test with `-DCACHEPERCH_TEST_MODEL` pointing to the pinned GGUF.
3. Run `git diff --check` and link the test result. Keep model weights, build binaries, private logs, and credentials out of the commit.

## Performance changes

Compare stock and treatment on the same host with the same checkpoint, build, thread count, context, sampler and output cap. Save the raw paired observations and oracle, report memory and output equivalence, and call out the limits of your measurement. A favorable median on one host is not a reason to change a cross-platform default. See the [registered experiment](docs/RESIDENT-EXPERIMENT.md) and [prior evidence](docs/GITHUB-CPU-VALIDATION.md) for the expected record.

Changes to vendored code need clear upstream provenance and preservation of notices. For a documentation change, check relative links and run any command you add or modify when practical.
