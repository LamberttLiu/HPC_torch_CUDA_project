---
creat_time: 2026-11-29
last_edit_time: 2026-12-15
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

`file` 先给出分类。三个 `.o` 都是 `relocatable`，三个链接产物分别是 `executable`、`pie executable` 和 `shared object`。接着用 `readelf` 找到 ELF 文件里支撑这些判断的字段。

## ELF 头显示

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

| 文件               | 文件类型         | ELF `Type`（`e_type`） | 入口地址（`Entry`） | 程序头数量 |  节数量 | 核心特征                                                    |
| ---------------- | ---------------- | ---------------------- | ------------------- | ---------: | ------: | ----------------------------------------------------------- |
| `main.o`         | `relocatable`    | `REL`（`ET_REL`）      | `0x0`               |        `0` |    `14` | `-fno-pie` 编译的未链接目标文件，供 `-no-pie` 链接           |
| `main.pie.o`     | `relocatable`    | `REL`（`ET_REL`）      | `0x0`               |        `0` |    `15` | `-fPIE` 编译的未链接目标文件，供 `-pie` 链接                 |
| `provider.pic.o` | `relocatable`    | `REL`（`ET_REL`）      | `0x0`               |        `0` |    `13` | `-fPIC` 编译的未链接目标文件，供 `-shared` 链接              |
| `app-exec`       | `executable`     | `EXEC`（`ET_EXEC`）    | `0x401020`          |       `13` |    `28` | 普通可执行文件，入口固定为绝对地址 `0x401020`                |
| `app-pie`        | `pie executable` | `DYN`（`ET_DYN`）      | `0x1040`            |       `13` |    `29` | 位置无关可执行文件（PIE），底层 `e_type` 为 `ET_DYN`，入口为相对偏移 |
| `libprovider.so` | `shared object`  | `DYN`（`ET_DYN`）      | `0x0`               |       `11` |    `25` | 共享库，底层同样是 `ET_DYN`，无固定程序入口                  |

从表里可以看到两条规律：

- 三个 `.o` 的 `Type` 全是 `ET_REL`、程序头数量都是 `0`，说明 `-fno-pie` / `-fPIE` / `-fPIC` 只影响编译时生成的指令与节内容，文件仍停留在目标文件阶段；
- 三个链接产物则都有程序头，但 `app-pie` 和 `libprovider.so` 在 ELF 头里的 `e_type` 都是 `ET_DYN`（`readelf` 括号里的区分提示还要结合其他字段来确认），下面继续查看程序头和动态表来区分它们。

## 程序头表

### 1. Section 与 Segment 的逻辑差异

同一份 ELF 文件的字节，按“拼装（链接）”与“搬进内存（执行）”两种目的划分了两套视图：
- **Section（节）** 面向构建时链接器（`ld`）、按语义细拆；
- **Segment（段）** 面向操作系统内核与运行时动态链接器（`ld-linux`）、按内存页访问权限打包：

| 对比维度   | Section（节）                              | Segment（段）                               |
| ------ | --------------------------------------- | ---------------------------------------- |
| 面向谁    | 编译器、构建时链接器（`ld`）、调试器                    | 操作系统内核加载器、运行时动态链接器（`ld-linux`）          |
| 存在阶段   | `.o` 与链接产物都有                            | 只有链接后的产物才有（前面三个 `.o` 程序头数量均为 `0`）        |
| 划分依据   | 语义和用途（`.text`、`.data`、符号表、重定位表等）        | 内存页访问权限与加载需求（`R`、`R E`、`RW`，按页对齐）        |
| 对应表与命令 | 节头表（Section Header Table）/ `readelf -S` | 程序头表（Program Header Table）/ `readelf -l` |

之所以必须分成两套视图，是因为链接期和加载期的粒度不同：

- **链接期需要按语义合并**：拼接多个 `.o` 时，链接器必须区分代码、只读数据、已初始化数据和重定位条目，才能把同类内容合并并完成符号修补。
- **加载期按内存页批量映射**：在 x86-64 上，操作系统管理虚拟内存和权限保护的最小单位是 `0x1000`（4KB）内存页。内核不关心 `.init`、`.text`、`.fini` 的语义区别，只关心它们是否都是“可读可执行（`R E`）”。链接器把权限相同、位置相邻的多个 Section 打包进同一个 `LOAD` Segment，供内核一次性按页映射并设置 `R`、`R E` 或 `RW` 权限。

读程序头表时，还有两条容易混淆的规律：

1. **不是所有 Section 都会进入 Segment**：例如 `.symtab`、`.strtab` 这类符号与字符串调试节在运行期并不需要，不会装入任何 `LOAD` 段。
2. **同一个 Section 可以被多个 Segment 同时框到**：Segment 本质上是标注文件字节用途与权限的“窗口”，彼此允许重叠，而不是互斥切块。

下面通过三类链接产物的程序头表与 `Section to Segment mapping`，把这两套视图对应起来。

> [!NOTE]
> **程序头表（Program Header Table）与段表（Segment Table）是一回事**
>
> - ELF 规范里的正式名称是 **Program Header Table**，表中每一项（`Elf64_Phdr`）描述一个 **Segment**，因此有的资料中也常直接称它为段表（`readelf -l` 的两个等价长参数 `--program-headers` 与 `--segments` 就是印证）。
> - 之所以叫“程序头”而不直接叫“段头”，是因为表中除了 `LOAD` 这类要映射进内存的段外，还包含 `INTERP`、`GNU_STACK`、`PHDR` 等控制整个程序启动与运行环境的元数据条目。
> - 对称记忆：**节头表（Section Header Table）** 列出所有 Section；**程序头表（Program Header Table / 段表）** 列出所有 Segment。

### 3. 三类产物的程序头表对照

```bash
$ readelf -W -l app-exec

Elf file type is EXEC (Executable file)
Entry point 0x401020
There are 13 program headers, starting at offset 64

Program Headers:
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  PHDR           0x000040 0x0000000000400040 0x0000000000400040 0x0002d8 0x0002d8 R   0x8
  INTERP         0x000318 0x0000000000400318 0x0000000000400318 0x00001c 0x00001c R   0x1
      [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
  LOAD           0x000000 0x0000000000400000 0x0000000000400000 0x0004a8 0x0004a8 R   0x1000
  LOAD           0x001000 0x0000000000401000 0x0000000000401000 0x000169 0x000169 R E 0x1000
  LOAD           0x002000 0x0000000000402000 0x0000000000402000 0x0000dc 0x0000dc R   0x1000
  LOAD           0x002e38 0x0000000000403e38 0x0000000000403e38 0x0001e4 0x0001f0 RW  0x1000
  DYNAMIC        0x002e48 0x0000000000403e48 0x0000000000403e48 0x000190 0x000190 RW  0x8
  NOTE           0x000338 0x0000000000400338 0x0000000000400338 0x000030 0x000030 R   0x8
  NOTE           0x000368 0x0000000000400368 0x0000000000400368 0x000044 0x000044 R   0x4
  GNU_PROPERTY   0x000338 0x0000000000400338 0x0000000000400338 0x000030 0x000030 R   0x8
  GNU_EH_FRAME   0x002004 0x0000000000402004 0x0000000000402004 0x000034 0x000034 R   0x4
  GNU_STACK      0x000000 0x0000000000000000 0x0000000000000000 0x000000 0x000000 RW  0x10
  GNU_RELRO      0x002e38 0x0000000000403e38 0x0000000000403e38 0x0001c8 0x0001c8 R   0x1

 Section to Segment mapping:
  Segment Sections...
   00   
   01     .interp 
   02     .interp .note.gnu.property .note.gnu.build-id .note.ABI-tag .gnu.hash .dynsym .dynstr .gnu.version .gnu.version_r .rela.dyn 
   03     .init .text .fini 
   04     .rodata .eh_frame_hdr .eh_frame 
   05     .init_array .fini_array .dynamic .got .got.plt .data .bss 
   06     .dynamic 
   07     .note.gnu.property 
   08     .note.gnu.build-id .note.ABI-tag 
   09     .note.gnu.property 
   10     .eh_frame_hdr 
   11   
   12     .init_array .fini_array .dynamic .got .got.plt 
```

> [!TIP]
> **`readelf -W -l` 参数含义**
>
> - `-l`（**小写字母 `l`**，即 `--program-headers` / `--segments`）：显示文件的**程序头表**（Program Headers，描述加载时如何划分 `INTERP`、`LOAD`、`DYNAMIC` 等段）以及底部的**节到段映射**（`Section to Segment mapping`）。注意不要误认成大写 `-I`（`-I` 是显示符号哈希表直方图的 `--histogram`）。

拿刚看到的 `app-exec` 回显直接对照 `Section to Segment mapping`：

- `03` 号 `LOAD` 段（`R E`）打包了 `.init`、`.text`、`.fini`；
- `04` 号 `LOAD` 段（`R`）打包了 `.rodata`、`.eh_frame_hdr`、`.eh_frame`；
- `05` 号 `LOAD` 段（`RW`）打包了 `.init_array`、`.fini_array`、`.dynamic`、`.got`、`.got.plt`、`.data`、`.bss`；
- `.dynamic` 同时出现在 `05`（可写 `LOAD`）、`06`（`DYNAMIC`）和 `12`（`GNU_RELRO`），印证段视图可以重叠框选同一块文件字节。可写 `LOAD` 段中 `MemSiz > FileSiz` 与 `.bss` 补零的关系留在[第 5 部分](05_from_link_to_load.md)继续观察。

```bash
$ readelf -W -l app-pie

Elf file type is DYN (Position-Independent Executable file)
Entry point 0x1040
There are 13 program headers, starting at offset 64

Program Headers:
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  PHDR           0x000040 0x0000000000000040 0x0000000000000040 0x0002d8 0x0002d8 R   0x8
  INTERP         0x000318 0x0000000000000318 0x0000000000000318 0x00001c 0x00001c R   0x1
      [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x000608 0x000608 R   0x1000
  LOAD           0x001000 0x0000000000001000 0x0000000000001000 0x00018d 0x00018d R E 0x1000
  LOAD           0x002000 0x0000000000002000 0x0000000000002000 0x000114 0x000114 R   0x1000
  LOAD           0x002df0 0x0000000000003df0 0x0000000000003df0 0x00022c 0x000238 RW  0x1000
  DYNAMIC        0x002e00 0x0000000000003e00 0x0000000000003e00 0x0001c0 0x0001c0 RW  0x8
  NOTE           0x000338 0x0000000000000338 0x0000000000000338 0x000030 0x000030 R   0x8
  NOTE           0x000368 0x0000000000000368 0x0000000000000368 0x000044 0x000044 R   0x4
  GNU_PROPERTY   0x000338 0x0000000000000338 0x0000000000000338 0x000030 0x000030 R   0x8
  GNU_EH_FRAME   0x002004 0x0000000000002004 0x0000000000002004 0x00003c 0x00003c R   0x4
  GNU_STACK      0x000000 0x0000000000000000 0x0000000000000000 0x000000 0x000000 RW  0x10
  GNU_RELRO      0x002df0 0x0000000000003df0 0x0000000000003df0 0x000210 0x000210 R   0x1

 Section to Segment mapping:
  Segment Sections...
   00   
   01     .interp 
   02     .interp .note.gnu.property .note.gnu.build-id .note.ABI-tag .gnu.hash .dynsym .dynstr .gnu.version .gnu.version_r .rela.dyn 
   03     .init .plt .plt.got .text .fini 
   04     .rodata .eh_frame_hdr .eh_frame 
   05     .init_array .fini_array .dynamic .got .data .bss 
   06     .dynamic 
   07     .note.gnu.property 
   08     .note.gnu.build-id .note.ABI-tag 
   09     .note.gnu.property 
   10     .eh_frame_hdr 
   11   
   12     .init_array .fini_array .dynamic .got 
```

```bash
$ readelf -W -l libprovider.so

Elf file type is DYN (Shared object file)
Entry point 0x0
There are 11 program headers, starting at offset 64

Program Headers:
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x000520 0x000520 R   0x1000
  LOAD           0x001000 0x0000000000001000 0x0000000000001000 0x000149 0x000149 R E 0x1000
  LOAD           0x002000 0x0000000000002000 0x0000000000002000 0x0000cc 0x0000cc R   0x1000
  LOAD           0x002e58 0x0000000000003e58 0x0000000000003e58 0x0001b4 0x0001c0 RW  0x1000
  DYNAMIC        0x002e68 0x0000000000003e68 0x0000000000003e68 0x000150 0x000150 RW  0x8
  NOTE           0x0002a8 0x00000000000002a8 0x00000000000002a8 0x000020 0x000020 R   0x8
  NOTE           0x0002c8 0x00000000000002c8 0x00000000000002c8 0x000024 0x000024 R   0x4
  GNU_PROPERTY   0x0002a8 0x00000000000002a8 0x00000000000002a8 0x000020 0x000020 R   0x8
  GNU_EH_FRAME   0x002000 0x0000000000002000 0x0000000000002000 0x00002c 0x00002c R   0x4
  GNU_STACK      0x000000 0x0000000000000000 0x0000000000000000 0x000000 0x000000 RW  0x10
  GNU_RELRO      0x002e58 0x0000000000003e58 0x0000000000003e58 0x0001a8 0x0001a8 R   0x1

 Section to Segment mapping:
  Segment Sections...
   00     .note.gnu.property .note.gnu.build-id .gnu.hash .dynsym .dynstr .rela.dyn 
   01     .init .plt .plt.got .text .fini 
   02     .eh_frame_hdr .eh_frame 
   03     .init_array .fini_array .dynamic .got .got.plt .data .bss 
   04     .dynamic 
   05     .note.gnu.property 
   06     .note.gnu.build-id 
   07     .note.gnu.property 
   08     .eh_frame_hdr 
   09   
   10     .init_array .fini_array .dynamic .got .got.plt
```

综合编译选项、ELF 头与上面的程序头表，可以从**能否独立启动**、**装载地址如何描述**、**代码寻址与运行时重定位**三个维度，把 `app-exec`、`app-pie` 和 `libprovider.so` 的区别对照如下：

| 对比维度                     | `app-exec`（普通可执行文件）        | `app-pie`（PIE 可执行文件）                    | `libprovider.so`（共享库）          |
| ------------------------ | -------------------------- | --------------------------------------- | ------------------------------ |
| 编译 / 链接选项                | `-fno-pie` / `-no-pie`     | `-fPIE` / `-pie`                        | `-fPIC` / `-shared`            |
| ELF `Type`（`e_type`）     | `ET_EXEC`                  | `ET_DYN`                                | `ET_DYN`                       |
| 程序头数量与 `PHDR` / `INTERP` | 13 个，有 `PHDR` 与 `INTERP`   | 13 个，有 `PHDR` 与 `INTERP`                | 11 个，无 `PHDR` 与 `INTERP`       |
| 首个 `LOAD` 的 `VirtAddr`   | 固定绝对地址 `0x400000`          | 相对偏移 `0x0`                              | 相对偏移 `0x0`                     |
| 入口地址 `Entry`             | 固定绝对地址 `0x401020`          | 相对偏移 `0x1040`                           | `0x0`（无主程序入口）                  |
| 代码寻址方式                   | 可直接硬编码绝对地址                 | 相对寻址（如 RIP 相对寻址）+ 必要时 GOT               | 完全位置无关（PIC），全局符号经 GOT/PLT 间接访问 |
| 装载基址与 ASLR               | 装载地址写死，主程序不随 ASLR 随机化      | 每次启动由内核分配随机基址，支持 ASLR                   | 加载到调用进程的任意可用地址，支持 ASLR         |
| 启动期动态重定位与区分标记            | 无需按随机基址重定位主程序自身；无 `PIE` 标记 | 需按运行时基址修补指针类重定位；靠 `FLAGS_1: PIE` 与共享库区分 | 需按加载基址与全局符号表做动态重定位；无 `PIE` 标记  |

具体结合上面的回显，可以按三步读懂这三者的差异：

1. **先看 `INTERP` 与 `PHDR`（区分“能否独立启动”）**：
	- `app-exec` 和 `app-pie` 都有 13 个程序头，并都通过 `INTERP` 指定 `/lib64/ld-linux-x86-64.so.2` 作为启动时的动态链接器；
	- `libprovider.so` 只有 11 个程序头，既没有 `PHDR` 也没有 `INTERP`，入口为 `0x0`，说明它只能被进程加载而不能独立启动。仅靠 `INTERP` 还区分不开 `app-exec` 和 `app-pie`。
2. **再看 `Type`、首个 `LOAD` 与 `Entry`（区分“固定地址”还是“相对偏移”）**：
	- `app-exec` 的 `e_type` 是 `ET_EXEC`，首个 `LOAD` 的 `VirtAddr` 写死为 `0x400000`，入口地址 `0x401020` 就是最终虚拟地址；
	- `app-pie` 与 `libprovider.so` 的 `e_type` 都是 `ET_DYN`，首个 `LOAD` 的 `VirtAddr` 都从 `0x0` 开始——说明两者都采用位置无关装载，`app-pie` 的入口值 `0x1040` 必须加上运行时的随机装载基址，才得到实际入口地址。
3. **最后看代码寻址与运行时重定位（实现位置无关的代价与区分依据）**：
  - 为了让程序在任意基址下都能运行，`app-pie`（`-fPIE`）和 `libprovider.so`（`-fPIC`）在编译期放弃了绝对地址硬编码，改用相对寻址或 GOT 间接寻址（后者为兼容共享库符号覆盖，对全局符号的间接程度更高）；
  - 同时，数据段中保存指针的条目（如 `.init_array`、GOT 表项）无法在链接期写死，需要在加载时由动态链接器按实际基址做更多重定位修补。这部分重定位条目数量与用于最终区分 `app-pie` 和 `libprovider.so` 的 `FLAGS_1: PIE` 标记，可以在下一节的动态节表中直接看到。

## 动态节（.dynamic）

本节查看的是 **`.dynamic` 动态节**（因内部存的是一张 `Tag -> Value` 键值对表，常简称“动态表”或“动态节表”），是构建时链接器留给运行时动态链接器（`ld-linux`）的配置清单，记录依赖库、动态符号/重定位表位置以及 `PIE` 等加载标记。

与前文两张“表”的区别在于层级和用途：
- **节表（Section Header Table）** 和 **程序头表（Program Header Table）** 是 ELF 的顶级总目录，分别列出所有 Section 和 Segment，其中节表本身不进入运行内存；
- **`.dynamic` 只是其中一个具体的 Section**，同时由程序头表的 `DYNAMIC` 段指向并随 `LOAD` 段映射进内存（如下面 `app-exec` 的 `offset 0x2e48` 正对应前文 `06` 号 `DYNAMIC` 段），让 `ld-linux` 启动时无需读取节表即可拿到动态链接所需的全部线索。

```bash
$ readelf -W -d app-exec

Dynamic section at offset 0x2e48 contains 20 entries:
  Tag        Type                         Name/Value
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x000000000000000c (INIT)               0x401000
 0x000000000000000d (FINI)               0x40115c
 0x0000000000000019 (INIT_ARRAY)         0x403e38
 0x000000000000001b (INIT_ARRAYSZ)       8 (bytes)
 0x000000000000001a (FINI_ARRAY)         0x403e40
 0x000000000000001c (FINI_ARRAYSZ)       8 (bytes)
 0x000000006ffffef5 (GNU_HASH)           0x4003b0
 0x0000000000000005 (STRTAB)             0x400418
 0x0000000000000006 (SYMTAB)             0x4003d0
 0x000000000000000a (STRSZ)              55 (bytes)
 0x000000000000000b (SYMENT)             24 (bytes)
 0x0000000000000015 (DEBUG)              0x0
 0x0000000000000007 (RELA)               0x400478
 0x0000000000000008 (RELASZ)             48 (bytes)
 0x0000000000000009 (RELAENT)            24 (bytes)
 0x000000006ffffffe (VERNEED)            0x400458
 0x000000006fffffff (VERNEEDNUM)         1
 0x000000006ffffff0 (VERSYM)             0x400450
 0x0000000000000000 (NULL)               0x0
```

> [!TIP]
> **`readelf -W -d` 参数含义**
>
> - `-d`（即 `--dynamic`）：显示 ELF 文件的 **动态节**（`.dynamic`，如果文件包含的话），用于查看交给运行时动态链接器的信息，例如依赖的共享库（`NEEDED`）、动态重定位/符号表位置（`RELA`、`SYMTAB`），以及用于识别 PIE 的标记（`FLAGS_1` 中的 `PIE`）。

```bash
$ readelf -W -d app-pie

Dynamic section at offset 0x2e00 contains 24 entries:
  Tag        Type                         Name/Value
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x000000000000000c (INIT)               0x1000
 0x000000000000000d (FINI)               0x1180
 0x0000000000000019 (INIT_ARRAY)         0x3df0
 0x000000000000001b (INIT_ARRAYSZ)       8 (bytes)
 0x000000000000001a (FINI_ARRAY)         0x3df8
 0x000000000000001c (FINI_ARRAYSZ)       8 (bytes)
 0x000000006ffffef5 (GNU_HASH)           0x3b0
 0x0000000000000005 (STRTAB)             0x468
 0x0000000000000006 (SYMTAB)             0x3d8
 0x000000000000000a (STRSZ)              136 (bytes)
 0x000000000000000b (SYMENT)             24 (bytes)
 0x0000000000000015 (DEBUG)              0x0
 0x0000000000000003 (PLTGOT)             0x3fc0
 0x0000000000000007 (RELA)               0x530
 0x0000000000000008 (RELASZ)             216 (bytes)
 0x0000000000000009 (RELAENT)            24 (bytes)
 0x000000000000001e (FLAGS)              BIND_NOW
 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE
 0x000000006ffffffe (VERNEED)            0x500
 0x000000006fffffff (VERNEEDNUM)         1
 0x000000006ffffff0 (VERSYM)             0x4f0
 0x000000006ffffff9 (RELACOUNT)          4
 0x0000000000000000 (NULL)               0x0
```

```bash
$ readelf -W -d libprovider.so

Dynamic section at offset 0x2e68 contains 17 entries:
  Tag        Type                         Name/Value
 0x000000000000000c (INIT)               0x1000
 0x000000000000000d (FINI)               0x113c
 0x0000000000000019 (INIT_ARRAY)         0x3e58
 0x000000000000001b (INIT_ARRAYSZ)       8 (bytes)
 0x000000000000001a (FINI_ARRAY)         0x3e60
 0x000000000000001c (FINI_ARRAYSZ)       8 (bytes)
 0x000000006ffffef5 (GNU_HASH)           0x2f0
 0x0000000000000005 (STRTAB)             0x3e0
 0x0000000000000006 (SYMTAB)             0x320
 0x000000000000000a (STRSZ)              102 (bytes)
 0x000000000000000b (SYMENT)             24 (bytes)
 0x0000000000000003 (PLTGOT)             0x3fe8
 0x0000000000000007 (RELA)               0x448
 0x0000000000000008 (RELASZ)             216 (bytes)
 0x0000000000000009 (RELAENT)            24 (bytes)
 0x000000006ffffff9 (RELACOUNT)          3
 0x0000000000000000 (NULL)               0x0
```

三个链接产物都有动态表。`app-exec` 和 `app-pie` 都有 `NEEDED libc.so.6`，说明它们都动态依赖 libc。用来确认 PIE 的字段是 `FLAGS_1`。这三份回显里，只有 `app-pie` 显示 `FLAGS_1: NOW PIE`，其中 `PIE` 就是 `DF_1_PIE` 标记。

| 链接产物             | 链接选项      | ELF `Type` | `INTERP` | `FLAGS_1` 中的 `PIE` | 判断             |
| ---------------- | --------- | ---------- | -------- | ------------------ | -------------- |
| `app-exec`       | `-no-pie` | `ET_EXEC`  | 有        | 无                  | 普通动态链接可执行文件    |
| `app-pie`        | `-pie`    | `ET_DYN`   | 有        | 有                  | PIE（位置无关可执行文件） |
| `libprovider.so` | `-shared` | `ET_DYN`   | 无        | 无                  | 共享库            |

读这组文件时，先用 `Type` 区分 `.o` 和链接产物。遇到 `ET_DYN`，再看它有没有 `PIE` 标记，以及有没有为启动指定 `INTERP`。

## PIC 与 PIE 的概念范围与兼容关系

开个题外分析。容易把 `PIC` 和 `PIE` 简单理解为“分别对应动态库和可执行文件、彼此互斥”，但拆开**编译阶段**和**链接阶段**看，两者的真实关系是 **“编译期代码生成单向包含（`PIC ⊃ PIE`），链接期产物形态二选一互斥”**：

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

结合现代主流 Linux 发行版 GCC 的默认配置，把这组参数的范围、默认行为与兼容关系汇总如下：

| 阶段 | 选项 | 适用目标与 GCC 默认情况 | 全局符号寻址假设 | 能否用于 `gcc -shared`（编 `.so`） | 能否用于 `gcc -pie`（编 PIE） | 彼此关系 |
| --- | --- | --- | --- | --- | --- | --- |
| **编译**（`.c → .o`） | `-fPIC` | 面向共享库；**非默认参数**，必须显式指定 | 允许运行时全局符号被外部同名覆盖，经 GOT 间接寻址 | **可以** | **可以**（向下兼容，静态库 `.a` 常统一用 `-fPIC` 编译以便两边复用） | **超集包含子集**（`PIC ⊃ PIE`，同条命令并列时后者覆盖前者） |
| **编译**（`.c → .o`） | `-fPIE` | 面向主程序；开启 `--enable-default-pie` 的发行版（如本实验 Ubuntu 24.04，见 [第 1 部分](01_obj_from_src_to_elf.md) `gcc -###` 回显）**默认启用** | 假定代码只进主程序，自有全局符号不被共享库覆盖，可直接 `%rip` 相对寻址 | **不行**（重定位类型不满足共享库要求） | **可以** | 受限特化版 PIC |
| **链接**（`.o → ELF`） | `-shared` vs `-pie` | 默认 PIE 工具链下不加参数默认走 `-pie`；编共享库必须显式传 `-shared` | 决定是否链入 CRT 启动代码、`INTERP` 与 `DF_1_PIE` 标记 | `-shared` 产出 `.so` | `-pie` 产出 PIE 可执行文件 | **产物形态互斥** |

### 执行验证命令

在 Linux 实验目录 `lab/compile_link_load/results/link_test` 下，可直接复用本节前面已生成的 `main.pie.o`、`provider.pie.o` 和 `provider.pic.o` 执行以下四步对照验证（输出到独立文件名，不覆盖后续第 5 部分要用的 `app-pie` 和 `libprovider.so`）：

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

各步对应的观察依据与预期结果：

1. **默认开关核对（命令 1）**：在开启了默认 PIE 的发行版 GCC 上会打印 `--enable-default-pie`，这也是前几部分编固定地址 `app-exec` 时必须显式加 `-fno-pie -no-pie` 的原因；而构建共享库仍须显式加 `-fPIC -shared`。
2. **重定位字节证据（命令 2）**：核对本地已生成的两份 `.o`，`provider.pie.o`（`-fPIE`）访问 `scratch` 和 `bias` 生成的是 4 条 `R_X86_64_PC32` 直接相对寻址重定位；而 `provider.pic.o`（`-fPIC`）生成的是 4 条 `R_X86_64_REX_GOTPCRELX` 经 GOT 间接寻址重定位。
3. **`-fPIC` 兼容 `-pie`（命令 3）**：用 `provider.pic.o` 替代 `provider.pie.o` 与 `main.pie.o` 链接成 PIE 可执行文件，预期正常生成 `app-pie-from-pic` 且运行退出码为 `0`。
4. **`-fPIE` 不能用于 `-shared`（命令 4）**：`provider.pie.o` 中的 `R_X86_64_PC32` 不支持共享库的全局符号覆盖重定位，交给 `gcc -shared` 时链接器预期失败（返回非 `0` 退出码）并提示 `recompile with -fPIC`。

[第 5 部分](05_from_link_to_load.md)再用前文构建好的 `libprovider.so` 实验动态链接和进程加载。

## 参考链接

编译和链接选项可对照 [GCC 代码生成选项](https://gcc.gnu.org/onlinedocs/gcc/Code-Gen-Options.html)和 [GCC 链接选项](https://gcc.gnu.org/onlinedocs/gcc/Link-Options.html)。
