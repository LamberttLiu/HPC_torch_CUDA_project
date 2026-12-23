# 第 01 篇插图规划

[Hello World 正文](../../../drafts/hello-world.md)按下表顺序引用六张图。所有插图均由本项目用 Matplotlib 自绘，已生成 PNG 和 SVG，未嵌入外部位图。仓库整体许可证待作者确定。

| 图号 | 正文位置 | 绘图脚本 | 导出文件 |
| --- | --- | --- | --- |
| 图 1 | 第一节，介绍 Host 与 Device 后 | [01-fig1-cpu-npu-dataflow.py](../src/01-fig1-cpu-npu-dataflow.py) | [PNG](../gen/01-fig1-cpu-npu-dataflow.png) · [SVG](../gen/01-fig1-cpu-npu-dataflow.svg) |
| 图 2 | 第二节，解释重定位后 | [01-fig2-elf-fatbin-reloc.py](../src/01-fig2-elf-fatbin-reloc.py) | [PNG](../gen/01-fig2-elf-fatbin-reloc.png) · [SVG](../gen/01-fig2-elf-fatbin-reloc.svg) |
| 图 3 | 第三节，解释流同步后 | [01-fig3-host-kernel.py](../src/01-fig3-host-kernel.py) | [PNG](../gen/01-fig3-host-kernel.png) · [SVG](../gen/01-fig3-host-kernel.svg) |
| 图 4 | 第四节，无卡对照测试后 | [01-fig4-run-paths.py](../src/01-fig4-run-paths.py) | [PNG](../gen/01-fig4-run-paths.png) · [SVG](../gen/01-fig4-run-paths.svg) |
| 图 5 | 第四节，解读第二条 SIM 指令后 | [01-fig5-sim-pc-elf-mapping.py](../src/01-fig5-sim-pc-elf-mapping.py) | [PNG](../gen/01-fig5-sim-pc-elf-mapping.png) · [SVG](../gen/01-fig5-sim-pc-elf-mapping.svg) |
| 图 6 | 第六节，讨论向量加尾块后 | [01-fig6-vector-add-tail.py](../src/01-fig6-vector-add-tail.py) | [PNG](../gen/01-fig6-vector-add-tail.png) · [SVG](../gen/01-fig6-vector-add-tail.svg) |

## 图 1　CPU 与昇腾 NPU 之间的数据流

实线表示 Host 内存与 Device 内存之间经 PCIe 的双向传输，虚线表示 Host 提交任务。数据传输展示一般算子的流程，本例没有输入输出张量。

以 Vector 和 Cube 同核部署的耦合架构为例。上排画 0–3，下排画 4、…、N−1、N，N 是最后一个 AI Core 的编号。图中省略 Scalar、片上存储、DMA 和片上互连，不能据此推断实际核数、芯片布局或 Block 到核的映射。

以下资料用于核对架构概念，实验环境以正文和实验报告为准。

- [昇腾官方基本架构，CANN 商用版 8.0.RC3](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC3/developmentguide/opdevg/Ascendcopdevg/atlas_ascendc_10_0008.html)说明耦合架构与分离架构的区别。
- [昇腾产品形态说明，60rc1 文档路径](https://www.hiascend.com/doc_center/source/zh/mindcluster/60rc1/description/productform/昇腾产品形态说明.pdf)给出 Host CPU 通过 PCIe 连接昇腾 Device 的系统形态。
- [Ascend C 异构系统](https://asc.gitcode.com/guide/programming_guide/programming_model/heterogeneous_system.html)说明两侧的内存空间、数据复制和 Kernel 下发。2026-11-15 查阅的开发预览页标示分支 `master`、提交 `b31f8bdaed16`，构建于 2026-11-12，包含未提交修改。

## 图 2　链接后，Device ELF 换了位置，内容不变

上下两行按文件偏移排列 Host 的 `.text`、`.data` 和 `.aicore_binary`，只画选定内容，宽度不按比例。红色标记给出 Device ELF 在 `hello_world.cpp.o` 和 `demo` 中的起点，分别为 `0x700` 和 `0x32f00`。蓝色带连接[逐字节一致的两份 Device ELF](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md#71-比较链接前后的字节)，内部展开文件头、`.text`、`.rodata` 和 `.ascend.meta`。

- **函数地址**　[Host 发射任务](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#43-sim-与-npu-的内核发射及注册调用)时取外层 `hello_world` 的地址，Device 执行内层 `hello_world()`。[两个符号](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md#72-内层-elf-与两侧的-hello_world-符号)分别占 64 和 2160 字节。用 `readelf -WsC demo` 复核云端产物，外层函数仍占 64 字节。
- **指针与长度**　[目标文件](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md#53-data-内容与重定位记录)和[可执行文件](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md#62-demo-中的指针与长度)中的 `fatbinDataPtr` 均为零。红色虚线指向重定位目标，灰色双向箭头标出 `fatbinDataLength` 覆盖的全部 7152 字节。装载后指针 `B + 0x62f00` 由重定位记录推导，未读取进程内存。

## 图 3　从 Host 到 Device 的异步执行路径

Host 和 Device 流各用两条细直线界定，任务框等高。上方用垂直引线标出[样例源码](../../../../lab/hello_world/src/hello_world.cpp)中的调用，同步等待用红底白字。蓝色和红色直箭头分别表示任务提交与完成依赖。

图中以 Kernel 在 Host 等待期间完成为例。[真机日志](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md#21-手动执行)记录了启动调用返回后的提示（①）和流同步成功返回的结果（③，`ret = 0`），没有记录 Kernel 执行完成的时刻（②）。条长不代表实测耗时。蓝框内用 0、1、…、6、7 表示 8 个逻辑 Block，排列不表示执行顺序或物理核映射。

构图参考作者提供的 `cuda_streams.png` 中的任务轨道和依赖箭头，按本例的单次 Kernel 启动重绘。参考图的上游作者、原始链接和许可未核实，原图未收入图包或正文。

## 图 4　同一份源码，三种执行路径：CPU / SIM / NPU

从 `hello_world.cpp` 分出三条构建路径。三个灰色 `demo` 框都画出 Host 的 `.text` 和内嵌 Device ELF。蓝色区域标出打印逻辑所在的位置，箭头指向执行它的处理器或仿真模型。

- **CPU**　[打印逻辑由 Host 本机函数执行](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#41-cpu-模式的本机函数调用)。图中保留 128376 字节的内嵌 Device ELF，箭头从 Host 的 `.text` 引出。
- **SIM 与 NPU**　[两份 Device ELF](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#32-内嵌二进制的提取和比较)各占 7152 字节，逐字节一致。箭头从 Device ELF 分别指向 Host CPU 内的仿真模型和云端的物理 NPU。CPU 和 SIM 共用本地 WSL2 无卡环境框，NPU 单列在云端真机环境框中。

架构和字节数仅对应[本次三模式对照实验](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md)（CANN 9.1.0，`dav-2201`）。底部列出各模式的用途。本次只检查功能和执行路径，未测量 Kernel 性能，也未采集真机指令轨迹。

## 图 5　从 Device ELF 到 SIM 日志：一条指令的对应关系

取 [SIM 指令日志](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#52-指令地址与内层代码的对应关系) `core0.veccore0.instr_log.dump` 的前两条记录。顶部将 PC 与文件偏移上下对齐，用虚线连接对应位置。假设首条 PC `0x1154a000` 对应 `obj.bin` 的 `.text` 起点 `0xe8`，第二条 PC `0x1154a004` 对应文件偏移 `0xe8 + 4 = 0xec`。

在 `.text` 中用天蓝色标出第二条指令，放大偏移 `0xec` 至 `0xef` 的四个字节 `10 00 7b 07`。四条色带连接文件中的字节和小端序读数中的对应位置。红色色带从最低地址处的 `10` 连到最右侧的最低有效字节（LSB）。

底部摘录第二条日志的 PC、`Binary` 和指令名 `MOVK`，高亮与读数一致的 `0x077b0010`。八份日志的匹配结果和去重后的覆盖范围留在正文。云端未采集真机指令轨迹。

## 图 6　从 Block 编号到数据切分：一次向量加法

按正文第六节的向量加示例，将 1000 个元素分给 8 个逻辑 Block，每块最多 128 个元素。上方按有效元素数分配宽度，逐块标出下标范围。天蓝色突出 Block 7，起始下标为 `7 × 128 = 896`。

浅蓝色引线将 Block 7 的有效范围放大到下方。按列对齐输入 $x_i$、$y_i$ 与输出 $z_i$，省略中间重复的列。箭头表示输入搬入和结果写回，深灰色运算条标出 $z_i = x_i + y_i$，在下标 1000 的红线前结束。

区间 `[896, 1000)` 有 `1000 − 896 = 104` 对有效输入。红线右侧用红叉标出按整块长度读写时会越界的 24 个位置 `[1000, 1024)`。图中只推演逻辑分工和数据流，未指定硬件搬运路径，也未执行向量加实验。

## 生成环境与命令

六张图共用[绘图规范](../README.md#主要规范)和 [theme.py](../src/theme.py)。当前版本在 WSL2（Ubuntu 24.04）下生成，使用 Python 3.12.3、Matplotlib 3.11.2、FontTools 4.69.1，字体为思源黑体简体中文 2.005R、Inter 4.001 和 Cascadia Code v2407.24。

按[生成流程](../README.md#生成流程)和[字体与来源](../README.md#字体与来源)准备环境后，在仓库根目录运行[绘图脚本入口](../render.py)，仅生成本篇六张图。

```bash
python3 docs/assets/figures/render.py 01-fig1-cpu-npu-dataflow 01-fig2-elf-fatbin-reloc \
  01-fig3-host-kernel 01-fig4-run-paths 01-fig5-sim-pc-elf-mapping 01-fig6-vector-add-tail
```
