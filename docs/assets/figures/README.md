# 技术插图与绘图源码

[绘图脚本](src/)与[导出图片](gen/)按文件名对应。每张图提供 PNG 和 SVG，修改图中文字或数据后可用 [render.py](render.py) 重新生成。项目横幅见[品牌素材](../brand/README.md)。

| 主题 | 示例图片 | 源码 |
| --- | --- | --- |
| Host 与 Device 之间的数据流 | [PNG](gen/01-fig1-cpu-npu-dataflow.png) · [SVG](gen/01-fig1-cpu-npu-dataflow.svg) | [绘图脚本](src/01-fig1-cpu-npu-dataflow.py) |
| 链接前后的 Device ELF | [PNG](gen/01-fig2-elf-fatbin-reloc.png) · [SVG](gen/01-fig2-elf-fatbin-reloc.svg) | [绘图脚本](src/01-fig2-elf-fatbin-reloc.py) |
| Host 发射与流同步 | [PNG](gen/01-fig3-host-kernel.png) · [SVG](gen/01-fig3-host-kernel.svg) | [绘图脚本](src/01-fig3-host-kernel.py) |
| CPU、SIM 和 NPU 的执行路径 | [PNG](gen/01-fig4-run-paths.png) · [SVG](gen/01-fig4-run-paths.svg) | [绘图脚本](src/01-fig4-run-paths.py) |
| SIM 指令地址与文件偏移 | [PNG](gen/01-fig5-sim-pc-elf-mapping.png) · [SVG](gen/01-fig5-sim-pc-elf-mapping.svg) | [绘图脚本](src/01-fig5-sim-pc-elf-mapping.py) |
| 向量加的尾块 | [PNG](gen/01-fig6-vector-add-tail.png) · [SVG](gen/01-fig6-vector-add-tail.svg) | [绘图脚本](src/01-fig6-vector-add-tail.py) |
| 硬件数据流、分块与性能模型 | [存储路径](gen/02-fig6-memory-paths.png) · [矩阵分块](gen/02-fig9-output-tiling.png) · [Roofline](gen/02-fig11-cube-roofline.png) | [共用绘图代码](src/dataflow_figures.py) |

## 读图依据

`01` 组的 ELF 偏移和长度取自 [NPU 构建产物](../../../lab/hello_world/report/npu-build-hello-world-analysis.md#71-比较链接前后的字节)。三种执行路径见 [Hello World 对照实验](../../../lab/hello_world/README.md)，指令地址换算见 [SIM 日志分析](../../../lab/hello_world/report/sim-build-hello-world-analysis.md#42-从指令地址换算文件偏移)。尾块图用 1000 个元素和 8 个逻辑 Block 演示边界计算。

流同步图用任务条说明依赖关系。[真机日志](../../../lab/hello_world/report/npu-build-hello-world-analysis.md#21-手动执行)记录了 Host 发射调用返回和同步成功，没有记录 Device 完成的时刻。该图按本例重绘，构图参考 `cuda_streams.png` 的任务轨道与箭头。参考图的作者、原始链接和许可尚未核实，仓库未收录原图。

`02` 组的计算资源和存储路径图分别限定在图中标明的架构范围内。分块、缓冲容量和 Roofline 图使用示例参数，图中的带宽与算力假设不能当作设备规格或实测吞吐量。

## 架构与模型资料

- [昇腾官方基本架构，CANN 商用版 8.0.RC3](https://www.hiascend.com/doc_center/source/zh/canncommercial/80RC3/developmentguide/opdevg/Ascendcopdevg/atlas_ascendc_10_0008.html)说明耦合架构与分离架构的区别。
- [昇腾产品形态说明，60rc1 文档路径](https://www.hiascend.com/doc_center/source/zh/mindcluster/60rc1/description/productform/昇腾产品形态说明.pdf)给出 Host CPU 通过 PCIe 连接昇腾 Device 的系统形态。
- [Ascend C 异构系统](https://asc.gitcode.com/guide/programming_guide/programming_model/heterogeneous_system.html)说明两侧的内存空间、数据复制和 Kernel 下发。2026-11-15 查阅的开发预览页标示分支 `master`、提交 `b31f8bdaed16`，构建于 2026-11-12，包含未提交修改。
- [NPU 架构版本 2201](https://asc.gitcode.com/guide/programming_guide/advanced_programming/hardware_implementation/architecture_spec/npu_arch_2201.html)用于核对 AIC／AIV、GM 交接及存储说明。在线文档未固定版本，实际容量与通路需按目标设备核对。
- [NVIDIA A100 架构白皮书](https://images.nvidia.com/aem-dam/en-zz/Solutions/data-center/nvidia-ampere-architecture-whitepaper.pdf) V1.0 第 20—23 页用于对照 A100 的 SM 与 Tensor Core 组织方式。
- [Ampere 调优指南](https://docs.nvidia.com/cuda/ampere-tuning-guide/index.html)用于核对 Tensor Core 与异步复制能力，在线文档未固定版本。
- [Roofline 原始技术报告](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2008/EECS-2008-134.html)与 [Berkeley Lab 模型说明](https://amcr.lbl.gov/departments/computer-science-department/ppan/roofline-performance-model/)介绍计算强度与性能上限之间的关系。图中两条计算屋顶和分块流量公式用于示例推导。

# 主要规范

| 项目    | 统一要求                                                                                             |
| ----- | ------------------------------------------------------------------------------------------------ |
| 输出    | 1920×1080 px，白底、非透明；PNG／SVG 共用布局，不自动紧裁                                                           |
| 中文标题  | 上行 48 px，思源黑体简体中文 Bold 700。同行的 CPU、NPU 等拉丁字符用 Inter Bold 700                                     |
| 英文标题  | 下行 28 px，Inter Medium 500，颜色 #59636D                                                             |
| 正文标注  | 中文用思源黑体简体中文 Regular 400，英文和技术术语用 Inter Regular 400。双语默认上行 28 px、下行 25 px，框内两行作为一组居中              |
| 代码与数字 | 文件名、节名、函数名、地址、字节、编号、算式与下标区间用 Cascadia Code Regular 400。正文中的 Host、Device、Block、Vector 等术语保持 Inter |
| 字号层级  | 使用整数像素。主要标注 28–34 px，英文辅助行通常 24–26 px，次要注释 22–24 px。小框可缩至 20–21 px，关键数值可放大至 36–40 px             |
| 配色    | 天蓝 #00B0F0 表示主要流程、数据与执行对象；红色 #C00000 标示约束、依赖、等待或重点；其他文字与结构用黑白灰，颜色不独立承担语义                         |
| 水印    | 上下居中、Cascadia Code Regular 18 px、#CFD3D7，文案由 theme.py 的 WATERMARK 统一维护                           |
| 坐标与字号 | 直接使用输出像素坐标，DPI=100；传给 Matplotlib 时按 px × 72 / DPI 换算为 pt                                         |
| 命名与引用 | 按正文出现顺序从 fig1 编号，脚本名为“篇次-fig序号-英文主题.py”；正文引用 gen 中的 PNG，图片下放可见图注                                 |

用图形、任务条和箭头解释关系，长说明留在正文或图注。概念示意、模型预测和实测结果明确区分；图注保留适用架构、单位、输入、模式与必要限制，不用图形暗示未经验证的核数、时序或性能。

GM／HBM、UB／L1／L0、Vector／Cube 分别明确标名，不能因同色视为同一资源。搬运箭头标明方向，同步与等待用文字或线型区分；模型曲线用虚线并标“预测”，实测用点／实线并标模式、统计量与波动。灰度下仍应可辨，不从截图配色反推硬件语义。

共用布局与样式集中在 [src/theme.py](src/theme.py)。新图使用 `canvas` 创建画布，复用 `box`、`arrow` 和 `save`。双语标签通常中文在上、英文在下。以 Host 等英文术语作主标签时，可将中文释义放在下行。`bilingual` 和 `bilingual_in_box` 的 `size=(28, 25)` 分别指定上下两行字号，传单个整数时两行同号。

单行标注中用反引号标出等宽部分，导出时隐藏反引号，并按整行宽度对齐。整行是代码或数值时，直接给 `text` 传入 `role="code"`。

```python
bilingual_in_box(ax, x, y, w, h, "计算核 `0`", "AI Core `0`", size=(25, 22))
text(ax, x, y, "偏移 `0x700`", 32, ha="center")
text(ax, x, y, "hello_world.cpp.o", 31, role="code")
```

# 生成流程

1. 确定图示要回答的问题，核对数据、适用条件与资料来源。
2. 在 src 编写或修改绘图代码，使用固定依赖与明确字体，不以图片生成结果替代实验数据。
3. 重新生成 PNG／SVG，逐张检查文字、图形和技术语义，核对文件名和引用路径。
4. 生成脚本会检查文字是否超出画布。缩放后还需检查遮挡、标注和单位是否清晰。

在仓库根目录准备 Python 环境并安装[固定依赖](requirements.txt)：

```powershell
python -m venv .local/figures-venv
.local/figures-venv/Scripts/python.exe -m pip install -r docs/assets/figures/requirements.txt
```

先按下方[字体与来源](#字体与来源)准备字体，再使用[批量入口](render.py)。传入一个或多个脚本名只生成指定图，不传参数会覆盖所有篇次的同名图。

```powershell
.local/figures-venv/Scripts/python.exe docs/assets/figures/render.py 01-fig1-cpu-npu-dataflow 01-fig3-host-kernel
```

Linux／WSL 将解释器路径换为 .local/figures-venv/bin/python。生成入口从 src 发现编号脚本，辅助模块不单独生成图片；运行后覆盖 gen 中的同名文件。

# 字体与来源

`01` 组六张图使用下列字体。字体目录默认为 `.local/figure-fonts/`，可通过 `FIGURE_FONT_DIR` 指向包含下列六个文件的目录。主题会检查文件是否齐全，缺失时列出文件名并停止生成。

| 字体来源 | 本地文件 |
| --- | --- |
| [Adobe 思源黑体 2.005R，简体中文 OTF](https://github.com/adobe-fonts/source-han-sans/tree/2.005R/OTF/SimplifiedChinese) · [许可](https://github.com/adobe-fonts/source-han-sans/blob/2.005R/LICENSE.txt) | `SourceHanSansSC-Regular.otf`、`SourceHanSansSC-Bold.otf` |
| 仓库品牌素材 [Inter 4.001](../brand/digital-banner/fonts/Inter.ttf) · [许可](../brand/digital-banner/fonts/Inter-OFL.txt) | `Inter-400.ttf`、`Inter-500.ttf`、`Inter-700.ttf` |
| [微软 Cascadia Code v2407.24](https://github.com/microsoft/cascadia-code/releases/tag/v2407.24) 的静态 TTF | `CascadiaCode-Regular.ttf` |

将思源黑体与 Cascadia Code 文件放入字体目录。Inter 使用仓库内的可变字体，固定光学尺寸 `opsz=14`，用 FontTools 生成三份静态字重。以下命令在仓库根目录运行，`python` 指向安装了绘图依赖的解释器。若设置了 `FIGURE_FONT_DIR`，同步调整输出路径。

```sh
python -m fontTools.varLib.instancer docs/assets/brand/digital-banner/fonts/Inter.ttf opsz=14 wght=400 --update-name-table -o .local/figure-fonts/Inter-400.ttf
python -m fontTools.varLib.instancer docs/assets/brand/digital-banner/fonts/Inter.ttf opsz=14 wght=500 --update-name-table -o .local/figure-fonts/Inter-500.ttf
python -m fontTools.varLib.instancer docs/assets/brand/digital-banner/fonts/Inter.ttf opsz=14 wght=700 --update-name-table -o .local/figure-fonts/Inter-700.ttf
```

`02` 组的绘图脚本通过 `canvas(..., legacy=True)` 保留旧版排版。全量生成时还需准备旧版字体。可分别用 `FIGURE_TITLE_CHINESE_FONT`、`FIGURE_CHINESE_FONT`、`FIGURE_ENGLISH_FONT` 指定华文中宋、微软雅黑和原英文等宽字体的文件路径。

仅使用有权使用的字体。新下载的字体与生成的静态字重保留在本地。SVG 将文字导出为路径，修改文字需回到源码。
