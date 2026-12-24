# 异构程序的构建与执行机制

一份同时写着 Host 控制逻辑与 Device 核函数的 Ascend C 源码，背后跨越了两套指令集。程序要真正跑通，需要依次经过双端编译与 Fatbin 封装、链接与加载重定位、启动前自动注册，以及运行时（runtime）的异步发射与 Stream 同步。

在 Hello World 样例中，同一行 `hello_world<<<8, 0, stream>>>()` 在 CPU、SIM 和 NPU 模式下都能打印出 8 个逻辑 Block。但把三份构建产物和运行记录放在一起看，会发现**输出相同，执行路径却可以完全不同**：

- CPU 模式同样内嵌了面向 Device 编译的 ELF，打印时却通过子进程调用本机函数。
- SIM 和云端 NPU 内嵌的 Device ELF 逐字节一致，前者由 Host 上的软件模型逐条模拟执行，后者提交到真实昇腾 Device 运行。

## 推荐阅读顺序与按问题查阅

下面三篇笔记既可以按顺序通读（从运行时协作，到三种执行路径，再深入二进制封装与装载），也可以按具体问题直接跳阅：

| 顺序 | 要回答的问题 | 知识笔记 | 核心内容 |
| --- | --- | --- | --- |
| 1 | 一次异构运算中，Host 和 Device 如何配合？ | [Host 与 Device 的分工](host_and_device.md) | 异步调用时序、任务与逻辑 Block 边界、发射/同步/打印三时刻，以及向量加的数据依赖推演 |
| 2 | CPU、SIM 和 NPU 模式的本质区别是什么？ | [三种运行模式的执行路径](execution_modes.md) | 本机多进程调试、`camodel` 仿真与 PC 指令比对、真机执行，以及三阶段验证与排错思路 |
| 3 | 一份可执行文件如何携带并装载 Device 程序？ | [异构程序的构建、封装与装载](build_and_load.md) | Fatbin 嵌套结构、重定位三步接力、`.init_array` 自动注册，以及与 CUDA fatbinary 的对照 |

## 实验依据与适用范围

本组笔记的实验依据见 [Hello World 三种运行模式对比](../../lab/hello_world/README.md)。[CPU 报告](../../lab/hello_world/report/cpu-build-hello-world-analysis.md)追踪本机函数调用和进程分工，[SIM 报告](../../lab/hello_world/report/sim-build-hello-world-analysis.md)逐条比对仿真指令与 Device ELF，[NPU 报告](../../lab/hello_world/report/npu-build-hello-world-analysis.md)记录云端运行和构建产物分析。

两份实验均使用 CANN 9.1.0，编译目标为 `dav-2201`；本地 CPU 和 SIM 共用 x86-64 Host，云端 NPU 的 Host 为 AArch64，实际 NPU 型号未记录。笔记中的节名、编译器生成的函数名和示例数值来自这组样例。对新算子可复用的是机制模型与核对方法，具体布局与执行路径需要用相应产物确认。

## 待验证的问题

- CPU 调试路径保留了内嵌 Device ELF，桩库（stub library）收到这份二进制后具体做了哪些处理？
- 真机上，Host 侧的注册调用、向 Device 加载程序和首次发射分别发生在什么时刻？
- 换成有实际数据搬运和计算的算子后，源码、编译中间表示（IR）与 Device 指令如何对应？哪些仿真观察能在真机上复现？
