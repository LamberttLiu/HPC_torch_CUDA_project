# 第 01 篇插图规划

对应[第 01 篇正文](../../../drafts/hello-world.md)。本篇 6 张正式插图已全部绘制完成，并按正文出现顺序统一编号为 `fig1`—`fig6`（原 `fig2`、`fig3` 已顺延重命名为 `fig3`、`fig4`）。通用视觉规范与生成流程见[绘图工作流](../README.md)。

# 逐图职责

| 图号 | 正文位置与解释目标 | 画法与必须保留的边界 |
| --- | --- | --- |
| fig1：CPU 与昇腾 NPU 之间的数据流 | 第一节定义 Host／Device 后，区分内存传输与任务提交 | 主机内存与 Device 内存以 PCIe 数据箭头连接，任务提交使用虚线；已由 8 核调整为 4 个耦合 AI Core，避免与 Hello World 的 8 个逻辑 Block 撞数，并统一 `Host`／`Device` 标注。Hello World 本身没有张量搬运 |
| fig2：外层 Host ELF 嵌套 Device ELF 与链接前后对照 | 第二节解释 Fatbin 封装与重定位后，替代原内嵌 Mermaid 草图 | 左右剖面嵌套对照：左侧 `hello_world.cpp.o`（外层 64B `hello_world` + `.data` 指针占位/长度 7152 + `.aicore_binary` 偏移 `0x700` 内嵌完整 7152B Device ELF 及 2160B `hello_world()`），右侧 `demo`（偏移移至 `0x32f00`，标出 `PT_LOAD` 与动态重定位推导出 `B + 0x62f00`），中间连线标注 `cmp` 7152 字节逐字节一致 |
| fig3：从 Host 到 Device 的异步执行路径 | 第三节解释 Stream 同步后，说明提交、等待、任务完成与资源清理的关系 | Host／NPU Stream 双轨道；提交后立即同步，不插入虚构的 CPU 计算。条长不表示耗时，不表示 Block 串行执行；明确为依赖示意、非实测时间线 |
| fig4：CPU／SIM／NPU 三种运行路径 | 第四节开头，说明同一份源码分别构建并由谁执行 | 三条路径分别构建同名 `demo`，不共用一个二进制；SIM 模型运行在 Host CPU 上，无需本地物理 NPU；本篇只验证功能，仿真耗时不等于真机性能。已上移 SIM 显示器增加底边距，并将标题 `--` 改为中文冒号 |
| fig5：SIM 指令日志与 Device ELF 字节映射校验 | 第四节末尾 SIM 指令回溯处，直观展示“日志里的机器码确实来自内嵌 Device ELF” | 左右连线映射：左侧展示两行仿真日志（`PC: 0x1154a000 / Binary: 0x073a7fc0`、`PC: 0x1154a004 / Binary: 0x077b0010`），中间标明偏移公式 `0xe8 + (PC - 0x1154a000)`，右侧展示 `obj.bin` 字节条高亮 `0xec` 处的 `10 00 7b 07`，画出小端序反读箭头 → `0x077b0010`。注明 8 份日志共 2296 条全部匹配、去重覆盖 287/540 个四字节位置 |
| fig6：向量加尾块切分示意（1000 个元素与 8 个逻辑 Block） | 第六节向量加公式与尾块讨论后，自然引出数据搬运与第 02/03 篇 | 横向数组条划分 8 个逻辑 Block，每块最大容量 128 个元素；前 7 块（Block 0–6）各占满 128 个元素（共 896），末尾 Block 7 以主色标出有效区间 `[896, 1000)`（104 个元素），以红色虚线标出超出边界的 24 个无效位置（`1000..1023`）。明确为概念示意，未执行向量加实验 |

# 生成入口与文件

| 图号 | 生成脚本 | 图片与状态 |
| --- | --- | --- |
| fig1 | [01-fig1-cpu-npu-dataflow.py](../src/01-fig1-cpu-npu-dataflow.py) | [PNG](../gen/01-fig1-cpu-npu-dataflow.png) · [SVG](../gen/01-fig1-cpu-npu-dataflow.svg)（已生成） |
| fig2 | [01-fig2-elf-fatbin-reloc.py](../src/01-fig2-elf-fatbin-reloc.py) | [PNG](../gen/01-fig2-elf-fatbin-reloc.png) · [SVG](../gen/01-fig2-elf-fatbin-reloc.svg)（已生成） |
| fig3 | [01-fig3-host-kernel.py](../src/01-fig3-host-kernel.py) | [PNG](../gen/01-fig3-host-kernel.png) · [SVG](../gen/01-fig3-host-kernel.svg)（已生成） |
| fig4 | [01-fig4-run-paths.py](../src/01-fig4-run-paths.py) | [PNG](../gen/01-fig4-run-paths.png) · [SVG](../gen/01-fig4-run-paths.svg)（已生成） |
| fig5 | [01-fig5-sim-pc-elf-mapping.py](../src/01-fig5-sim-pc-elf-mapping.py) | [PNG](../gen/01-fig5-sim-pc-elf-mapping.png) · [SVG](../gen/01-fig5-sim-pc-elf-mapping.svg)（已生成） |
| fig6 | [01-fig6-vector-add-tail.py](../src/01-fig6-vector-add-tail.py) | [PNG](../gen/01-fig6-vector-add-tail.png) · [SVG](../gen/01-fig6-vector-add-tail.svg)（已生成） |

使用批量入口 render.py 并传入脚本文件名（不含扩展名）可生成单图，具体命令见绘图工作流。全部图共用 theme.py。

# 本篇的样式细节

现有图 3（目标 `fig4`）的 `demo` 框使用红色 #C00000、2 px 边框和近白 #FAFAFA 填充；流程箭头与分支线使用近黑 #20262C。Matplotlib 的线宽需按 px × 72 / DPI 换算为 pt。新增 `fig2`、`fig5`、`fig6` 延续 `theme.py` 的天蓝（主要数据/执行对象）与红色（约束/越界/重定位关键点）语义，不另建第二套主题参数。

# 来源、证据边界与历史记录

- **`fig2`（构建产物嵌套与重定位对照）**：依据 [NPU 构建与产物分析](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md)第 3 至 7 节。两份外层文件中 Device ELF 的文件偏移分别为 `0x700`、`0x32f00`，提取的 7152 字节逐字节一致；装载后的 Host 指针 `B + 0x62f00` 由重定位记录推导，未读取进程内存。只画本次产物关系，不推测编译驱动的内部阶段或真机注册时刻。
- **`fig5`（SIM 指令日志与 Device ELF 小端序映射）**：依据 [CPU、SIM 与 NPU 对比报告第 5.2 节](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#52-指令地址与内层代码的对应关系)。仅以 `core0.veccore0.instr_log.dump` 的前两条记录与 `obj.bin` 偏移 `0xe8` 起的前 8 字节作图示，注明去重后覆盖 287/540 个四字节位置，未采集云端真机指令轨迹。
- **`fig6`（向量加 1000 元素尾块切分）**：依据第 01 篇第六节公式 $z_i = x_i + y_i, 0 \le i < 1000$ 的逻辑划分推演，为概念示意图，不对应已执行的向量加实验数据。

现有三图均为本项目按正文、仓库源码与所列资料生成的概念图，没有嵌入外部位图、没有使用性能数据，仓库整体许可证仍待作者选择。现有 `fig2`（目标 `fig3`）参考作者提供的 `cuda_streams.png` 的任务轨道、提交箭头与同步线表达，重新绘制为本样例的单 Kernel 流程；参考图的上游来源与许可未提供，不将其收入生成目录或插入正文。

| 图与源码 | 依据／修改内容 | 证据边界与引用 |
| --- | --- | --- |
| [01-fig1-cpu-npu-dataflow.py](../src/01-fig1-cpu-npu-dataflow.py) | CPU／Host 内存经 PCIe 连接 NPU／Device 内存；2026-12-23 将 8 核调整为 4 个耦合 AI Core 并统一 `Host`／`Device` 标注 | 采用耦合架构抽象，省略 Scalar、片上存储、DMA 与实际片上互连；不表示 A2／A3 分离架构、真实核数、Block 映射或实测芯片布局。数据箭头表示一般算子流程，Hello World 本身没有张量搬运 |
| [01-fig3-host-kernel.py](../src/01-fig3-host-kernel.py) | 由原 `01-fig2-host-kernel.py` 顺延重命名并统一 `Device 流` 标注；[hello_world.cpp](../../../../lab/hello_world/src/hello_world.cpp) 与[01 正文](../../../drafts/hello-world.md) | 真机语境的执行依赖示意；样例提交后立即同步，不虚构其间有 CPU 计算；条长不表示时长，单条 Kernel 不表示 Block 串行执行或物理核映射 |
| [01-fig4-run-paths.py](../src/01-fig4-run-paths.py) | 由原 `01-fig3-run-paths.py` 顺延重命名；2026-12-23 调整 SIM 显示器高度以增加底部留白、标题 `--` 改为中文冒号并统一 `NPU`／`Host` 表述 | 同名 `demo` 分别构建，不表示三种模式共用同一二进制；CPU 为功能调试，SIM 为“目标模型中的功能与性能观察”，NPU 为“真实 NPU 功能验证与性能测量”。仿真耗时不等于真机耗时，图形不对应具体板卡布局 |

初始记录依据为本工作区 2026-11-14 的源码与草稿；当时存在未提交编辑，该日期不能当作固定源码版本。外部资料链接沿用正文，不新增未经核对的硬件或软件版本声明。三图均由第 01 篇引用，生成命令如上。

现有 `fig3` 于 2026-11-15 按作者要求修正为 `demo` 的实际构建运行路径，拆分 SIM／NPU 的观察范围；这次修改仅修正配图，不新增功能或性能测试证据。

新增异构关系图依据为 2026-11-15 的 01 草稿与作者绘图要求，同样由第 01 篇引用。图中 8 核是人为选择的图示数量，不能用来反推具体型号的物理规格。以下来源只用于概念与结构核对，不构成实验硬件的软件版本记录：

- [昇腾官方基本架构，CANN 商用版 8.0.RC3](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC3/developmentguide/opdevg/Ascendcopdevg/atlas_ascendc_10_0008.html)：Vector／Cube 同核部署的耦合架构，以及矩阵核／向量核独立的分离架构。原图未复制，结构由本项目用 Matplotlib 重新绘制。
- [昇腾产品形态说明，60rc1 文档路径](https://www.hiascend.com/doc_center/source/zh/mindcluster/60rc1/description/productform/昇腾产品形态说明.pdf)：Host CPU 与昇腾 Device 通过 PCIe 连接的异构形态；不描述 PCIe 代际、带宽或特定板卡规格。
- [Ascend C 异构系统](https://asc.gitcode.com/guide/programming_guide/programming_model/heterogeneous_system.html)：Host／Device 的职责、独立内存空间、数据复制与 Kernel 下发。查阅日期 2026-11-15，页面标示 master、提交 `b31f8bdaed16`、构建于 2026-11-12 且包含未提交修改；这是开发预览资料，不当作稳定 CANN 版本声明。

单图生成：`.local/figures-venv/Scripts/python.exe docs/assets/figures/render.py 01-fig1-cpu-npu-dataflow`。

2026-12-23 全量渲染环境记录：WSL2（Ubuntu 24.04）、Python 3.12.3、Matplotlib 3.11.2（依赖安装于本地 gitignore 目录 `.local/figures-site`）；中文字体直接加载宿主机 `STZHONGS.TTF`、`msyh.ttc`，英文字体使用从微软官方 release 下载至 `.local/figure-fonts/CascadiaCode-Regular.ttf` 的 Cascadia Code v2407.24。全部 6 张 PNG 均已生成并逐张目视核对。

初始渲染环境记录（非当前机器环境声明）：Python 3.15.2、Matplotlib 3.11.2；实际字体为华文中宋 1.02、微软雅黑 6.31、Cascadia Code 2407.024，版本读取自字体元数据。字体使用与嵌入遵循各自所附产品条款和字体许可；未将字体文件收入仓库，也未另行授予字体许可。跨环境字体版本变化可能改变字宽，需重新目视检查。旧孪生调试参考图片在本轮整理前已从工作区删除，本轮未恢复；其来源与许可仍待核对。
