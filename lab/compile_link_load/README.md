# 编译、链接与装载

这是 AI Kernel 101 的基础支撑专题，共五部分。实验从一个小型 Linux C 程序出发，追踪源码怎样变成 ELF 目标文件、多个目标文件怎样链接，以及可执行文件和共享库怎样装入进程。

## 实验顺序

1. [从 C 源码到 ELF 目标文件](report/01_obj_from_src_to_elf.md) · 拆开 GCC 构建步骤，确认哪一步首次生成 ELF。
2. [节表与符号表](report/02_sections_and_symbols.md) · 在目标文件中定位 `bias` 的初值和 `main` 的机器码。
3. [链接与重定位](report/03_link_and_relocation.md) · 追踪跨文件的函数调用和变量引用，看链接器如何修补它们。
4. [普通可执行文件、PIE 与共享库](report/04_pie_and_shared_libs.md) · 对照构建选项和 ELF 字段，辨认三类产物。
5. [从链接到运行](report/05_from_link_to_load.md) · 用程序头理解节与加载段的关系，再核对动态库依赖和运行时符号绑定。

示例源码在 `src/`，本地实验产物放在 `results/`。普通 C 实验使用 Linux、GCC 和 GNU Binutils。读反汇编时可查阅 [x86-64 汇编速查](report/appendix_x86_64_asm.md)。

## 主线概要

```mermaid
flowchart TD
    A["01 从 C 源码到 ELF 目标文件"]
    A -->|"对比分步构建与 gcc -c 生成的 .o"| B["02 节表与符号表"]
    B -->|"用 Ndx 找到节，用 Off + Value 定位字节"| C["03 链接与重定位"]
    C -->|"合并各节，按重定位记录修补跨文件引用"| D["04 对比三类链接产物"]
    D -->|"-no-pie"| E["普通可执行文件（ET_EXEC）"]
    D -->|"-fPIE 与 -pie"| F["PIE（ET_DYN）"]
    D -->|"-fPIC 与 -shared"| G["共享库（ET_DYN）"]
    E -->|"对照 LOAD 段"| H["05 从链接到运行"]
    F -->|"观察主程序装载"| H
    G -->|"追踪库搜索与符号绑定"| H
```

项目中的应用实例见 [Ascend C Hello World 的 NPU 构建与产物分析](../hello_world/report/npu-build-hello-world-analysis.md)。
