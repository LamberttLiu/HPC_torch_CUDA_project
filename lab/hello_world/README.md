# Ascend C Hello World 的三种运行模式

[同一份源码](src/hello_world.cpp)用 `hello_world<<<8, 0, stream>>>()` 发射 Kernel。三次实验都使用 CANN 9.1.0，目标架构为 `dav-2201`。Block 0 至 7 各打印一次，`aclrtSynchronizeStream` 均返回 0。三种模式执行打印代码的方式不同。

## 构建与执行

| 对照项 | CPU | SIM | NPU |
| --- | --- | --- | --- |
| 独立实验 | [调试框架与 Block 执行](report/cpu-build-hello-world-analysis.md) | [仿真任务与指令比对](report/sim-build-hello-world-analysis.md) | [真机构建与产物分析](report/npu-build-hello-world-analysis.md) |
| 构建入口 | [cpu-build.sh](cpu-build.sh) | [sim-build.sh](sim-build.sh) | [npu-build.sh](npu-build.sh) |
| Host | WSL2，x86-64 | WSL2，x86-64 | 云端，AArch64 |
| 编译与链接 | 编译、链接均带 `--run-mode=cpu`，链接调试库和桩库 | 面向 `dav-2201` 编译，链接两个 `camodel` 仿真库 | 面向 `dav-2201` 编译，直接依赖中无 `camodel` 库 |
| 打印代码由谁执行 | 8 个子进程调用本机 x86-64 函数 | 仿真模型执行 Device 指令 | 云端物理 NPU |
| 关键证据 | [函数指针与进程分支](report/cpu-build-hello-world-analysis.md#31-父进程和子进程的分工) | [2296 条指令记录逐条匹配](report/sim-build-hello-world-analysis.md#43-逐条比对机器码) | [手动执行与脚本运行](report/npu-build-hello-world-analysis.md#2-云端运行记录) |

## 脚本运行结果

行号取自各模式的 `results/<模式>-build/run.log`。下表按 Hello World 正文出现的顺序列出 Block 编号。

| 模式 | 发射调用返回提示 | Stream 同步成功提示 | Hello World 正文 | Block 编号顺序 |
| --- | ---: | ---: | --- | --- |
| [CPU](report/cpu-build-hello-world-analysis.md#12-运行日志) | 21 | 22 | 第 5–19 行，穿插退出提示 | 1、6、3、2、0、4、5、7 |
| [SIM](report/sim-build-hello-world-analysis.md#12-模型启动与-kernel-输出) | 48 | 49 | 第 51–58 行 | 0 至 7 |
| [NPU](report/npu-build-hello-world-analysis.md#22-脚本运行) | 4 | 5 | 第 7–14 行 | 0 至 7 |

SIM 的 AIV 前缀集中在第 49 行。NPU [手动运行](report/npu-build-hello-world-analysis.md#21-手动执行)时先显示 4–7，再显示 0–3。日志行序反映了输出何时可见，Block 的实际调度顺序需要单独观测。

## 内嵌的 Device ELF

三份 `demo` 的 `.aicore_binary` 节都含完整的 Device ELF。[CPU 产物](report/cpu-build-hello-world-analysis.md#41-提取内嵌二进制)中的这份文件占 128376 字节，包含调试信息。[SIM](report/sim-build-hello-world-analysis.md#22-链接前后的二进制) 和 [NPU](report/npu-build-hello-world-analysis.md#71-比较链接前后的字节) 提取出的两份文件各占 7152 字节。在本目录比较这两份切片，`cmp` 返回 0，内容逐字节一致。

```bash
cmp results/sim-build-extra/obj.bin results/npu-build-extra/obj.bin && echo 'cmp: identical'
```

## Host 发射点

[CPU 的 `main`](report/cpu-build-hello-world-analysis.md#22-发射点与本机函数) 将本机函数指针交给 `RunKernelFunctionOnCpu`。对另外两份 Host 目标文件，按 [SIM 报告第 3 节](report/sim-build-hello-world-analysis.md#3-host-如何提交-kernel) 的方法，从 `main` 中的 `hello_world` 引用追到发射调用。表中数值为 `.text` 节内偏移。

| 对照项 | SIM · x86-64 | NPU · AArch64 |
| --- | --- | --- |
| `hello_world` 取址重定位 | `0x3f8` | `0x434`、`0x438` |
| Block 数 | `0x400` 的 `movl $8, %esi` | `0x448` 的 `mov w1, #8` |
| `__cce_rtKernelEagerLaunch` 调用重定位 | `0x40e` | `0x454` |

两份目标文件的发射函数都引用 `AscendGetFuncFromBinary` 和 `AscendLaunchKernelWithHostArgs`。注册路径都从 `cceModuleCtor` 经 `__cce_rtLinkedDevBinaryEagerRegister` 和 `BishengDevBinaryEagerRegister` 通向 `aclrtBinaryLoadFromData`。反汇编记录保存在本地 `results/{sim,npu}-build-extra/object-disasm.log`。
