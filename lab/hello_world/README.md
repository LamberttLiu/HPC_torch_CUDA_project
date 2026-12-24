# Ascend C Hello World 的三种运行模式

本目录用[同一份源码](src/hello_world.cpp)（CANN 9.1.0，目标架构 `dav-2201`，发射 `hello_world<<<8, 0, stream>>>()`）对比 CPU、SIM、NPU 三种模式。三者最终都让 Block 0 至 7 各打印一次且 `aclrtSynchronizeStream` 返回 0，但底层分成了两条路：

- **CPU 模式**：从编译阶段就走独立分支，靠 8 个子进程执行本机 x86-64 函数。
- **SIM 与 NPU 模式**：内嵌完全相同的 Device ELF，Host 侧注册与发射路径也一一对应；分叉只在链接阶段——SIM 额外链接仿真库，由本地仿真模型逐条执行这份 Device 指令。

以下汇总跨模式对照结果，完整操作与原始证据见三份独立报告。

## 构建与执行

| 对照项 | CPU | SIM | NPU |
| --- | --- | --- | --- |
| 独立报告 | [调试框架与 Block 执行](report/cpu-build-hello-world-analysis.md) | [仿真任务与指令比对](report/sim-build-hello-world-analysis.md) | [真机构建与产物分析](report/npu-build-hello-world-analysis.md) |
| 构建脚本 | [cpu-build.sh](cpu-build.sh) | [sim-build.sh](sim-build.sh) | [npu-build.sh](npu-build.sh) |
| Host 环境 | WSL2，x86-64 | WSL2，x86-64 | 云端，AArch64 |
| 构建差异 | 编译与链接均带 `--run-mode=cpu`，链接调试库和桩库 | 面向 `dav-2201` 编译，链接两个 `camodel` 仿真库 | 面向 `dav-2201` 编译，不链接仿真库 |
| 实际执行者 | 8 个子进程调用本机 x86-64 函数 | 本地仿真模型执行 Device 指令 | 云端物理 NPU |
| 核心证据 | [函数指针与进程分支](report/cpu-build-hello-world-analysis.md#31-父进程和子进程的分工) | [2296 条指令逐条匹配](report/sim-build-hello-world-analysis.md#43-逐条比对机器码) | [手动与脚本运行记录](report/npu-build-hello-world-analysis.md#2-云端运行记录) |

## 脚本运行结果

对照三份 `results/<模式>-build/run.log` 的输出行号，最直接的差异是**打印出现的时机**：CPU 模式的发射调用会同步等待所有子进程退出，因此 8 行 Hello World 全部出现在发射返回**之前**；SIM 和 NPU 的正文都出现在 Stream 同步成功**之后**。

| 模式 | 发射返回行号 | Stream 同步行号 | Hello World 正文位置 | Block 打印顺序 |
| --- | ---: | ---: | --- | --- |
| [CPU](report/cpu-build-hello-world-analysis.md#12-运行日志) | 21 | 22 | 第 5–19 行（穿插子进程退出提示） | 1、6、3、2、0、4、5、7 |
| [SIM](report/sim-build-hello-world-analysis.md#12-模型启动与-kernel-输出) | 48 | 49 | 第 51–58 行（AIV 前缀集中在第 49 行） | 0 至 7 |
| [NPU](report/npu-build-hello-world-analysis.md#22-脚本运行) | 4 | 5 | 第 7–14 行 | 0 至 7 |

NPU [手动运行](report/npu-build-hello-world-analysis.md#21-手动执行)时曾先打印 4–7 再打印 0–3；日志行序只反映终端可见顺序，不代表 Block 的实际调度顺序。

## 内嵌的 Device ELF

三种模式的 `demo` 都通过 `.aicore_binary` 节携带了完整的 Device ELF：[CPU 产物](report/cpu-build-hello-world-analysis.md#41-提取内嵌二进制)中这份文件占 128376 字节（含调试信息），而 [SIM](report/sim-build-hello-world-analysis.md#22-链接前后的二进制) 与 [NPU](report/npu-build-hello-world-analysis.md#71-比较链接前后的字节) 提取出的两份文件均为 7152 字节。跨架构直接比对两份切片，内容逐字节一致：

```bash
cmp results/sim-build-extra/obj.bin results/npu-build-extra/obj.bin && echo 'cmp: identical'
```

## Host 发射点

三份程序在 `main` 里的调用方式直接印证了前面的分叉：[CPU 模式](report/cpu-build-hello-world-analysis.md#22-发射点与本机函数)把本机函数指针传给 `RunKernelFunctionOnCpu`；SIM（x86-64）和 NPU（AArch64）虽然 Host 指令集不同，但发射路径完全对称，都把外层 `hello_world` 地址和 Block 数 `8` 传给 `__cce_rtKernelEagerLaunch`（表内偏移取自两份 `results/{sim,npu}-build-extra/object-disasm.log` 的 `.text` 节，定位方法见 [SIM 报告第 3 节](report/sim-build-hello-world-analysis.md#3-host-如何提交-kernel)）：

| 对照项 | SIM · x86-64 | NPU · AArch64 |
| --- | --- | --- |
| `hello_world` 取址重定位 | `0x3f8` | `0x434`、`0x438` |
| Block 数传参 | `0x400` 处 `movl $8, %esi` | `0x448` 处 `mov w1, #8` |
| `__cce_rtKernelEagerLaunch` 调用重定位 | `0x40e` | `0x454` |

继续顺着反汇编追踪，SIM 与 NPU 的后续调用链也一一对应：发射函数内部均依次调用 `AscendGetFuncFromBinary` 与 `AscendLaunchKernelWithHostArgs`；程序启动时的二进制注册则均由 `cceModuleCtor` 经 `__cce_rtLinkedDevBinaryEagerRegister` 和 `BishengDevBinaryEagerRegister` 通向 `aclrtBinaryLoadFromData`。
