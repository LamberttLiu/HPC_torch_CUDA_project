---
creat_time: 2026-11-29
last_edit_time: 2026-12-16
description: 用同一组 C 源码构建普通可执行文件、PIE 和共享库，并用 ELF 字段区分三者。
---
# 第 4 部分：普通可执行文件、PIE 与共享库

[第 3 部分](03_link_and_relocation.md)用 `link_main.c` 和 `provider.c` 构建了普通可执行文件 `app-exec`。这一部分继续实验，比较三种链接产物的 ELF 字段。

先对齐本节高频出现的两个缩写：

- **PIC（Position-Independent Code，位置无关代码）**：指令和寻址不依赖固定内存地址，因此被加载到虚拟内存的任意位置都能正常运行，是共享库（`.so`）的基础。
- **PIE（Position-Independent Executable，位置无关可执行文件）**：把位置无关机制用到**主程序可执行文件**上，让程序每次启动时都能被加载到随机基址（配合地址空间布局随机化 ASLR）；相对地，[第 3 部分](03_link_and_relocation.md) 用 `-fno-pie` / `-no-pie` 构建的 `app-exec` 则是装载地址固定的普通可执行文件。

## 显式控制代码生成和链接

在仓库根目录下进入 `lab/compile_link_load/results/link_test`。这一节复用第 3 部分在该目录准备的源码及其生成的 `main.o` 和 `app-exec`。如果缺少这些文件，先按第 3 部分的步骤生成，再在这个目录构建 PIE 和共享库。

```bash
gcc -O0 -fPIE -fno-common -c link_main.c -o main.pie.o
gcc -O0 -fPIE -fno-common -c provider.c -o provider.pie.o
gcc -pie main.pie.o provider.pie.o -o app-pie

gcc -O0 -fPIC -fno-common -c provider.c -o provider.pic.o
gcc -shared provider.pic.o -o libprovider.so

./app-pie
printf 'PIE exit status: %s\n' "$?"
```

> [!TIP]
> **编译选项与链接选项分别管什么？**
>
> 这里的构建分成两步：
>
> **1. 编译（`gcc -c`）** 以 `.c` 源文件为输入、产出 `.o` 目标文件；
>
> **2. 链接**以上一步的 `.o` 为输入、产出最终 ELF 产物。
>
> | 阶段 | 输入 → 输出     | 选项                                 | 作用与区别                                                                                                                                    |
> | ---- | ---------------- | ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------- |
> | 编译 | `.c` → `.o` | `-fno-pie`                         | 按固定装载地址生成 `.o`，搭配 `-no-pie` 链接成普通可执行文件。                                                                            |
> | 编译 | `.c` → `.o` | `-fPIE`                            | 生成位置无关代码（主程序整体基址可随机化，但假定自身全局符号不被外部覆盖，仍可直接相对寻址），搭配 `-pie` 链接成 PIE。                      |
> | 编译 | `.c` → `.o` | `-fPIC`                            | 生成完全位置无关代码（PIC，全局符号通过全局偏移表 GOT 间接寻址，以兼容共享库的符号覆盖与任意地址加载规则），搭配 `-shared` 链接成 `.so`。 |
> | 链接 | `.o` → ELF    | `-no-pie` / `-pie` / `-shared` | 分别把 `.o` 链接成普通可执行文件、位置无关可执行文件（PIE）、共享库（`.so`）。                                                            |

关于 `-fPIE` 与 `-fPIC` 为什么在编译期分开以及能否混用，见文末最后一节的延伸验证。

## 文件类型

先查看这六个文件的文件类型：

```bash
$ file main.o main.pie.o provider.pic.o app-exec app-pie libprovider.so
main.o:         ELF 64-bit LSB relocatable, x86-64, version 1 (SYSV), not stripped
main.pie.o:     ELF 64-bit LSB relocatable, x86-64, version 1 (SYSV), not stripped
provider.pic.o: ELF 64-bit LSB relocatable, x86-64, version 1 (SYSV), not stripped
app-exec:       ELF 64-bit LSB executable, x86-64, version 1 (SYSV), dynamically linked, interpreter /lib64/ld-linux-x86-64.so.2, BuildID[sha1]=8bbec7fc1085956c311b8efaa3daa963021131b4, for GNU/Linux 3.2.0, not stripped
app-pie:        ELF 64-bit LSB pie executable, x86-64, version 1 (SYSV), dynamically linked, interpreter /lib64/ld-linux-x86-64.so.2, BuildID[sha1]=09fa521f354ba946e984cc12ab12f0c99631f681, for GNU/Linux 3.2.0, not stripped
libprovider.so: ELF 64-bit LSB shared object, x86-64, version 1 (SYSV), dynamically linked, BuildID[sha1]=3229a6672842a5e6138016f3a08c814d24d57051, not stripped
```

`file` 先给出分类：三个 `.o` 都是 `relocatable`，三个链接产物分别是 `executable`、`pie executable` 和 `shared object`。接下来用 `readelf` 按下面三步漏斗，把 ELF 文件里支撑这些判断的字段逐一筛出来：

```mermaid
flowchart TD
    ALL["6 份构建产物（3 个 .o + app-exec + app-pie + libprovider.so）"]
    S1["第 1 步 · ELF 头（readelf -h）：看 Type（e_type）"]
    R1["ET_REL → 3 个未链接的 .o"]
    R2["ET_EXEC → 普通可执行文件 app-exec"]
    DYN["ET_DYN → app-pie 与 libprovider.so（同为 DYN，继续筛）"]
    S2["第 2 步 · 程序头表（readelf -l）：看 INTERP、Entry 与首个 LOAD"]
    R3["无 INTERP、Entry = 0x0 → 共享库 libprovider.so"]
    S3["第 3 步 · 动态节（readelf -d）：看 FLAGS_1 中的 PIE 标记"]
    R4["有 INTERP、有 FLAGS_1: PIE → PIE 可执行文件 app-pie"]

    ALL --> S1
    S1 --> R1
    S1 --> R2
    S1 --> DYN
    DYN --> S2
    S2 --> R3
    S2 --> S3
    S3 --> R4
```

## 第 1 步：看 ELF 头（readelf -h）

### 1. 普通目标文件 `main.o`（`-fno-pie`）

查看普通编译生成的 `main.o`，确认它由 `link_main.c` 经 `-fno-pie` 编译而来，仍处于没有程序头的 `ET_REL` 状态。

```mermaid
flowchart LR
    A["初始状态: link_main.c (C 源文件)"] -->|"gcc -fno-pie -c"| B["结束状态: main.o (ET_REL, 程序头=0)"]
```

```bash
$ readelf -h main.o
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          0 (bytes into file)
  Start of section headers:          672 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           0 (bytes)
  Number of program headers:         0
  Size of section headers:           64 (bytes)
  Number of section headers:         14
  Section header string table index: 13
```

### 2. PIE 目标文件 `main.pie.o`（`-fPIE`）

查看为 PIE 编译的 `main.pie.o`，确认它同样只是 `link_main.c` 经 `-fPIE` 编译得到的 `ET_REL` 目标文件，尚未生成程序头。

```mermaid
flowchart LR
    A["初始状态: link_main.c (C 源文件)"] -->|"gcc -fPIE -c"| B["结束状态: main.pie.o (ET_REL, 程序头=0)"]
```

```bash
$ readelf -h main.pie.o
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          0 (bytes into file)
  Start of section headers:          680 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           0 (bytes)
  Number of program headers:         0
  Size of section headers:           64 (bytes)
  Number of section headers:         15
  Section header string table index: 14
```

### 3. PIC 目标文件 `provider.pic.o`（`-fPIC`）

查看为共享库编译的 `provider.pic.o`，确认它由 `provider.c` 经 `-fPIC` 编译生成，依旧停留在 `ET_REL` 目标文件阶段。

```mermaid
flowchart LR
    A["初始状态: provider.c (C 源文件)"] -->|"gcc -fPIC -c"| B["结束状态: provider.pic.o (ET_REL, 程序头=0)"]
```

```bash
$ readelf -h provider.pic.o
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          0 (bytes into file)
  Start of section headers:          816 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           0 (bytes)
  Number of program headers:         0
  Size of section headers:           64 (bytes)
  Number of section headers:         13
  Section header string table index: 12
```

### 4. 普通可执行文件 `app-exec`（`-no-pie`）

查看普通可执行文件 `app-exec`，确认两个 `.o` 经 `-no-pie` 链接后已合并为带有固定入口（`0x401020`）的 `ET_EXEC` 可执行文件。

```mermaid
flowchart LR
    A["初始状态: main.o + provider.o (ET_REL)"] -->|"gcc -no-pie"| B["结束状态: app-exec (ET_EXEC, 入口 0x401020)"]
```

```bash
$ readelf -h app-exec
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              EXEC (Executable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x401020
  Start of program headers:          64 (bytes into file)
  Start of section headers:          14024 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           56 (bytes)
  Number of program headers:         13
  Size of section headers:           64 (bytes)
  Number of section headers:         28
  Section header string table index: 27
```

### 5. 位置无关可执行文件 `app-pie`（`-pie`）

查看位置无关可执行文件 `app-pie`，确认两个 `.o` 经 `-pie` 链接后变成了入口为相对偏移（`0x1040`）的 `ET_DYN` 文件。

```mermaid
flowchart LR
    A["初始状态: main.pie.o + provider.pie.o (ET_REL)"] -->|"gcc -pie"| B["结束状态: app-pie (ET_DYN PIE, 入口 0x1040)"]
```

```bash
$ readelf -h app-pie
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              DYN (Position-Independent Executable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x1040
  Start of program headers:          64 (bytes into file)
  Start of section headers:          14128 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           56 (bytes)
  Number of program headers:         13
  Size of section headers:           64 (bytes)
  Number of section headers:         29
  Section header string table index: 28
```

### 6. 共享库 `libprovider.so`（`-shared`）

查看共享库 `libprovider.so`，确认 `provider.pic.o` 经 `-shared` 链接后成了没有程序入口（`0x0`）的 `ET_DYN` 共享库。

```mermaid
flowchart LR
    A["初始状态: provider.pic.o (ET_REL)"] -->|"gcc -shared"| B["结束状态: libprovider.so (ET_DYN 共享库, 入口 0x0)"]
```

```bash
$ readelf -h libprovider.so
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              DYN (Shared object file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          64 (bytes into file)
  Start of section headers:          13608 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           56 (bytes)
  Number of program headers:         11
  Size of section headers:           64 (bytes)
  Number of section headers:         25
  Section header string table index: 24
```

### 汇总

把上面 6 个文件的 ELF 头关键信息与特征对照汇总如下：

| 文件               | 文件类型           | ELF `Type`（`e_type`） | 入口地址（`Entry`） | 程序头数量 | 节数量 | 核心特征                                                                 |
| ------------------ | ------------------ | -------------------------- | --------------------- | ---------: | -----: | ------------------------------------------------------------------------ |
| `main.o`         | `relocatable`    | `REL`（`ET_REL`）      | `0x0`               |      `0` | `14` | `-fno-pie` 编译的未链接目标文件，供 `-no-pie` 链接                   |
| `main.pie.o`     | `relocatable`    | `REL`（`ET_REL`）      | `0x0`               |      `0` | `15` | `-fPIE` 编译的未链接目标文件，供 `-pie` 链接                         |
| `provider.pic.o` | `relocatable`    | `REL`（`ET_REL`）      | `0x0`               |      `0` | `13` | `-fPIC` 编译的未链接目标文件，供 `-shared` 链接                      |
| `app-exec`       | `executable`     | `EXEC`（`ET_EXEC`）    | `0x401020`          |     `13` | `28` | 普通可执行文件，入口固定为绝对地址 `0x401020`                          |
| `app-pie`        | `pie executable` | `DYN`（`ET_DYN`）      | `0x1040`            |     `13` | `29` | 位置无关可执行文件（PIE），底层 `e_type` 为 `ET_DYN`，入口为相对偏移 |
| `libprovider.so` | `shared object`  | `DYN`（`ET_DYN`）      | `0x0`               |     `11` | `25` | 共享库，底层同样是 `ET_DYN`，无固定程序入口                            |

从表里可以看到两条规律：

- 三个 `.o` 的 `Type` 全是 `ET_REL`、程序头数量都是 `0`，说明 `-fno-pie` / `-fPIE` / `-fPIC` 只影响编译时生成的指令与节内容，文件仍停留在目标文件阶段；
- 三个链接产物则都有程序头，但 `app-pie` 和 `libprovider.so` 在 ELF 头里的 `e_type` 都是 `ET_DYN`（`readelf` 括号里的区分提示还要结合其他字段来确认），下面继续查看程序头和动态表来区分它们。

## 第 2 步：看程序头表（`readelf -l`）

第 1 步已经把 3 个 `.o`（`ET_REL`）和 `app-exec`（`ET_EXEC`）筛了出来，但 `app-pie` 与 `libprovider.so` 在 ELF 头里都是 `ET_DYN`。这一步用 `readelf -W -l` 查看**程序头表**（Program Header Table，又称段表，面向加载器的段视图），只盯住三个判别字段：**有没有 `INTERP`**、**`Entry` 入口地址**、以及**首个 `LOAD` 段的 `VirtAddr`**（下述回显省略重复的 `NOTE` / `GNU_*` 辅助段）：

```bash
$ readelf -W -l app-exec
Elf file type is EXEC (Executable file)
Entry point 0x401020                                                                     <=== 固定绝对入口
There are 13 program headers, starting at offset 64
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  PHDR           0x000040 0x0000000000400040 0x0000000000400040 0x0002d8 0x0002d8 R   0x8
  INTERP         0x000318 0x0000000000400318 0x0000000000400318 0x00001c 0x00001c R   0x1  <=== 有动态链接器，可独立启动
      [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
  LOAD           0x000000 0x0000000000400000 0x0000000000400000 0x0004a8 0x0004a8 R   0x1000 <=== 首个 LOAD 固定 0x400000
  LOAD           0x001000 0x0000000000401000 0x0000000000401000 0x000169 0x000169 R E 0x1000
  LOAD           0x002000 0x0000000000402000 0x0000000000402000 0x0000dc 0x0000dc R   0x1000
  LOAD           0x002e38 0x0000000000403e38 0x0000000000403e38 0x0001e4 0x0001f0 RW  0x1000
  DYNAMIC        0x002e48 0x0000000000403e48 0x0000000000403e48 0x000190 0x000190 RW  0x8
  # ...
 Section to Segment mapping (R E 代码段):
   03     .init .text .fini

$ readelf -W -l app-pie
Elf file type is DYN (Position-Independent Executable file)
Entry point 0x1040                                                                       <=== 相对基址入口
There are 13 program headers, starting at offset 64
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  PHDR           0x000040 0x0000000000000040 0x0000000000000040 0x0002d8 0x0002d8 R   0x8
  INTERP         0x000318 0x0000000000000318 0x0000000000000318 0x00001c 0x00001c R   0x1  <=== 有动态链接器，可独立启动
      [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x000608 0x000608 R   0x1000 <=== 首个 LOAD 相对偏移 0x0
  LOAD           0x001000 0x0000000000001000 0x0000000000001000 0x00018d 0x00018d R E 0x1000
  LOAD           0x002000 0x0000000000002000 0x0000000000002000 0x000114 0x000114 R   0x1000
  LOAD           0x002df0 0x0000000000003df0 0x0000000000003df0 0x00022c 0x000238 RW  0x1000
  DYNAMIC        0x002e00 0x0000000000003e00 0x0000000000003e00 0x0001c0 0x0001c0 RW  0x8
  # ...
 Section to Segment mapping (R E 代码段):
   03     .init .plt .plt.got .text .fini

$ readelf -W -l libprovider.so
Elf file type is DYN (Shared object file)
Entry point 0x0                                                                          <=== 无主程序入口
There are 11 program headers, starting at offset 64                                      <=== 无 PHDR 与 INTERP
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x000520 0x000520 R   0x1000 <=== 首个 LOAD 相对偏移 0x0
  LOAD           0x001000 0x0000000000001000 0x0000000000001000 0x000149 0x000149 R E 0x1000
  LOAD           0x002000 0x0000000000002000 0x0000000000002000 0x0000cc 0x0000cc R   0x1000
  LOAD           0x002e58 0x0000000000003e58 0x0000000000003e58 0x0001b4 0x0001c0 RW  0x1000
  DYNAMIC        0x002e68 0x0000000000003e68 0x0000000000003e68 0x000150 0x000150 RW  0x8
  # ...
 Section to Segment mapping (R E 代码段):
   01     .init .plt .plt.got .text .fini
```

把这步筛出来的差异压成一张对照表：

| 判别字段               | `app-exec`（普通可执行）       | `app-pie`（PIE 可执行）                | `libprovider.so`（共享库）               |
| ---------------------- | -------------------------------- | ---------------------------------------- | ------------------------------------------ |
| 程序头数与 `INTERP`  | 13 个，有 `PHDR` 与 `INTERP` | 13 个，有 `PHDR` 与 `INTERP`         | 11 个，**无** `PHDR` 与 `INTERP` |
| 首个 `LOAD VirtAddr` | 固定绝对地址 `0x400000`        | 相对偏移 `0x0`（支持 ASLR）            | 相对偏移 `0x0`（加载到任意地址）         |
| 入口地址 `Entry`     | 固定 `0x401020`                | 相对偏移 `0x1040`（基址 + `0x1040`） | `0x0`（只能被加载，不能独立启动）        |
| `R E` 代码段构成     | `.init .text .fini`            | `.init .plt .plt.got .text .fini`      | `.init .plt .plt.got .text .fini`        |

这一步已经能把三者明显拉开：**`INTERP` + 非零 `Entry`** 筛出不能独立启动的共享库 `libprovider.so`，**首个 `LOAD` 是 `0x400000` 还是 `0x0`** 区分了固定装载和位置无关装载。不过在真实系统里，极少数共享库（如 `libc.so.6`）也会自带 `INTERP` 以支持直接运行打印版本——要给 `app-pie` 盖上最终身份戳，并核对位置无关带来的重定位代价，接着看第 3 步的动态节 `.dynamic`。

> [!NOTE]
> **概念速查：Section（节）vs Segment（段）**
>
> - **Section（节，`readelf -S`）** 面向构建期链接器，按语义细拆（`.text`、`.data`、`.symtab` 等），`.o` 和链接产物都有；节表本身不进入运行内存。
> - **Segment（段，`readelf -l`）** 面向内核与动态链接器，只出现在链接产物中，按 4 KB 页访问权限（`R`、`R E`、`RW`）打包同类节，并允许 `INTERP`、`DYNAMIC`、`GNU_RELRO` 等功能窗口重叠框选同一块字节。
> - 4 个 `LOAD` 段如何配合 4 KB 页对齐、`GNU_RELRO` 与 `.bss` 补零工作，见 [第 5 部分](05_from_link_to_load.md)。

## 第 3 步：看动态节 `.dynamic`（`readelf -d`）

`.dynamic` 是静态链接器写给运行时动态链接器（`ld-linux`）的 `Tag -> Value` 配置清单，由上一步的 `DYNAMIC` 段指向并随 `LOAD` 段映入内存。这一步用 `readelf -W -d` 对比三份产物，专门核对两件事：**谁带 `PIE` 身份标记**，以及**位置无关是否带来了更多动态重定位**（下述回显省略 `INIT_ARRAYSZ`、`SYMENT`、`VERNEED` 等常规条目）：

```bash
$ readelf -W -d app-exec
Dynamic section at offset 0x2e48 contains 20 entries:
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x000000000000000c (INIT)               0x401000                    <=== 固定绝对地址
 # ...
 0x0000000000000007 (RELA)               0x400478
 0x0000000000000008 (RELASZ)             48 (bytes)                  <=== 仅 2 条重定位（48 / 24），无 RELACOUNT
 0x0000000000000009 (RELAENT)            24 (bytes)
 0x0000000000000000 (NULL)               0x0

$ readelf -W -d app-pie
Dynamic section at offset 0x2e00 contains 24 entries:
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x000000000000000c (INIT)               0x1000                      <=== 相对偏移
 # ...
 0x0000000000000007 (RELA)               0x530
 0x0000000000000008 (RELASZ)             216 (bytes)                 <=== 9 条重定位（216 / 24）
 0x0000000000000009 (RELAENT)            24 (bytes)
 0x000000000000001e (FLAGS)              BIND_NOW
 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE              <=== 最终身份戳：DF_1_PIE
 0x000000006ffffff9 (RELACOUNT)          4                           <=== 含 4 条按基址修补的相对重定位
 0x0000000000000000 (NULL)               0x0

$ readelf -W -d libprovider.so
Dynamic section at offset 0x2e68 contains 17 entries:
 0x000000000000000c (INIT)               0x1000                      <=== 相对偏移，无 NEEDED
 # ...
 0x0000000000000007 (RELA)               0x448
 0x0000000000000008 (RELASZ)             216 (bytes)                 <=== 9 条重定位（216 / 24），无 PIE 标记
 0x0000000000000009 (RELAENT)            24 (bytes)
 0x000000006ffffff9 (RELACOUNT)          3                           <=== 含 3 条按基址修补的相对重定位
 0x0000000000000000 (NULL)               0x0
```

两项核对全部落地：

1. **身份戳与依赖**：三份产物都有 `.dynamic`；`app-exec` 和 `app-pie` 都有 `NEEDED [libc.so.6]`，说明主程序默认动态依赖 libc；三者里**只有 `app-pie` 带有 `FLAGS_1: NOW PIE`**（对应标准标记 `DF_1_PIE`）。
2. **位置无关的重定位代价**：`app-exec` 表内全为 `0x40xxxx` 固定地址，`RELASZ` 仅 `48` 字节（2 条）且无 `RELACOUNT`；而支持任意基址装载的 `app-pie` 与 `libprovider.so` 表内均为相对偏移，`RELASZ` 增至 `216` 字节（9 条），并分别多出 `RELACOUNT = 4` 与 `3` 条按装载基址修补的相对重定位。

### 三步汇总：辨认三类链接产物

| 链接产物           | 链接选项    | 第 1 步：`Type` | 第 2 步：`INTERP` / 首个 `LOAD` | 第 3 步：`FLAGS_1` (`PIE`) / `RELASZ`       | 最终判断                  |
| ------------------ | ----------- | ----------------- | ----------------------------------- | ------------------------------------------------- | ------------------------- |
| `app-exec`       | `-no-pie` | `ET_EXEC`       | 有 / 固定 `0x400000`              | 无 / `48 B`（2 条）                             | 普通动态链接可执行文件    |
| `app-pie`        | `-pie`    | `ET_DYN`        | 有 / 相对 `0x0`                   | **有** / `216 B`（9 条，`RELACOUNT=4`） | PIE（位置无关可执行文件） |
| `libprovider.so` | `-shared` | `ET_DYN`        | 无 / 相对 `0x0`                   | 无 / `216 B`（9 条，`RELACOUNT=3`）           | 共享库                    |

实际排查陌生 ELF 文件时就按这套口诀走：**先看 `Type` 区分 `.o` 和链接产物；遇到 `ET_DYN`，再结合 `INTERP` 与 `FLAGS_1` 中的 `PIE` 标记判定它是 PIE 还是共享库。**

## 延伸验证：为什么编译期还要区分 `-fPIE` 与 `-fPIC`？

到这里三类产物已经能靠 ELF 字段分清。不过回头看开头构建命令，会自然冒出一个问题：**既然 `app-pie` 和 `libprovider.so` 底层都是位置无关的 `ET_DYN`，编译期为什么还要分成 `-fPIE` 和 `-fPIC`？两者能混用吗？**

拆开**编译阶段**和**链接阶段**看，两者的真实关系是：**编译期代码生成单向包含（`PIC ⊃ PIE`），链接期产物形态二选一互斥**。

```text
Compile stage (.c -> .o): Code-gen scope is nested (one-way compatible)
+-------------------------------------------------------------------+
| -fPIC (full PIC: globals via GOT, supports symbol interposition)  |
|   -> works for BOTH `gcc -shared` (.so) AND `gcc -pie` (PIE)      |
|                                                                   |
|   +-----------------------------------------------------------+   |
|   | -fPIE (main-program PIC: local globals via %rip-relative) |   |
|   |   -> works ONLY for `gcc -pie`, NOT for `gcc -shared`     |   |
|   +-----------------------------------------------------------+   |
+-------------------------------------------------------------------+

Link stage (.o -> ELF): Target output is mutually exclusive
  * gcc -shared  ---> shared library (.so): no INTERP, Entry = 0x0
  * gcc -pie     ---> PIE executable      : has INTERP, Entry -> _start, FLAGS_1: PIE
```

| 阶段与选项                                | 全局符号寻址假设                                                 | 能否进 `gcc -shared` | 能否进 `gcc -pie`                                          |
| ----------------------------------------- | ---------------------------------------------------------------- | ---------------------- | ------------------------------------------------------------ |
| 编译 `-fPIC`（需显式指定）              | 允许全局符号在运行时被外部覆盖，经 GOT 间接寻址                  | **可以**         | **可以**（向下兼容，静态库 `.a` 常统一用 `-fPIC`） |
| 编译 `-fPIE`（默认 PIE 发行版默认启用） | 假定代码只进主程序，自有全局符号不被覆盖，直接 `%rip` 相对寻址 | **不行**         | **可以**                                               |
| 链接 `-shared` vs `-pie`              | 分别决定产出共享库还是带 `INTERP` + `DF_1_PIE` 的主程序      | `-shared` → `.so` | `-pie` → PIE                                              |

在 `lab/compile_link_load/results/link_test` 下复用已生成的 `main.pie.o`、`provider.pie.o` 和 `provider.pic.o`，用四条命令直接实测上述关系（输出到独立文件名，不覆盖后续第 5 部分要用的 `app-pie` 和 `libprovider.so`）：

```bash
cd lab/compile_link_load/results/link_test

# 1. 核对当前 GCC 是否默认开启 PIE
gcc -v 2>&1 | grep -o -- '--enable-default-pie'

# 2. 对照 -fPIE 与 -fPIC 目标文件对同一组全局变量（bias / scratch）生成的重定位类型
readelf -W -r provider.pie.o provider.pic.o

# 3. 正向兼容验证：把 -fPIC 编出的 provider.pic.o 链接进 PIE 主程序
gcc -pie main.pie.o provider.pic.o -o app-pie-from-pic
./app-pie-from-pic
printf 'PIC-into-PIE exit status: %s\n' "$?"

# 4. 反向不兼容验证：把 -fPIE 编出的 provider.pie.o 拿去链接共享库
gcc -shared provider.pie.o -o libprovider-from-pie.so
printf 'PIE-into-shared link exit status: %s\n' "$?"
```

回显如下：

```bash
$ gcc -v 2>&1 | grep -o -- '--enable-default-pie'
--enable-default-pie

$ readelf -W -r provider.pie.o provider.pic.o

File: provider.pie.o

Relocation section '.rela.text' at offset 0x1f0 contains 4 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
000000000000000a  0000000500000002 R_X86_64_PC32          0000000000000000 scratch - 4
0000000000000010  0000000400000002 R_X86_64_PC32          0000000000000000 bias - 4
0000000000000018  0000000500000002 R_X86_64_PC32          0000000000000000 scratch - 4
000000000000002e  0000000500000002 R_X86_64_PC32          0000000000000000 scratch - 4

Relocation section '.rela.eh_frame' at offset 0x250 contains 2 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000020  0000000200000002 R_X86_64_PC32          0000000000000000 .text + 0
0000000000000040  0000000200000002 R_X86_64_PC32          0000000000000000 .text + 1f

File: provider.pic.o

Relocation section '.rela.text' at offset 0x230 contains 4 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
000000000000000b  000000050000002a R_X86_64_REX_GOTPCRELX 0000000000000000 scratch - 4
0000000000000014  000000040000002a R_X86_64_REX_GOTPCRELX 0000000000000000 bias - 4
000000000000001f  000000050000002a R_X86_64_REX_GOTPCRELX 0000000000000000 scratch - 4
0000000000000038  000000050000002a R_X86_64_REX_GOTPCRELX 0000000000000000 scratch - 4

Relocation section '.rela.eh_frame' at offset 0x290 contains 2 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000020  0000000200000002 R_X86_64_PC32          0000000000000000 .text + 0
0000000000000040  0000000200000002 R_X86_64_PC32          0000000000000000 .text + 28

$ printf 'PIC-into-PIE exit status: %s\n' "$?"
PIC-into-PIE exit status: 0

$ gcc -shared provider.pie.o -o libprovider-from-pie.so
/usr/bin/ld: provider.pie.o: warning: relocation against `scratch' in read-only section `.text'
/usr/bin/ld: provider.pie.o: relocation R_X86_64_PC32 against symbol `scratch' can not be used when making a shared object; recompile with -fPIC
/usr/bin/ld: final link failed: bad value
collect2: error: ld returned 1 exit status

$ printf 'PIE-into-shared link exit status: %s\n' "$?"
PIE-into-shared link exit status: 1
```

四步实测全部与上表吻合：

1. **默认开关实证（命令 1）**：打印出 `--enable-default-pie`，证实实验环境的 GCC 默认启用 PIE（因此编固定地址 `app-exec` 必须显式加 `-fno-pie -no-pie`，编共享库仍须显式指定 `-fPIC -shared`）。
2. **重定位类型与指令体积差异（命令 2）**：`-fPIE`（`provider.pie.o`）访问 `scratch` 和 `bias` 生成 4 条 `R_X86_64_PC32` 直接 `%rip` 相对寻址；`-fPIC`（`provider.pic.o`）全部变为 4 条 `R_X86_64_REX_GOTPCRELX` 经 GOT 间接寻址（从 `.rela.eh_frame` 第 2 条也可旁证，多一层 GOT 寻址使前一个函数 `update_scratch` 由 `0x1f` 增至 `0x28`）。
3. **`-fPIC` 向下兼容 `-pie`（命令 3）**：`provider.pic.o` 链入 PIE 主程序生成 `app-pie-from-pic`，运行退出码为 `0`。
4. **`-fPIE` 不能用于 `-shared`（命令 4）**：`provider.pie.o` 链接共享库直接失败（退出码 `1`），链接器明确拒绝只读 `.text` 中对 `scratch` 的 `R_X86_64_PC32` 重定位并要求 `recompile with -fPIC`——因为共享库的全局符号默认允许运行时被外部覆盖，不能在只读代码段里写死相对偏移，必须经可写的 GOT 间接访问。

[第 5 部分](05_from_link_to_load.md)再用这里构建好的 `libprovider.so` 实验动态链接和进程加载。

## 参考链接

编译和链接选项可对照 [GCC 代码生成选项](https://gcc.gnu.org/onlinedocs/gcc/Code-Gen-Options.html)和 [GCC 链接选项](https://gcc.gnu.org/onlinedocs/gcc/Link-Options.html)。
