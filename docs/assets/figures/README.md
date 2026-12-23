# 文档插图规范与生成流程

本目录统一维护草稿与定稿的插图：plans 保存逐篇规划，src 保存绘图代码，gen 保存同名 PNG／SVG。正文定稿时共用同一套材料；实验设计、原始数据和结果分析保留在 lab。本目录保存自绘与外部参考插图，品牌横幅与标识归入 [brand](../brand/README.md)。

# 逐篇插图规划

| 篇次 | 规划入口 | 当前范围 |
| --- | --- | --- |
| 01 | [Hello World](plans/01-hello-world.md) | 六张插图，涵盖异构执行、构建产物、指令映射与向量加尾块 |
| 02 | [硬件数据流](plans/02-hardware-dataflow.md) | 当前正文图 1—7，架构来源与图注待核对项 |
| 04 | [Tiling](plans/04-tiling.md) | 接收原 02 图 8，作为容量说明候选素材 |
| 09 | [Matmul](plans/09-matmul.md) | 接收原 02 图 9—10，说明输出块、重读和部分和 |
| 11 | [Roofline](plans/11-roofline.md) | 接收原 02 图 11 与尚未生成的图 12 设计 |

只为已有具体图示设计建立规划，不按 16 篇目录预建空文件。每篇的图号、正文位置、画法、来源、证据边界和生成记录放入 plans，本页只维护共用规范与流程。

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

1. 在 plans 明确图示要回答的问题、正文位置、证据和来源边界，再确定图号与脚本。
2. 在 src 编写或修改绘图代码，使用固定依赖与明确字体，不以图片生成结果替代实验数据。
3. 重新生成 PNG／SVG，逐张检查文字、图形和技术语义，更新规划中的文件入口与状态。
4. 核对正文引用、图注和手机预览。代码只检查文字是否超出画布，不能替代遮挡检查、技术审核和来源审核。平台适配可另做分页图卡，不能为缩小版面删去关键单位、证据和限制，也不把内部导出尺寸当作平台上传要求。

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

方案 A 是新图的默认排版。第 01 篇六张图已采用这套规范。字体目录默认为 `.local/figure-fonts/`，可通过 `FIGURE_FONT_DIR` 指向包含下列六个文件的目录。主题会检查文件是否齐全，缺失时列出文件名并停止生成。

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

第 02 篇的现有脚本通过 `canvas(..., legacy=True)` 保留旧版排版。全量生成时还需准备旧版字体。可分别用 `FIGURE_TITLE_CHINESE_FONT`、`FIGURE_CHINESE_FONT`、`FIGURE_ENGLISH_FONT` 指定华文中宋、微软雅黑和原英文等宽字体的文件路径。

仅使用有权使用的字体。新下载的字体与生成的静态字重保留在本地。SVG 将文字导出为路径，修改文字需回到源码。

每篇规划保留作者／上游、原始链接与固定版本、适用授权、改绘内容、原数据或计算过程、生成命令、引用篇章及实际生成环境。源代码、PNG 与 SVG 一并版本管理；绘图不改写 lab 中的原始实验数据。旧图的对照、来源和历史记录随所属篇章归档，不在本页重复维护；保留记录不代表许可或技术审核已经通过。来源不明、未授权或含私人信息的素材先留本地，不进入公开图包；不自行选择许可证或扩大上游授权。
