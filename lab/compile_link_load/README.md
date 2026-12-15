# 编译、链接与装载

本**支撑性技术专题**从一个小型 Linux C 程序出发，追踪源码怎样变成 ELF 目标文件，多个目标文件怎样链接，以及可执行文件和共享库怎样装入进程。最后把同一套分析方法用到 Ascend C Hello World，查看 Host 可执行文件和内嵌的 Device 数据。

## 实验顺序

1. [从 C 源码到 ELF 目标文件](report/01_obj_from_src_to_elf.md) · 拆开 GCC 构建步骤，确认哪一步首次生成 ELF。
2. [节表与符号表](report/02_sections_and_symbols.md) · 在目标文件中定位 `bias` 的初值和 `main` 的机器码。
3. [链接与重定位](report/03_link_and_relocation.md) · 追踪跨文件的函数调用和变量引用，看链接器如何修补它们。
4. [普通可执行文件、PIE 与共享库](report/04_pie_and_shared_libs.md) · 对照构建选项和 ELF 字段，辨认三类产物。
5. [从链接到运行](report/05_from_link_to_load.md) · 用程序头理解节与加载段的关系，再核对动态库依赖和运行时符号绑定。
6. [回到 Ascend C Hello World](report/06_back_to_ascend_c_hello_world.md) · 从毕昇的构建命令追到 `hello_world.cpp.o` 和 `demo`，沿重定位定位内嵌设备数据。

示例源码在 `src/`，本地实验产物放在 `results/`。普通 C 实验使用 Linux、GCC 和 GNU Binutils。读反汇编时可查阅 [x86-64 汇编速查](report/appendix_x86_64_asm.md)。

## 主线概要

本系列从一个 C 程序出发，最后回到 Ascend C Hello World。各篇入口见[专题目录](../README.md)。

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
    H -->|"复用 ELF 分析方法"| I["06 回到 Ascend C Hello World"]
    I --> J["核对 Host ELF 类型与动态依赖"]
    I --> K["沿重定位找到内嵌的 .aicore_binary"]
```
