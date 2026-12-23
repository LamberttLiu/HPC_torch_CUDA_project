# CPU、SIM 和 NPU 模式分别执行哪份代码？

在没有昇腾硬件的 WSL2 主机上，CPU 和 SIM 模式都能打印出 8 行 Hello World。更反直觉的是，CPU 模式的可执行文件里同样能提取出一份完整的 Device ELF，体积甚至比 NPU 版本的还大。

三种模式都需要 Host CPU 运行 `main()`。真正区分 CPU、SIM 和 NPU 的，是 **Kernel 的执行路径——也就是发射语句最终把哪份代码交给了谁去执行**。仅看终端输出、编译命令里的架构参数，或者检查文件里是否存在 `.aicore_binary` 节，都容易产生误判。

## 一张图看清三条执行路径

同一份源码从构建开始分叉，在链接和运行时（runtime）落到三条完全不同的执行链路上：

```mermaid
flowchart TD
    S["同一份 Hello World 源码"] --> C["CPU 模式 · 编译和链接走 cpu 分支"]
    S --> M["SIM 模式 · 编出 Device ELF，链接仿真库"]
    S --> N["NPU 模式 · 编出 Device ELF，链接真机运行库"]
    C --> C1["fork 子进程调用本机 x86-64 函数"]
    M --> M1["主机软件模型逐条模拟 Device 指令"]
    N --> N1["提交到真实昇腾 Device 执行"]
```

| 模式 | 执行 Kernel 的主体 | 实际执行的代码 | 适合回答的问题 |
| --- | --- | --- | --- |
| CPU | Host 上的调试子进程 | 为本机生成的 x86-64 函数 | 在调试库支持的范围内，下标、分支、尾块边界和计算结果是否符合预期？ |
| SIM | Host 上运行的 Device 仿真模型 | 面向目标架构编译的 Device 指令（由模型模拟） | 编译后的 Device 程序在模型中实际走了哪些指令？ |
| NPU | 真实昇腾 Device 上的计算单元 | 提交到真机的 Device 程序 | 目标硬件上功能是否正确？在给定输入和测量条件下性能如何？ |

这条分歧在构建参数里就已经明确：CPU 模式在**编译和链接两步**都传入 `--run-mode=cpu`，并链接 CPU 调试库和桩库（stub library）；SIM 和 NPU 在编译阶段共用 `--npu-arch=dav-2201` 生成面向同一架构的 Device 代码，直到**链接阶段**才分叉——SIM 额外引入 `camodel` 仿真库（具体参数对照见[编译和链接参数](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#21-编译和链接参数)）。

## CPU 模式：用本机多进程模拟逻辑 Block

在 CPU 模式下，编译器并没有把 `hello_world<<<8, 0, stream>>>()` 翻译成向异构运行时提交异步任务，而是直接改写成对 `RunKernelFunctionOnCpu` 的调用：把外层本机 `hello_world()` 的函数指针（function pointer）和 Block 数 `8` 传给调试框架。

`RunKernelFunctionOnCpu` 内部通过循环调用 `fork()` 创建多个子进程，让每个子进程通过保存的函数指针去调用本机的 `hello_world()`（最终调用本机 `printf`），父进程则在循环结束后调用 `waitpid` 等待所有子进程退出（反汇编与头文件核对见[CPU 模式的本机函数调用](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#41-cpu-模式的本机函数调用)）。

理解这条路径时，有三个容易踩坑的点：

1. **发射行为变成了同步等待。** 父进程等子进程退出后才从发射调用返回，且进程数量由调试库决定。我们可以用它快速验证逻辑，但不能把日志里的 8 个 PID 固定理解成 8 个物理核，也不能拿它的返回时机推测 NPU 的异步行为。
2. **“携带代码”不等于“执行代码”。** 这份 CPU 产物依然保留了 `.aicore_binary` 节和装载引用代码，但实际打印路径调用的是本机函数指针。判断某次运行走了哪条路径，必须核对发射调用的真实目标。
3. **调试覆盖范围有边界。** 本例的 8 份检查日志全部记录了 `[set_ffts_base_addr] unsupported`，但 8 行 Hello World 依然打印成功（见[调试日志](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#42-cpu-模式的二进制引用与调试日志)）。输出结果符合预期，只能覆盖调试库当前支持的行为子集。

## SIM 与 NPU 模式：共享 Device ELF，切换底层执行环境

SIM 与 NPU 即使位于不同的 Host 架构上（本例中一个是 x86-64，一个是 AArch64），Host 侧的发射入口却是一致的：两者都调用 `__cce_rtKernelEagerLaunch`，而且从各自 `.aicore_binary` 提取出来的 Device ELF 均为 7152 字节，逐字节完全一致。

两者真正分叉的地方在链接的动态库（shared library）和底层执行环境。虽然两边都链接了 `libruntime.so`，单凭这个库名分不出运行环境；但 SIM 额外链接了 `libruntime_camodel.so` 和 `libnpu_drv_camodel.so`，把执行请求导向本地软件仿真器（simulator），并留下模型启停、AIV 任务记录和逐核指令转储；NPU 产物没有这两个 `camodel` 库，任务直接提交到真实硬件（详见[链接选项和动态依赖](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#31-外层-elf-类型与直接依赖)）。

这里也可以彻底分清 CPU 和 SIM 的差别：两者消耗的都是 Host CPU 的算力，但 CPU 模式直接执行本机指令，SIM 模式则是按目标 Device 的指令语义一步步推进软件模型。

### 怎样确认模型记录的是这份内嵌代码？

光看到仿真器吐出指令日志还不够，我们可以用每条记录的程序计数器（PC）反向映射回内嵌 Device ELF 的 `.text` 节，逐条比对 4 字节小端序机器码：

```text
文件偏移 = 内层 .text 起点偏移 + (PC - 首条指令 PC)
```

按 `PC` 逐条计算偏移的好处是，即使指令流里出现分支跳转、循环重复执行或日志记录顺序被打乱，后续每条指令的比对位置也不会整体错位。

以 Hello World 的 SIM 产物为例，内层 `.text` 从 ELF 文件偏移 `0xe8` 开始，8 份非空指令日志的首条 `PC` 都是 `0x1154a000`。取 `PC = 0x1154a004` 代入上式得到文件偏移 `0xec`，该处 4 字节按小端序读出为 `0x077b0010`，与模型记录完全一致。在[完整比对](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#52-指令地址与内层代码的对应关系)中，8 份日志各有 287 条记录，合计 2296 次比对全部匹配，覆盖了整段代码 540 个四字节位置中的 287 个。

## 工程实践：不同验证阶段怎么选模式？

假设我们把 Hello World 换成带尾块的向量加，最后一块只剩几个有效元素。按三种模式各自的能力，可以排出一套递进的验证顺序：

1. **先用 CPU 模式**：快速核对各 Block 的起始下标、尾块有效长度和数值计算逻辑。
2. **再用 SIM 模式**：检查面向目标架构编译出来的尾块分支和访存指令是否符合预期。
3. **最后上 NPU 模式**：用相同输入在真实硬件上核对计算结果，并独立测量耗时。

排查跨模式差异时，也可以顺着这条链路定位：

- **CPU 正确、SIM 出错**：优先排查 Device 编译结果、输入布局，以及 CPU 调试库的支持范围。
- **SIM 正确、NPU 出错**：优先核对目标 Device、真机运行库、输入准备与同步条件。
- **性能评估口径**：SIM 日志里的模型周期和 Host 墙上耗时各有统计含义，不能直接当成 NPU 真机耗时。

## 参考资料与实验边界

- **实验依据**：[Hello World 三模式对比报告](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md)（均使用 CANN 9.1.0，编译目标 `dav-2201`；CPU 与 SIM 在 x86-64 主机构建运行，NPU 来自 AArch64 云端真机，实际型号未记录）。
- **适用范围与待验证**：
  - 文中 SIM 与 NPU 内嵌 Device ELF 逐字节一致仅指本例产物，两份外层可执行文件并不相同，不能据此保证其他算子或编译配置也会生成相同映像。
  - SIM 指令比对仅覆盖执行日志中出现的 287 个四字节位置，未观测其余代码路径，且云端未采集真机指令轨迹可供逐条对照。
  - CPU 模式下，桩库收到内嵌 Device ELF 后的具体处理逻辑尚未跟踪。
  - 向量加尾块验证流程为基于三模式机制的实验设计，Hello World 未实际测量相关计算与性能行为。

另见 [Host 与 Device 的分工](host_and_device.md) · [构建、封装与装载](build_and_load.md)
