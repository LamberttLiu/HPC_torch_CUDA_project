---
creat_time: 2026-12-06
last_edit_time: 2026-12-19
description: 对比静态并入的 app-pie 与动态链接的 app-shared，按启动时间线追踪共享库加载、运行时符号绑定与 .bss 补零。
---
# 第 5 部分：从链接到运行

在 [第 3 部分](03_link_and_relocation.md) 里，链接器在构建时就把 `provider.o` 合并进了主程序，把 `bias` 和 `add_bias` 的地址填死；在 [第 4 部分](04_pie_and_shared_libs.md) 里，我们用同一组源码编出了 `app-pie` 和共享库 `libprovider.so`。本次换一种链接方式：构建 **`app-shared`**，不把 `libprovider.so` 合并进来，而是让它在**程序启动时动态加载**。核心只看一件事——构建期留在可执行文件里的“欠条”，在运行时到底是怎么一步步被兑现的。

本部分命令在 Linux 上执行。用同一套方法回看 Ascend C Hello World 产物的复盘已单独整理为 [第 6 部分](06_back_to_ascend_c_hello_world.md)。

## 先看全局：从 `./app-shared` 到进入 `main()`

整篇实验始终拿  [第 4 部分](04_pie_and_shared_libs.md) 的 **`app-pie`**（把 `provider.pie.o` 直接编进主程序）与这里的 **`app-shared`**（运行时依赖 `libprovider.so`）作对照。敲下 `./app-shared` 后，四个角色按如下时序接力，把共享库拉进进程并填好地址：

```mermaid
sequenceDiagram
    participant K as Linux 内核
    participant L as 动态链接器 ld-linux
    participant A as 主程序 app-shared
    participant S as 共享库 libprovider.so

    Note over A: 构建期只写下“欠条”：NEEDED、RUNPATH 与两个空位
    K->>A: 1. 按程序头 PT_LOAD 映射进内存（第 2 节）
    K->>L: 2. 按 INTERP 转交控制权（第 2 节）
    L->>A: 3. 读 .dynamic 拿到依赖库名与 $ORIGIN（第 3 节）
    L->>S: 4. 找到并映射 .so，末尾为 .bss 补零（第 5、6 节）
    S-->>L: 5. 从 .dynsym 查出 bias 与 add_bias（第 4 节）
    L->>A: 6. 按 .rela.dyn / .rela.plt 回填地址（第 4、5 节）
    L->>S: 7. 调用初始化 calling init（第 5 节）
    L->>A: 8. 移交控制权，进入 main()（第 5 节）
```

接下来就按这张时序图，逐一核对每一步对应的 ELF 字段与运行日志。

## 1. 构建带共享库依赖的 `app-shared`

从仓库根目录执行。直接复用 [第 4 部分](04_pie_and_shared_libs.md) 的 `main.pie.o`、`libprovider.so` 和 `app-pie`（作对照组），把本次产物放在单独目录：

```bash
workdir="lab/compile_link_load/results/dynamic_load"
mkdir -p "$workdir"
cp lab/compile_link_load/results/link_test/{main.pie.o,libprovider.so,app-pie} "$workdir/"
cd "$workdir"

gcc -pie main.pie.o -L. -lprovider -Wl,-rpath,'$ORIGIN' -o app-shared
```

如果缺少这些产物，先在同一个 Linux 环境里按 [04 的构建步骤](04_pie_and_shared_libs.md#显式控制代码生成和链接)重新生成。

> [!TIP]
> - `-L.` 让**构建期**链接器在当前目录找库，`-lprovider` 指定链接 `libprovider.so`；`-L.` 本身不会写进输出文件。
> - `-Wl,-rpath,'$ORIGIN'` 把搜索路径写入输出文件，供**运行期**动态链接器使用。单引号保留字面量 `$ORIGIN`，运行时会展开成 `app-shared` 所在目录。

## 2. 启动谁来接管：程序头表（`readelf -W -l`）

敲下 `./app-shared` 时，Linux 内核并不去解析 `.dynamic`，更不会搜索 `.so`。内核只看**程序头表**完成两件事：按页把 `app-shared` 映进内存，然后把控制权交给指定的动态链接器。

```bash
$ readelf -W -l app-shared

Elf file type is DYN (Position-Independent Executable file)
Entry point 0x1060
There are 13 program headers, starting at offset 64

Program Headers:
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  PHDR           0x000040 0x0000000000000040 0x0000000000000040 0x0002d8 0x0002d8 R   0x8
  INTERP         0x000318 0x0000000000000318 0x0000000000000318 0x00001c 0x00001c R   0x1    <=== 指定动态链接器
      [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x000670 0x000670 R   0x1000 <=== 只读元数据（含 .rela.plt）
  LOAD           0x001000 0x0000000000001000 0x0000000000001000 0x000179 0x000179 R E 0x1000 <=== 可执行代码（含 .plt.sec）
  LOAD           0x002000 0x0000000000002000 0x0000000000002000 0x0000e4 0x0000e4 R   0x1000 <=== 只读数据
  LOAD           0x002d98 0x0000000000003d98 0x0000000000003d98 0x000280 0x000288 RW  0x1000 <=== 可写数据（MemSiz 多 8 B 补零）
  DYNAMIC        0x002da8 0x0000000000003da8 0x0000000000003da8 0x000210 0x000210 RW  0x8    <=== 指向下一节的 .dynamic
  # ...（省略 NOTE / GNU_PROPERTY / GNU_EH_FRAME / GNU_STACK）
  GNU_RELRO      0x002d98 0x0000000000003d98 0x0000000000003d98 0x000268 0x000268 R   0x1

 Section to Segment mapping:
  Segment Sections...
   01     .interp
   02     .interp ... .gnu.hash .dynsym .dynstr ... .rela.dyn .rela.plt
   03     .init .plt .plt.got .plt.sec .text .fini
   04     .rodata .eh_frame_hdr .eh_frame
   05     .init_array .fini_array .dynamic .got .data .bss
   06     .dynamic
   12     .init_array .fini_array .dynamic .got
```

只需抓住两点：

1. **内核把接力棒交给 `ld-linux`**：`INTERP` 段指定了 `/lib64/ld-linux-x86-64.so.2`（这里的 program interpreter 不是脚本解释器，而是替内核完成用户态动态链接的启动代理）。内核映射完 `app-shared` 后，先把 CPU 交给它；它顺着 `PHDR` 和 `DYNAMIC` 段（`Offset 0x002da8`），无需读磁盘节表就能直接在内存里拿到 `.dynamic` 清单。
2. **主程序按 4 KB 页拆权映射**：4 个 `LOAD` 段按 `0x1000`（x86-64 内存页大小 4 KB）对齐，把只读元数据（`R`）、代码（`R E`）、只读数据（`R`）与可写数据（`RW`）隔页映射进内存；相比 04 的 `app-pie`，`02` 和 `03` 号段分别多出了 `.rela.plt` 与 `.plt.sec`，说明跨共享库函数调用所需的跳转桩和重定位表已随主程序一起进入内存。

> [!NOTE]
> **延伸细节**
> 1. **`GNU_RELRO` 与页边界对齐**：`05` 号可写段从 `0x3d98` 开始，而 `12` 号 `GNU_RELRO` 大小为 `0x268`，`0x3d98 + 0x268` 正好落在 `0x4000`（4 KB 页边界）。链接器刻意把 `.dynamic`、`.got` 顶在 `0x3000` 页末尾，把 `.data`、`.bss` 推到 `0x4000` 页开头——动态链接器做完重定位后，即可把整个 `0x3000` 页改回只读，防篡改且不影响下一页的数据写入。
> 2. **为什么有两个 `R` 只读段（`02` 只读元数据 vs `04` 只读数据）**：`02` 号段（`0x0000`）存 ELF 头、`.interp`、`.dynsym`、`.rela.*` 等给内核和 `ld-linux` 看的装载与链接元数据；`04` 号段（`0x2000`）存 `.rodata`（字符串字面量、`const` 常量）和 `.eh_frame`（栈展开表）等供运行期程序读取的只读数据。现代链接器（默认 `-z separate-code`）为了安全把 `03` 号可执行代码段（`R E`）单独隔页夹在两者中间，于是形成了 `02 (R) → 03 (R E) → 04 (R) → 05 (RW)` 四段布局。

## 3. 欠条上写了什么：动态节 `.dynamic`（`readelf -W -d`）

动态链接器沿上一步的 `DYNAMIC` 段（`offset 0x2da8`）读到 `.dynamic` 节。把 04 的 `app-pie` 和这里的 `app-shared` 并排对照，下面只摘出发生变化的关键条目（两份文件相同的 `INIT` / `FINI` / `VERNEED` 等常规条目已省略）：

```bash
$ readelf -W -d app-pie app-shared

File: app-pie
Dynamic section at offset 0x2e00 contains 24 entries:
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 # ...
 0x000000000000000a (STRSZ)              136 (bytes)
 0x0000000000000007 (RELA)               0x530
 0x0000000000000008 (RELASZ)             216 (bytes)
 0x000000000000001e (FLAGS)              BIND_NOW
 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE
 0x000000006ffffff9 (RELACOUNT)          4

File: app-shared
Dynamic section at offset 0x2da8 contains 29 entries:
 0x0000000000000001 (NEEDED)             Shared library: [libprovider.so]  <=== 新增依赖库名 (+1)
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x000000000000001d (RUNPATH)            Library runpath: [$ORIGIN]        <=== 新增运行时搜索路径 (+1)
 # ...
 0x000000000000000a (STRSZ)              168 (bytes)
 0x0000000000000002 (PLTRELSZ)           24 (bytes)                        <=== 新增 PLT 重定位三项 (+3)
 0x0000000000000014 (PLTREL)             RELA
 0x0000000000000017 (JMPREL)             0x658
 0x0000000000000007 (RELA)               0x580
 0x0000000000000008 (RELASZ)             216 (bytes)
 0x000000000000001e (FLAGS)              BIND_NOW
 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE
 0x000000006ffffff9 (RELACOUNT)          3
```

两份文件条目总数从 `24` 增至 `29`，多出的正好是核心的 **5 项**：

| 对比字段 | `app-pie` | `app-shared` | 说明什么 |
| --- | --- | --- | --- |
| `NEEDED` | `libc.so.6` | `libprovider.so`、`libc.so.6` | 未把库代码合入主程序，只记下运行时必须加载的库名 |
| `RUNPATH` | 无 | `$ORIGIN` | `-Wl,-rpath,'$ORIGIN'` 落盘，告诉加载器去程序同目录找库 |
| `PLTRELSZ` / `PLTREL` / `JMPREL` | 无 | `24 (bytes)` / `RELA` / `0x658` | 新增 1 条（24 B）留到运行时解析的函数重定位入口 |
| `STRSZ` / `RELACOUNT` | `136 B` / `4` | `168 B` / `3` | 字符串表多存库名与路径；主程序自身相对重定位少 1 条 |

主线结论：静态链接器在 `app-shared` 的 `.dynamic` 里只写下了 **“要找谁（`libprovider.so`）、去哪找（`$ORIGIN`）、有 1 条 PLT 函数重定位（`0x658`）”**。

> [!NOTE]
> **延伸细节：`BIND_NOW` 与地址交叉印证**
> - 两者都带 `FLAGS: BIND_NOW` 和 `FLAGS_1: NOW PIE`，说明 `app-shared` 仍是 PIE，且默认在启动加载期就一次性完成全部重定位，不做首次调用时的延迟绑定。
> - 顺手算一下：`JMPREL` 起点 `0x658` + `PLTRELSZ` `24`（`0x18`）= `0x670`，正好等于上一节 `02` 号 `LOAD` 段的 `FileSiz = 0x670`。

## 4. 空位长什么样：动态符号与动态重定位（`--dyn-syms` 与 `-r`）

`.dynamic` 只给了“有重定位”的目录；接下来用 `--dyn-syms` 和 `-r` 直接看到 **`bias` 和 `add_bias` 在文件里留下的具体空位**。

### 4.1 动态符号表 `.dynsym`：谁没定义、谁提供定义

```bash
$ readelf -W --dyn-syms app-shared libprovider.so

File: app-shared
Symbol table '.dynsym' contains 8 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND
     1: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34 (2)
     2: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_deregisterTMCloneTable
     3: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
     4: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND add_bias     <=== 引用方：未定义
     5: 0000000000000000     0 OBJECT  GLOBAL DEFAULT  UND bias         <=== 引用方：未定义
     6: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_registerTMCloneTable
     7: 0000000000000000     0 FUNC    WEAK   DEFAULT  UND __cxa_finalize@GLIBC_2.2.5 (3)

File: libprovider.so
Symbol table '.dynsym' contains 8 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND
     1: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __cxa_finalize
     2: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_registerTMCloneTable
     3: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_deregisterTMCloneTable
     4: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
     5: 0000000000004008     4 OBJECT  GLOBAL DEFAULT   19 bias         <=== 提供方：.data @ 0x4008
     6: 0000000000001121    24 FUNC    GLOBAL DEFAULT   10 add_bias     <=== 提供方：.text @ 0x1121
     7: 0000000000004010     4 OBJECT  GLOBAL DEFAULT   20 scratch      <=== 提供方：.bss  @ 0x4010
```

> [!TIP]
> **为什么这里看 `--dyn-syms`（`.dynsym`）而不是 `-s`（`.symtab`）？**
> 
> 用 `readelf -W -s app-shared libprovider.so` 可以看到两份文件还有完整的 `.symtab`（分别为 38 条和 28 条，含 `app-shared` 的 `main`、`bias_ptr @ 0x4010` 以及 `libprovider.so` 的 `LOCAL` 函数 `update_scratch`）。但 `.symtab` 不加载进内存，运行时动态链接器只读取随 `LOAD` 段映射进来的 `.dynsym`（各仅 8 条）。

### 4.2 剩余动态重定位：对照 `app-pie` 与 `app-shared`

```bash
$ readelf -W -r app-pie app-shared

File: app-pie
Relocation section '.rela.dyn' at offset 0x530 contains 9 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000003df0  0000000000000008 R_X86_64_RELATIVE                         1120
0000000000003df8  0000000000000008 R_X86_64_RELATIVE                         10e0
0000000000004008  0000000000000008 R_X86_64_RELATIVE                         4008
0000000000004010  0000000000000008 R_X86_64_RELATIVE                         4018  <=== bias 已在自身内部
# ...（其余 5 条为 libc / CRT 的 R_X86_64_GLOB_DAT，与 app-shared 相同）

File: app-shared
Relocation section '.rela.dyn' at offset 0x580 contains 9 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000003d98  0000000000000008 R_X86_64_RELATIVE                         1140
0000000000003da0  0000000000000008 R_X86_64_RELATIVE                         1100
0000000000004008  0000000000000008 R_X86_64_RELATIVE                         4008
# ...（其余 5 条为 libc / CRT 的 R_X86_64_GLOB_DAT）
0000000000004010  0000000500000001 R_X86_64_64            0000000000000000 bias + 0      <=== 修补 bias_ptr

Relocation section '.rela.plt' at offset 0x658 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000003fd0  0000000400000007 R_X86_64_JUMP_SLOT     0000000000000000 add_bias + 0  <=== 修补 add_bias 跳转槽
```

把上面的符号表和重定位表画在一张图上，关系一眼清楚：

```text
app-shared（引用方，ET_DYN）                         libprovider.so（提供方，ET_DYN）
+----------------------------------------------+     +---------------------------------------+
| .dynsym:                                     |     | .dynsym:                              |
|   #5 bias     (OBJECT, UND)                  |     |   #5 bias     Ndx=19 (.data) @ 0x4008 |
|   #4 add_bias (FUNC,   UND)                  |     |   #6 add_bias Ndx=10 (.text) @ 0x1121 |
+----------------------------------------------+     +---------------------------------------+
               |                                                        ^
               v（构建期留下的两条动态重定位）                           |（运行时由 ld-linux 查表回填）
+----------------------------------------------+                        |
| .rela.dyn: Offset 0x4010 (bias_ptr)          |                        |
|            R_X86_64_64        bias + 0       |------------------------+
| .rela.plt: Offset 0x3fd0 (.got 跳转槽)       |                        |
|            R_X86_64_JUMP_SLOT add_bias + 0   |------------------------+
+----------------------------------------------+
```

这正是前两节留下的全部谜底：

1. **`bias`（数据空位 `0x4010`）**：`app-pie` 里的 `bias` 已静态编进自身（`0x4018`），所以 `0x4010` 只需按自身基址修补（`R_X86_64_RELATIVE`，共 4 条）；而在 `app-shared` 里，`bias` 移去了 `libprovider.so`，同一位置变成按 `.dynsym #5` 查符号的 `R_X86_64_64 bias + 0`（相对重定位随之从 4 条降为 3 条，正好解释了上一节 `RELACOUNT: 4 → 3`）。
2. **`add_bias`（函数空位 `0x3fd0`）**：`app-shared` 多出的 `.rela.plt`（偏移 `0x658`，正好对应 `.dynamic` 的 `JMPREL`）里只有这一条 `R_X86_64_JUMP_SLOT`，指向 `.dynsym #4`，负责往 `.got` 的 `0x3fd0` 槽位写入 `add_bias` 的真实地址。

注意：这里的 `Offset`（`0x4010`、`0x3fd0`）和 `Value`（`0x4008`、`0x1121`）都是 ELF 内的相对虚拟地址，运行时需分别加上 `app-shared` 和 `libprovider.so` 各自的随机装载基址。

## 5. 运行时现场验证：`LD_DEBUG` 追踪搜库与绑定

前几步看的都是磁盘里的静态结构。现在真正运行 `./app-shared`，打开 glibc 动态链接器的 `LD_DEBUG` 开关，验证 `ld-linux` 是否真的找到了同目录的 `libprovider.so` 并完成了上面那两条绑定：

```bash
LD_DEBUG=libs,reloc,bindings ./app-shared 2> loader.log
printf 'program exit status: %s\n' "$?"
grep -E 'libprovider\.so|binding.*(add_bias|bias)' loader.log
```

回显（完整原始日志保存在 `results/dynamic_load/loader.log`，下面省略中间二十多条未命中的 `LD_LIBRARY_PATH` 目录尝试）：

```bash
$ printf 'program exit status: %s\n' "$?"
program exit status: 0

$ grep -E 'libprovider\.so|binding.*(add_bias|bias)' loader.log
      2711:     find library=libprovider.so [0]; searching
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/glibc-hwcaps/x86-64-v3/libprovider.so
      # ...（省略其余 22 行 LD_LIBRARY_PATH 中的 CANN / Ascend 驱动目录尝试，均未命中）
      2711:       trying file=/mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so   <=== $ORIGIN 命中
      2711:     relocation processing: .../dynamic_load/libprovider.so (lazy)
      2711:     binding file .../dynamic_load/libprovider.so [0] to .../dynamic_load/libprovider.so [0]: normal symbol `scratch'
      2711:     binding file .../dynamic_load/libprovider.so [0] to .../dynamic_load/libprovider.so [0]: normal symbol `bias'
      2711:     binding file .../dynamic_load/libprovider.so [0] to /lib/x86_64-linux-gnu/libc.so.6 [0]: normal symbol `__cxa_finalize'
      2711:     binding file ./app-shared [0] to .../dynamic_load/libprovider.so [0]: normal symbol `bias'                         <=== 兑现 .rela.dyn
      2711:     binding file ./app-shared [0] to .../dynamic_load/libprovider.so [0]: normal symbol `add_bias'                     <=== 兑现 .rela.plt
      2711:     calling init: .../dynamic_load/libprovider.so
      2711:     calling fini: .../dynamic_load/libprovider.so [0]
```

| 核对项 | 实测结果 | 与前文静态字段的对应 |
| --- | --- | --- |
| 程序退出码 | `0` | 动态链接与跨库调用成功 |
| 实际命中的库 | `.../dynamic_load/libprovider.so` | 兑现 `.dynamic` 中的 `NEEDED` 与 `RUNPATH: [$ORIGIN]` |
| `bias` 绑定 | `./app-shared` → `libprovider.so` | 兑现 `.rela.dyn` 的 `0x4010`（`R_X86_64_64`） |
| `add_bias` 绑定 | `./app-shared` → `libprovider.so` | 兑现 `.rela.plt` 的 `0x3fd0`（`R_X86_64_JUMP_SLOT`） |

至此，整条主线完全闭环：动态链接器依次完成 **搜库 → 重定位与符号绑定 → `calling init` → 跳入主程序执行 → `calling fini` 退出清理**。

> [!NOTE]
> **延伸细节：日志里的两个“意外收获”**
> 1. **为什么先搜 CANN 目录才搜 `$ORIGIN`？** 完整 `loader.log` 标明前面的目录来自环境变量 `LD_LIBRARY_PATH`，而新工具链默认把 `-rpath` 写成 `RUNPATH`——按规则 **`LD_LIBRARY_PATH` 优先级高于 `RUNPATH`**（不同于旧的 `RPATH`），全部未命中后才轮到 `$ORIGIN`。
> 2. **为什么 `libprovider.so` 还会自己绑自己并标 `(lazy)`？** `libprovider.so` 把内部的 `scratch` 和 `bias` 绑定到自身，正是 `-fPIC` 允许运行时全局符号被外部覆盖的体现；它未设 `BIND_NOW` 所以标 `(lazy)`，而完整 `loader.log` 中 `app-shared` 的重定位行不带 `(lazy)`，与前文 `FLAGS: BIND_NOW` 一致。

## 6. 支线收尾：共享库里的 `.bss` 如何变成清零内存

最后补齐 [第 2 部分](02_sections_and_symbols.md) 和 [第 4 部分](04_pie_and_shared_libs.md) 留下的一个小问题：`scratch` 落在 `libprovider.so` 的 `.bss`（`NOBITS`）节，磁盘上不占字节，而加载器又不读节表——运行时清零的 `scratch` 是怎么出现的？

用 `readelf -W -S`（节表）和 `readelf -W -l`（程序头表）把 `libprovider.so` 的关键行放在一起看（省略无关节与辅助段）：

```bash
$ readelf -W -S libprovider.so
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  # ...
  [14] .init_array       INIT_ARRAY      0000000000003e58 002e58 000008 08  WA  0   0  8
  [15] .fini_array       FINI_ARRAY      0000000000003e60 002e60 000008 08  WA  0   0  8
  [16] .dynamic          DYNAMIC         0000000000003e68 002e68 000150 10  WA  5   0  8
  [17] .got              PROGBITS        0000000000003fb8 002fb8 000030 08  WA  0   0  8
  [18] .got.plt          PROGBITS        0000000000003fe8 002fe8 000018 08  WA  0   0  8
  [19] .data             PROGBITS        0000000000004000 003000 00000c 00  WA  0   0  8
  [20] .bss              NOBITS          000000000000400c 00300c 00000c 00  WA  0   0  4  <=== 内存 12 B，文件 0 B
  [21] .comment          PROGBITS        0000000000000000 00300c 00002d 01  MS  0   0  1  <=== 紧接同一个文件偏移 0x300c

$ readelf -W -l libprovider.so
Program Headers:
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x000520 0x000520 R   0x1000
  LOAD           0x001000 0x0000000000001000 0x0000000000001000 0x000149 0x000149 R E 0x1000
  LOAD           0x002000 0x0000000000002000 0x0000000000002000 0x0000cc 0x0000cc R   0x1000
  LOAD           0x002e58 0x0000000000003e58 0x0000000000003e58 0x0001b4 0x0001c0 RW  0x1000 <=== 差值 0x0c (12 B)

 Section to Segment mapping:
   03     .init_array .fini_array .dynamic .got .got.plt .data .bss
```

两张表合起来只说明一件事：
- **文件里不占字节**：`[20] .bss`（`NOBITS`，`Size = 0x0c`）与后面的 `[21] .comment` 共用文件偏移 `0x300c`，磁盘里没写这 12 字节。
- **加载段末尾自动补零**：`03` 号可写 `LOAD` 段从文件读入 `FileSiz = 0x1b4` 字节（正好到 `.data` 末尾：`0x2e58 + 0x1b4 = 0x300c`），但向内存申请 `MemSiz = 0x1c0` 字节；加载器把末尾多出的 **`0x1c0 - 0x1b4 = 0x0c`（12 字节）** 统一清零，正好覆盖 `.bss`（含 `0x4010` 的 `scratch` 及对齐填充）。

## 小结：静态链接（03）vs 动态链接（05）

| 对比维度                     | 静态并入（03 `app-exec` / 04 `app-pie`）       | 动态链接（05 `app-shared` + `libprovider.so`）                              |
| ------------------------ | ---------------------------------------- | --------------------------------------------------------------------- |
| `provider` 代码去向          | 构建期直接合并进主程序                              | 保留在独立 `.so`，主程序只记 `NEEDED` 与 `RUNPATH`                                |
| `bias` / `add_bias` 何时定址 | 静态链接期全部算完（或仅剩自身基址相对重定位）                  | 留为 `.dynsym` 的 `UND` 与 `.rela.dyn`/`.rela.plt` 空位，运行前才定址              |
| 谁来完成最终修补                 | 构建期静态链接器 `ld`                            | 运行期动态链接器 `/lib64/ld-linux-x86-64.so.2`                                |
| `.bss` 清零机制              | 加载器按可写 `PT_LOAD` 的 `MemSiz - FileSiz` 补零 | 相同（本节在 `libprovider.so` 的 `03` 号 `LOAD` 段实测验证：`0x1c0 - 0x1b4 = 0x0c`） |

完成这组 C 产物的动态加载验证后，[第 6 部分](06_back_to_ascend_c_hello_world.md)把同一套方法放回 Ascend C Hello World 的 NPU 构建产物上复盘。

## 参考链接

- [Linux ld.so 手册](https://man7.org/linux/man-pages/man8/ld.so.8.html)
- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
