# 实验目录

| 主题 | 复核入口 |
| --- | --- |
| [本地 CANN 环境安装与验收](<本地 CANN 环境安装与验收.md>) | 在 WSL2 的 Ubuntu 环境中安装 CANN 9.1.0，检查工具链。 |
| [编译、链接与装载](compile_link_load/README.md) | 用 Linux 上的 C 程序观察节表、符号、重定位与进程装载。 |
| [Ascend C Hello World](hello_world/README.md) | 对照同一份源码在 CPU 调试、SIM 仿真和 NPU 真机上的构建与执行记录。 |
| [Prefill FlashAttention](flash_attention/README.md) | 实验设计。列出基线、分块方案和验收条件，尚无实测结论。 |

Hello World 的三份报告分别记录了[本机函数与进程](hello_world/report/cpu-build-hello-world-analysis.md)、[仿真指令比对](hello_world/report/sim-build-hello-world-analysis.md)和[真机运行与产物分析](hello_world/report/npu-build-hello-world-analysis.md)。这组实验检验了功能和执行路径，未测量 Kernel 性能。

各实验的源码、构建步骤和结果摘录按主题保存。报告中提到的 `results/` 是运行时生成或本地归档的目录，仓库中只收录复核所需的命令和结果摘录。
