# 第 01 篇插图规划

对应[第 01 篇正文](../../../drafts/hello-world.md)。本篇 6 张正式插图已全部绘制完成，并按正文出现顺序统一编号为 `fig1`—`fig6`（原 `fig2`、`fig3` 已顺延重命名为 `fig3`、`fig4`）。通用视觉规范与生成流程见[绘图工作流](../README.md)。

# 逐图职责

| 图号 | 正文位置与解释目标 | 画法与必须保留的边界 |
| --- | --- | --- |
| fig1：CPU 与昇腾 NPU 之间的数据流 | 第一节定义 Host／Device 后，区分内存传输与任务提交 | PCIe 传输用实线，任务提交用虚线。耦合 AI Core 分两行，上排 0–3，下排 4、…、N-1、N。N 是最后一个核的编号，图中不指定物理核数。Hello World 本身没有张量搬运 |
| fig2：链接前后的 Device ELF | 第二节解释 Fatbin 封装与重定位后，比较两份 Host 文件中的同一段字节 | 按实际文件顺序画出 Host 的 `.text`、`.data` 与 `.aicore_binary`。对照外层 `hello_world`（64 字节）和内层 `hello_world()`（2160 字节）。蓝色带连接两份相同的 Device ELF，红色标记给出文件偏移，虚线指向重定位目标，灰色双向箭头覆盖完整的 7152 字节。仅展示部分结构，布局未按比例绘制 |
| fig3：从 Host 到 Device 的异步执行路径 | 第三节解释 Stream 同步后，区分启动调用返回与流同步成功返回 | 用 Host 和 Device 流两条轨道标出 ① 启动调用返回、② Kernel 执行完成、③ 流同步成功返回。以 Kernel 在 Host 等待期间完成为例。条长不表示实测耗时，8 个逻辑 Block 的排列不表示执行顺序或物理核映射 |
| fig4：CPU／SIM／NPU 三种运行路径 | 第四节开头，说明同一份源码分别构建并由谁执行 | 三条路径分别构建同名 `demo`，不共用一个二进制；SIM 模型运行在 Host CPU 上，无需本地物理 NPU；本篇只验证功能，仿真耗时不等于真机性能。已上移 SIM 显示器增加底边距，并将标题 `--` 改为中文冒号 |
| fig5：SIM 日志与 Device ELF 的字节对应关系 | 第四节末尾，用第二条指令演示小端序读取 | PC 从 `0x1154a000` 到 `0x1154a004`，文件偏移从 `0xe8` 到 `0xec`。色带将地址递增的四个字节 `10 00 7b 07` 连到日志中的 `0x077b0010`，红色突出最低字节。全量匹配与去重覆盖范围留在正文 |
| fig6：向量加尾块切分 | 第六节向量加公式与尾块讨论后，引出数据搬运 | 上方画 8 个逻辑 Block，前 7 块共 896 个元素。下方放大 Block 7 的 128 个位置，每列 8 格。13 列蓝格表示 104 个有效元素，末 3 列红叉表示 24 个越界位置。仅为切分推演 |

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

六张图统一采用[方案 A](../README.md#主要规范)。图 1 的计算核编号、图 2 的文件名与偏移、图 3 的核函数名、图 4 的 `demo`、图 5 的机器码和图 6 的下标区间用 Cascadia Code。技术术语与英文说明用 Inter。图 1 核内的 Vector 和 Cube 小框上下行均为 21 px。

图 3 采用第二版预览。两条轨道各用上下两条细直线界定，任务框等高。上方用带圆点的垂直引线标注创建流、启动 Kernel、同步流和销毁流的调用。同步等待用红底白字，蓝色和红色斜直箭头分别表示提交与完成依赖。Kernel 框内单排显示 Block 0、1、…、6、7。

图 4 的 `demo` 框沿用红色 #C00000、2 px 边框和近白 #FAFAFA 填充。图 2、5、6 沿用 `theme.py` 的天蓝和红色。红色分别强调文件起点、最低字节和越界位置，另用指示标记、字节标签和叉号区分。

# 来源、证据边界与历史记录

- **`fig2`（构建产物嵌套与重定位对照）**：依据 [NPU 构建与产物分析](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md)第 3 至 7 节。两份外层文件中 Device ELF 的文件偏移分别为 `0x700`、`0x32f00`，提取的 7152 字节逐字节一致。文件头魔数 `7f 45 4c 46` 来自第 7.1 节，内层节名与核函数大小来自第 7.2 节。按第 5.3 节与第 6.2 节，两份文件中的指针槽均为零，装载后的 Host 指针 `B + 0x62f00` 由重定位记录推导，未读取进程内存。另用 `readelf -WsC` 复核本地留存的云端 `demo`，外层 `hello_world` 位于第 15 节 `.text`，大小仍为 64 字节。发射时取外层函数地址的依据见[三模式对比报告第 4.3 节](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#43-sim-与-npu-的内核发射及注册调用)。只画本次产物关系，不推测编译驱动的内部阶段或真机注册时刻。
- **`fig5`（SIM 指令日志与 Device ELF 小端序映射）**：依据 [CPU、SIM 与 NPU 对比报告第 5.2 节](../../../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#52-指令地址与内层代码的对应关系)。仅以 `core0.veccore0.instr_log.dump` 的前两条记录与 `obj.bin` 偏移 `0xec` 起的 4 字节作图示。正文说明去重后覆盖 287/540 个四字节位置，未采集云端真机指令轨迹。
- **`fig6`（向量加 1000 元素尾块切分）**：依据第 01 篇第六节公式 $z_i = x_i + y_i, 0 \le i < 1000$ 的逻辑划分推演，为概念示意图，不对应已执行的向量加实验数据。

图 1、3、4 均为本项目按正文、仓库源码与所列资料生成的概念图，没有嵌入外部位图、没有使用性能数据，仓库整体许可证仍待作者选择。`fig3`（原 `fig2`）参考作者提供的 `cuda_streams.png` 的任务轨道、提交箭头与同步线表达，重新绘制为本样例的单 Kernel 流程；参考图的上游来源与许可未提供，不将其收入生成目录或插入正文。

| 图与源码 | 依据／修改内容 | 证据边界与引用 |
| --- | --- | --- |
| [01-fig1-cpu-npu-dataflow.py](../src/01-fig1-cpu-npu-dataflow.py) | CPU／Host 内存经 PCIe 连接 NPU／Device 内存；2026-12-23 将 8 核调整为 4 个耦合 AI Core 并统一 `Host`／`Device` 标注，后改为两行并省略中间编号 | 采用耦合架构抽象，省略 Scalar、片上存储、DMA 与实际片上互连；不表示 A2／A3 分离架构、真实核数、Block 映射或实测芯片布局。数据箭头表示一般算子流程，Hello World 本身没有张量搬运 |
| [01-fig3-host-kernel.py](../src/01-fig3-host-kernel.py) | 由原 `01-fig2-host-kernel.py` 顺延重命名。调用顺序见[样例源码](../../../../lab/hello_world/src/hello_world.cpp)，启动返回提示和同步返回值见[真机运行日志](../../../../lab/hello_world/report/npu-build-hello-world-analysis.md#21-手动执行) | 日志记录了 Host 在启动调用返回后打印的提示和流同步结果，未记录 Device 完成 Kernel 的时刻。若调用同步接口前任务已完成，Host 无需再等待该任务 |
| [01-fig4-run-paths.py](../src/01-fig4-run-paths.py) | 由原 `01-fig3-run-paths.py` 顺延重命名；2026-12-23 调整 SIM 显示器高度以增加底部留白、标题 `--` 改为中文冒号并统一 `NPU`／`Host` 表述 | 同名 `demo` 分别构建，不表示三种模式共用同一二进制；CPU 为功能调试，SIM 为“目标模型中的功能与性能观察”，NPU 为“真实 NPU 功能验证与性能测量”。仿真耗时不等于真机耗时，图形不对应具体板卡布局 |

初始记录依据为本工作区 2026-11-14 的源码与草稿；当时存在未提交编辑，该日期不能当作固定源码版本。外部资料链接沿用正文，不新增未经核对的硬件或软件版本声明。三图均由第 01 篇引用，生成命令如上。

原 `fig3`（现 `fig4`） 于 2026-11-15 按作者要求修正为 `demo` 的实际构建运行路径，拆分 SIM／NPU 的观察范围；这次修改仅修正配图，不新增功能或性能测试证据。

新增异构关系图依据为 2026-11-15 的 01 草稿与作者绘图要求，同样由第 01 篇引用。初版图中 8 核是人为选择的图示数量，不能用来反推具体型号的物理规格。以下来源只用于概念与结构核对，不构成实验硬件的软件版本记录：

- [昇腾官方基本架构，CANN 商用版 8.0.RC3](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC3/developmentguide/opdevg/Ascendcopdevg/atlas_ascendc_10_0008.html)：Vector／Cube 同核部署的耦合架构，以及矩阵核／向量核独立的分离架构。原图未复制，结构由本项目用 Matplotlib 重新绘制。
- [昇腾产品形态说明，60rc1 文档路径](https://www.hiascend.com/doc_center/source/zh/mindcluster/60rc1/description/productform/昇腾产品形态说明.pdf)：Host CPU 与昇腾 Device 通过 PCIe 连接的异构形态；不描述 PCIe 代际、带宽或特定板卡规格。
- [Ascend C 异构系统](https://asc.gitcode.com/guide/programming_guide/programming_model/heterogeneous_system.html)：Host／Device 的职责、独立内存空间、数据复制与 Kernel 下发。查阅日期 2026-11-15，页面标示 master、提交 `b31f8bdaed16`、构建于 2026-11-12 且包含未提交修改；这是开发预览资料，不当作稳定 CANN 版本声明。

单图生成：`.local/figures-venv/Scripts/python.exe docs/assets/figures/render.py 01-fig1-cpu-npu-dataflow`。

2026-12-23 旧版字体全量渲染记录：WSL2（Ubuntu 24.04）、Python 3.12.3、Matplotlib 3.11.2（依赖安装于本地 gitignore 目录 `.local/figures-site`）；中文字体直接加载宿主机 `STZHONGS.TTF`、`msyh.ttc`，英文字体使用从微软官方 release 下载至 `.local/figure-fonts/CascadiaCode-Regular.ttf` 的 Cascadia Code v2407.24。全部 6 张 PNG 均已生成并逐张目视核对。

第一轮构图调整仅涉及图 1、2、3、5、6。随后以图 1 试排方案 A，确认后统一更新图 1—6 的字体和字号。重绘环境沿用上述 WSL2、Python 与 Matplotlib，FontTools 为 4.69.1。字体使用思源黑体 2.005R、Inter 4.001 和 Cascadia Code v2407.24，文件名、字重和准备步骤见[字体与来源](../README.md#字体与来源)。

在仓库根目录使用已安装绘图依赖的 Python 运行以下命令，仅生成本篇六张图。

```bash
python3 docs/assets/figures/render.py 01-fig1-cpu-npu-dataflow 01-fig2-elf-fatbin-reloc \
  01-fig3-host-kernel 01-fig4-run-paths 01-fig5-sim-pc-elf-mapping 01-fig6-vector-add-tail
```

初始渲染环境记录（非当前机器环境声明）：Python 3.15.2、Matplotlib 3.11.2；实际字体为华文中宋 1.02、微软雅黑 6.31、Cascadia Code 2407.024，版本读取自字体元数据。字体使用与嵌入遵循各自所附产品条款和字体许可；未将字体文件收入仓库，也未另行授予字体许可。跨环境字体版本变化可能改变字宽，需重新目视检查。旧孪生调试参考图片在本轮整理前已从工作区删除，本轮未恢复；其来源与许可仍待核对。
