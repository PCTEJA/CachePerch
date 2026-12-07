---
title: CachePerch Trace Inspector
emoji: 🪶
colorFrom: gray
colorTo: green
sdk: static
app_file: index.html
pinned: true
short_description: Inspect Python traceback frames in your browser
---

# CachePerch Trace Inspector

[Open standalone](https://cacheperch-trace-inspector.netlify.app/) ·
[Try a synthetic example](https://cacheperch-trace-inspector.netlify.app/#example-iterator) ·
[Download offline HTML](https://huggingface.co/spaces/pcteja/cacheperch-trace-inspector/resolve/main/index.html?download=true)

Paste a Python traceback, open a small text file, or try a synthetic example.
The inspector lists unique Python frames and preserves source lines present in
the trace. An optional project prefix filters paths lexically. The browser
cannot check whether these files exist or resolve symlinks.

Input is processed by the page in memory. The app does not send it to a server,
call a model, or read source files beyond the text file you explicitly open.
You can also open `index.html` locally after downloading it. Cloud hosting
serves the page but does not run the inspector.

This is a read-only companion to CachePerch's offline runtime, not an automatic
bug-fixing agent. Our initial CPU pilot of Google's Gemma 4 E2B produced no
passing patches across two historical regressions. No model is bundled or
deployed. [Google's upstream checkpoint](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf)
is separately available for local research.

Design references: [Playwright Trace Viewer](https://github.com/microsoft/playwright/blob/main/docs/src/trace-viewer.md)
for the frame/detail split and [GitHub Primer](https://github.com/primer/react)
for developer UI accessibility patterns. This implementation does not import
either project.
