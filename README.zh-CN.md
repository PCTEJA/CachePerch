<div align="center">
  <h1><img src="docs/assets/cacheperch-banner.png" width="560" alt="CachePerch · 简体中文"></h1>
  <p><strong>在 CPU 上运行本地 Qwen 对话，无需启动服务器。</strong></p>
  <p><a href="README.md">English</a> · <a href="docs/GITHUB-CPU-VALIDATION.md">验证报告（英文）</a> · <a href="01-ARCHITECTURE.md">架构（英文）</a></p>
</div>

CachePerch 使用 Colibri 的 C 推理引擎，在 x86‑64 CPU 上运行固定版本的 **Qwen3-0.6B Q4_0 GGUF**。Python 客户端通过本地管道接收流式输出并保留多轮对话。编译完成并下载模型后，可以离线使用，无需 GPU、API 密钥或 HTTP 服务。

## 试用浏览器界面

[**打开 Trace Inspector**](https://cacheperch-trace-inspector.netlify.app/) · [加载示例](https://cacheperch-trace-inspector.netlify.app/#example-iterator) · [Hugging Face Space](https://huggingface.co/spaces/pcteja/cacheperch-trace-inspector) · [项目概览与模型（英文）](CachePerch-Overview.md)

这是一个独立的只读工具，可在浏览器内查看 Python 堆栈帧并复制文件位置。无需安装，不上传源码，也不调用模型。它与下方的 Qwen 本地推理运行时独立。

## Linux 快速入门

准备 Git、Python 3.10 或更新版本、CMake 3.20 或更新版本、Ninja，以及支持 OpenMP 和 pthreads 的 GCC 工具链：

```bash
git clone --branch cacheperch/qwen3-cpu https://github.com/PCTEJA/CachePerch.git &&
  cd CachePerch &&
  cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release &&
  cmake --build build --parallel 2 &&
  ctest --test-dir build --output-on-failure
```

通过内置工具下载并校验固定的 GGUF。已有文件时只校验，不覆盖；校验失败请停止运行。

```bash
model="$(python3 tools/model_setup.py --fetch)" &&
  cmake -S . -B build -DCACHEPERCH_TEST_MODEL="$model" &&
  ctest --test-dir build --output-on-failure &&
  python3 cacheperch.py chat --model "$model" --threads 2 --ctx 1024 --max-tokens 96
```

`Q4_0` 指 Qwen3 权重的 4 位量化格式，不是 Qwen4。此分支验证 Qwen3-0.6B；
[Qwen4 研究分支](https://github.com/PCTEJA/CachePerch/tree/cacheperch/qwen4-headroom)
单独维护，尚未验证完整模型推理。

输入 `/reset` 清空对话，输入 `/exit` 退出。加上 `--stats` 可查看耗时和 token 数量。Windows 用户请参考[英文版 Windows 步骤](README.md#quickstart)。模型权重需单独下载，许可见[模型卡](https://huggingface.co/Qwen/Qwen3-0.6B)。

默认保留所有已完成的问答。如果新问题超出上下文容量，程序不会退出，也不会自动删除历史。可以输入 `/drop` 删除最早的一轮问答，或用 `/reset` 清空对话，再重新发送。如果问题本身太长，请缩短后再试。

在聊天命令中加上 `--keep-turns 2`，每次只携带最近两轮已完成的问答；设为 `0` 则不使用历史。这可以减少输入 token，但不会改变 `--ctx` 或压缩模型权重，也不保证提速。模型无法看到已移出窗口的问答。

## 实测结果与适用范围

- **1 GiB 容器内离线对话：** 历史测试中，两个 Linux 构建均通过 9 项测试，完成实际多轮对话和重置验证，无内存溢出终止。整个容器的峰值内存约为 **550 MiB（通用构建）** 和 **580 MiB（针对主机优化的构建）**，并不代表其他模型或上下文长度的内存需求。
- **分组投影：** GitHub 托管运行器上的通用构建通过了全部 45 对输出一致性检查；双线程短请求中位数从 **11.163 秒降至 9.716 秒**。另一台机器上针对主机优化的构建未获得同样的收益，因此仍默认使用原始实现。
- **实验选项：** `--group-projections` 和 `--heap-bpe` 默认关闭。当前验证使用的是稠密模型，不能据此推断路由式 MoE 或磁盘预取性能。

[当前校验指南](docs/QWEN3-VALIDATION.md) · [历史验证报告](docs/GITHUB-CPU-VALIDATION.md) · [原始数据](evidence/github-cpu-47593744404) · [实验与算法说明](docs/ALGORITHMS-AND-RESEARCH.md) · [源码许可证](LICENSE)
