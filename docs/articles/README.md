# AI Kernel 101：从 Hello World 到 FlashAttention

[序言](../preface.md)写了我为什么从一句 Hello World 重新开始学习算子开发，以及一次向量加法怎样引出存储、搬运和同步的问题。

## 配套实验

同一份程序能在三种模式下打印出相同的结果。要分清它们各自运行了什么，可以先看 [CPU、SIM 与 NPU 的对照](../../lab/hello_world/README.md)，再按问题查阅实验报告。

- [CPU 如何执行八个逻辑 Block？](../../lab/hello_world/report/cpu-build-hello-world-analysis.md)
- [怎样把 SIM 日志中的指令对应到 Device ELF？](../../lab/hello_world/report/sim-build-hello-world-analysis.md)
- [NPU 要执行的代码藏在 Host 程序的哪里？](../../lab/hello_world/report/npu-build-hello-world-analysis.md)

[实验目录](../../lab/README.md) · [技术插图与绘图源码](../assets/figures/README.md)
