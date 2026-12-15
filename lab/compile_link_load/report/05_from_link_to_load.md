---
creat_time: 2026-12-06
last_edit_time: 2026-12-12
description: 用同一组 C 源码观察共享库依赖、进程加载和动态重定位。
---
# 第 5 部分：从链接到运行

[02](02_sections_and_symbols.md) 从节表和符号表定位了文件字节。[04](04_pie_and_shared_libs.md) 用同一组 C 源码生成了 `app-pie` 和 `libprovider.so`。这里沿用 04 的源码与产物，换一种链接方式：构建 `app-shared`，让它在运行时使用 `libprovider.so`，观察共享库怎样进入进程。

本部分命令在 Linux 上执行。用同一套方法回看 Ascend C Hello World 产物的复盘已单独整理为 [第 6 部分](06_back_to_ascend_c_hello_world.md)。

## 构建带共享库依赖的 PIE

从仓库根目录执行。直接复用 04 的 `main.pie.o` 和 `libprovider.so`，把本次产物放在单独的目录。

```bash
workdir="lab/compile_link_load/results/dynamic_load"
mkdir -p "$workdir"
cp lab/compile_link_load/results/link_test/{main.pie.o,libprovider.so,app-pie} "$workdir/"
cd "$workdir"

gcc -pie main.pie.o -L. -lprovider -Wl,-rpath,'$ORIGIN' -o app-shared
```

如果缺少这些产物，先在同一个 Linux 环境里按 [04 的构建步骤](04_pie_and_shared_libs.md#显式控制代码生成和链接)重新生成。

> [!TIP]
> - `-L.` 让构建时的链接器在当前目录查找库, `-lprovider` 指定参与链接的库。
> - 这里的 `-Wl,-rpath,'$ORIGIN'` 把搜索路径写入输出文件，供运行时的动态链接器使用。单引号保留字面量 `$ORIGIN`，运行时它会展开成可执行文件所在目录。

## 动态节（.dynamic）

```bash
$ readelf -W -d app-pie app-shared

File: app-pie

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

File: app-shared

Dynamic section at offset 0x2da8 contains 29 entries:
  Tag        Type                         Name/Value
 0x0000000000000001 (NEEDED)             Shared library: [libprovider.so]
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x000000000000001d (RUNPATH)            Library runpath: [$ORIGIN]
 0x000000000000000c (INIT)               0x1000
 0x000000000000000d (FINI)               0x116c
 0x0000000000000019 (INIT_ARRAY)         0x3d98
 0x000000000000001b (INIT_ARRAYSZ)       8 (bytes)
 0x000000000000001a (FINI_ARRAY)         0x3da0
 0x000000000000001c (FINI_ARRAYSZ)       8 (bytes)
 0x000000006ffffef5 (GNU_HASH)           0x3b0
 0x0000000000000005 (STRTAB)             0x498
 0x0000000000000006 (SYMTAB)             0x3d8
 0x000000000000000a (STRSZ)              168 (bytes)
 0x000000000000000b (SYMENT)             24 (bytes)
 0x0000000000000015 (DEBUG)              0x0
 0x0000000000000003 (PLTGOT)             0x3fb8
 0x0000000000000002 (PLTRELSZ)           24 (bytes)
 0x0000000000000014 (PLTREL)             RELA
 0x0000000000000017 (JMPREL)             0x658
 0x0000000000000007 (RELA)               0x580
 0x0000000000000008 (RELASZ)             216 (bytes)
 0x0000000000000009 (RELAENT)            24 (bytes)
 0x000000000000001e (FLAGS)              BIND_NOW
 0x000000006ffffffb (FLAGS_1)            Flags: NOW PIE
 0x000000006ffffffe (VERNEED)            0x550
 0x000000006fffffff (VERNEEDNUM)         1
 0x000000006ffffff0 (VERSYM)             0x540
 0x000000006ffffff9 (RELACOUNT)          3
 0x0000000000000000 (NULL)               0x0
```

把 04 的 `app-pie`（直接链接 `provider.pie.o`）与这里的 `app-shared`（链接 `libprovider.so`）并排对照，可以直接看到改用共享库链接后，静态链接器往 `.dynamic` 里多写了哪些留给运行时动态链接器处理的清单。两者的条目总数从 `24` 增至 `29`，多出的正好是下面 5 项核心条目：

| 对比字段                             | `app-pie`              | `app-shared`                    | 变化含义                                         |
| -------------------------------- | ---------------------- | ------------------------------- | -------------------------------------------- |
| 动态节条目总数                          | `24`                   | `29`                            | 新增 `NEEDED`（+1）、`RUNPATH`（+1）和 PLT 重定位三项（+3） |
| `NEEDED`                         | `libc.so.6`            | `libprovider.so`、`libc.so.6`    | 新增运行时必须加载的共享库依赖名                             |
| `RUNPATH`                        | 无                      | `$ORIGIN`                       | 写入运行时库搜索路径                                   |
| `PLTRELSZ` / `PLTREL` / `JMPREL` | 无                      | `24 (bytes)` / `RELA` / `0x658` | 新增 1 条运行时函数重定位（PLT 重定位）入口                    |
| `STRSZ`                          | `136 (bytes)`          | `168 (bytes)`                   | 动态字符串表增加 32 字节                               |
| `RELACOUNT`                      | `4`                    | `3`                             | 主程序自身的相对重定位减少 1 条                            |
| `FLAGS` / `FLAGS_1`              | `BIND_NOW` / `NOW PIE` | `BIND_NOW` / `NOW PIE`          | 仍为 PIE，且默认在启动装载时立即完成绑定                       |

结合回显，这组对比主要说明四点：

1. **依赖只记录库名（`NEEDED`）**：`app-shared` 多出 `Shared library: [libprovider.so]`，说明链接器没有把 `libprovider.so` 的代码并入主程序，只在 `.dynamic` 里声明了运行时依赖的库名，没有写死路径。
2. **搜索路径来自 `-Wl,-rpath,'$ORIGIN'`（`RUNPATH`）**：构建期的 `-L.` 不会写入产物，真正留给运行时动态链接器查找的是 `RUNPATH: [$ORIGIN]`。单引号保留了字面量 `$ORIGIN`，等运行时再展开为可执行文件所在目录；当前工具链默认把 `-rpath` 生成为 `RUNPATH` 而非旧的 `RPATH`。
3. **出现运行时函数重定位入口（`PLTRELSZ` / `PLTREL` / `JMPREL`）**：`app-pie` 在构建期已经解析了对 `provider.pie.o` 的调用，因此没有这三项；`app-shared` 新增了指向 `0x658` 的 `JMPREL`，类型为 `RELA`、总长 `24 (bytes)`（恰好对应 1 条 24 字节的 `Elf64_Rela` 记录），说明存在必须留到运行时修补的函数调用。
4. **身份与附带变化自洽**：两者都带有 `FLAGS: BIND_NOW` 和 `FLAGS_1: NOW PIE`，说明 `app-shared` 仍是 PIE 且默认采用立即绑定（装载阶段即完成重定位，不延迟到首次调用）；`STRSZ` 增加 32 字节用于存放 `libprovider.so`、`$ORIGIN` 和跨库动态符号名；`RELACOUNT` 从 4 降到 3，反映主程序内部打包的相对重定位减少。

这里的 `.dynamic` 仍是构建期静态写入的声明：单看这组回显还不能说明由谁来读取它、运行时实际找到了磁盘上哪份 `libprovider.so`，也看不出 `JMPREL` 和新增字符串具体对应 `add_bias` 还是 `bias`。这些问题接着分别通过程序头表、`LD_DEBUG` 日志以及动态符号表与重定位表核对。

## 程序表

```bash
$ readelf -W -l app-shared

Elf file type is DYN (Position-Independent Executable file)
Entry point 0x1060
There are 13 program headers, starting at offset 64

Program Headers:
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  PHDR           0x000040 0x0000000000000040 0x0000000000000040 0x0002d8 0x0002d8 R   0x8
  INTERP         0x000318 0x0000000000000318 0x0000000000000318 0x00001c 0x00001c R   0x1
      [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x000670 0x000670 R   0x1000
  LOAD           0x001000 0x0000000000001000 0x0000000000001000 0x000179 0x000179 R E 0x1000
  LOAD           0x002000 0x0000000000002000 0x0000000000002000 0x0000e4 0x0000e4 R   0x1000
  LOAD           0x002d98 0x0000000000003d98 0x0000000000003d98 0x000280 0x000288 RW  0x1000
  DYNAMIC        0x002da8 0x0000000000003da8 0x0000000000003da8 0x000210 0x000210 RW  0x8
  NOTE           0x000338 0x0000000000000338 0x0000000000000338 0x000030 0x000030 R   0x8
  NOTE           0x000368 0x0000000000000368 0x0000000000000368 0x000044 0x000044 R   0x4
  GNU_PROPERTY   0x000338 0x0000000000000338 0x0000000000000338 0x000030 0x000030 R   0x8
  GNU_EH_FRAME   0x002004 0x0000000000002004 0x0000000000002004 0x000034 0x000034 R   0x4
  GNU_STACK      0x000000 0x0000000000000000 0x0000000000000000 0x000000 0x000000 RW  0x10
  GNU_RELRO      0x002d98 0x0000000000003d98 0x0000000000003d98 0x000268 0x000268 R   0x1

 Section to Segment mapping:
  Segment Sections...
   00   
   01     .interp 
   02     .interp .note.gnu.property .note.gnu.build-id .note.ABI-tag .gnu.hash .dynsym .dynstr .gnu.version .gnu.version_r .rela.dyn .rela.plt 
   03     .init .plt .plt.got .plt.sec .text .fini 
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

程序头表给出的是加载视角下的段布局，把上一节的 `.dynamic` 静态清单接上了内核装载与动态链接器接管的启动路径：

| 关键段 / 映射 | 回显观察 | 说明的问题 |
| --- | --- | --- |
| `INTERP`（`01` 号段 `.interp`） | `/lib64/ld-linux-x86-64.so.2` | 指定启动时的动态链接器，内核先将控制权交给它 |
| `PHDR` 与 `DYNAMIC`（`06` 号段 `.dynamic`） | `Offset 0x002da8`、`VirtAddr 0x3da8` | 与上一节 `offset 0x2da8` 吻合，让动态链接器无需读节表即可在内存定位 `.dynamic` |
| 4 个 `LOAD` 段（`02`–`05` 号段） | 首个 `VirtAddr 0x0`，按 `0x1000` 对齐，权限为 `R` / `R E` / `R` / `RW` | 仍是相对基址装载的 PIE，且代码、只读元数据与可写数据按页拆分权限 |
| `02` / `03` 号 `LOAD` 段映射 | 分别包含 `.rela.plt` 与 `.plt.sec` | 为跨共享库函数调用准备的 PLT 跳转桩和重定位表已随主程序映射进内存 |
| `05` 号 `LOAD` 段与 `GNU_RELRO`（`12` 号段） | `05` 号段 `FileSiz 0x280`、`MemSiz 0x288`；`GNU_RELRO` 框住 `.init_array` / `.fini_array` / `.dynamic` / `.got` | 末尾多出 8 字节在内存中补零；`GNU_RELRO` 配合上节 `BIND_NOW`，装载期重定位后即可改回只读 |

具体结合回显，可以抓住三点：

1. **建立“内核 → 动态链接器 → `.dynamic`”的交接链**：`INTERP` 指定了 `/lib64/ld-linux-x86-64.so.2`，`PHDR` 把程序头表本身映射进进程，`DYNAMIC` 段的 `Offset 0x002da8` 直接指向前一节的 `.dynamic`。动态链接器接管后，沿着这三条线索就能拿到 `NEEDED`、`RUNPATH` 和重定位表位置。
2. **与上一节 `.dynamic` 交叉印证**：对照 04 的 `app-pie`，`app-shared` 在只读 `02` 号段多出 `.rela.plt`、在可执行 `03` 号段多出 `.plt.sec`。而且上一节 `JMPREL` 起始于 `0x658`、`PLTRELSZ` 为 `24`（`0x18`）字节，终点正好落在 `0x670`，与 `02` 号 `LOAD` 段的 `FileSiz` 完全一致；同时 `12` 号 `GNU_RELRO` 段（`R`）与上节 `FLAGS: BIND_NOW` 配套，保证启动重定位完成后把 `.dynamic`、`.got` 等只读保护起来。
3. **呈现装载蓝图及其边界**：`Elf file type is DYN`、首个 `LOAD` 段 `VirtAddr` 为 `0x0`、入口 `0x1060` 均为相对偏移，运行时需加上随机装载基址；`05` 号可写段的 `MemSiz (0x288) > FileSiz (0x280)` 也提前展示了内存补零机制（后文会继续结合 `libprovider.so` 的 `.bss` 核对）。不过程序头表仍是静态装载蓝图，运行时动态链接器实际搜到了哪份 `libprovider.so`、完成了哪些符号绑定，仍需通过下一节的 `LD_DEBUG` 日志确认。

## 观察运行时实际找到了哪份库

下面用 glibc 动态链接器的 `LD_DEBUG` 记录搜索、重定位和符号绑定。先保存完整日志，再筛选相关行。

```bash
LD_DEBUG=libs,reloc,bindings ./app-shared 2> loader.log
printf 'program exit status: %s\n' "$?"
grep -E 'libprovider\.so|binding.*(add_bias|bias)' loader.log
```

回显：
```bash
$ printf 'program exit status: %s\n' "$?"
program exit status: 0

$ grep -E 'libprovider\.so|binding.*(add_bias|bias)' loader.log
      2711:     find library=libprovider.so [0]; searching
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/plugin/opskernel/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/plugin/opskernel/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/plugin/opskernel/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/plugin/nnengine/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/plugin/nnengine/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/lib64/plugin/nnengine/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/x86_64/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/x86_64/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/opp/built-in/op_impl/ai_core/tbe/op_tiling/lib/linux/x86_64/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/common/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/common/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/common/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/driver/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/driver/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/usr/local/Ascend/driver/lib64/driver/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/devlib/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/devlib/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/home/lambertt/Ascend/cann-9.1.0/devlib/libprovider.so
      2711:       trying file=/mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/glibc-hwcaps/x86-64-v3/libprovider.so
      2711:       trying file=/mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/glibc-hwcaps/x86-64-v2/libprovider.so
      2711:       trying file=/mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so
      2711:     relocation processing: /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so (lazy)
      2711:     binding file /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0] to /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0]: normal symbol `scratch'
      2711:     binding file /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0] to /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0]: normal symbol `bias'
      2711:     binding file /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0] to /lib/x86_64-linux-gnu/libc.so.6 [0]: normal symbol `__cxa_finalize'
      2711:     binding file ./app-shared [0] to /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0]: normal symbol `bias'
      2711:     binding file ./app-shared [0] to /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0]: normal symbol `add_bias'
      2711:     calling init: /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so
      2711:     calling fini: /mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so [0]
```

这组运行日志把前两节静态看到的 `NEEDED`、`RUNPATH` 和 `INTERP` 全部落到了运行时现场，记录了 `libprovider.so` 从被找到、完成符号绑定到初始化与退出的完整过程：

| 观察项 | 实测结果 | 说明的问题 |
| --- | --- | --- |
| 程序退出状态 | `program exit status: 0` | 动态链接与跨库调用成功完成，程序正常退出 |
| 实际命中的库路径 | `/mnt/d/00_AI_Project/01_obsidian/AI-Kernel-101/lab/pre_link_load/results/dynamic_load/libprovider.so` | `RUNPATH` 中的 `$ORIGIN` 在运行时展开为 `./app-shared` 所在目录并成功命中目标库 |
| 符号绑定（`bias`） | `./app-shared` → `.../dynamic_load/libprovider.so` | 主程序引用的全局数据符号 `bias` 在运行前绑定到 `libprovider.so` |
| 符号绑定（`add_bias`） | `./app-shared` → `.../dynamic_load/libprovider.so` | 主程序调用的函数符号 `add_bias` 同样绑定到 `libprovider.so` |
| 共享库生命周期 | `relocation processing ... (lazy)` → `calling init` → `calling fini` | 加载器先完成重定位与绑定，再执行共享库初始化，退出时执行清理 |

结合回显（并对照完整 `loader.log`），可以读出四点关键机制：

1. **搜索顺序印证 `LD_LIBRARY_PATH` 优先于 `RUNPATH`**：面对 `NEEDED: [libprovider.so]`，动态链接器并不是一上来就看 `$ORIGIN`，而是先尝试了当前环境 `LD_LIBRARY_PATH` 中的 CANN / Ascend 驱动目录（完整 `loader.log` 标为 `(LD_LIBRARY_PATH)`，每个目录还会先试 `glibc-hwcaps/x86-64-v3` 和 `x86-64-v2` 子目录），全部未命中后才轮到 `app-shared` 的 `RUNPATH`（`loader.log` 标为 `(RUNPATH from file ./app-shared)`），并将 `$ORIGIN` 展开为可执行文件所在的 `dynamic_load` 目录，最终找到本地的 `libprovider.so`。这正是新工具链默认生成 `RUNPATH`（而非优先于环境变量的旧 `RPATH`）带来的运行时行为。
2. **主程序的跨库引用与 `NEEDED` 正式对上号**：日志明确记录了 `./app-shared` 对 `bias` 和 `add_bias` 的引用全部绑定到 `.../dynamic_load/libprovider.so`。对照完整 `loader.log` 可见 `app-shared` 的重定位行不带 `(lazy)`，与前文 `.dynamic` 里的 `FLAGS: BIND_NOW` 一致——主程序的这两次绑定在进入 `main` 之前就已经一次性完成。
3. **共享库自身的 PIC 绑定与 `(lazy)` 模式**：回显中还能看到 `libprovider.so` 把内部的 `scratch`、`bias` 绑定到了自己（`libprovider.so` → `libprovider.so`），把 `__cxa_finalize` 绑定到了 `/lib/x86_64-linux-gnu/libc.so.6`。共享库对自己定义的全局符号仍走动态绑定，正是 `-fPIC` 兼容运行时符号覆盖规则的体现；而它标注 `(lazy)` 则与 04 中 `libprovider.so` 的 `.dynamic` 未设 `BIND_NOW` 相互印证。
4. **共享库进入进程的完整闭环与下一步问题**：日志依次呈现了“搜索定位 → 重定位与符号绑定 → `calling init` → 执行主程序 → `calling fini`”的完整顺序。不过 `LD_DEBUG` 只告诉我们“谁绑定给了谁”，还看不出 `bias` 与 `add_bias` 在 `app-shared` 和 `libprovider.so` 的符号表中各自处于什么状态，也看不出是哪两条具体的动态重定位记录触发了这两次绑定；这些留到下一节用 `readelf --dyn-syms` 和 `readelf -r` 继续核对。

## 对照动态符号和剩余重定位

上一节的 `LD_DEBUG` 已经在运行时证明 `./app-shared` 把 `bias` 和 `add_bias` 绑定到了 `libprovider.so`。这一节回到静态 ELF 文件，查清触发那两次运行时绑定的两类底层记录：**动态符号表**与**动态重定位表**。下面三条命令分别负责：

- `readelf -W -s app-shared libprovider.so`：同时查看两份文件的 `.dynsym` 和 `.symtab`，区分运行时动态链接器实际使用的符号表与完整符号表；
- `readelf -W --dyn-syms app-shared libprovider.so`：只看 `.dynsym`，直接对照 `bias`、`add_bias` 在引用方与提供方的定义状态（`Ndx`）；
- `readelf -W -r app-pie app-shared`：拿 04 的 `app-pie` 作对照，看改用共享库后，哪些原本在链接期就能消化的引用被保留成了运行时动态重定位记录。

```bash
$ readelf -W -s app-shared libprovider.so

File: app-shared

Symbol table '.dynsym' contains 8 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34 (2)
     2: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_deregisterTMCloneTable
     3: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
     4: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND add_bias
     5: 0000000000000000     0 OBJECT  GLOBAL DEFAULT  UND bias
     6: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_registerTMCloneTable
     7: 0000000000000000     0 FUNC    WEAK   DEFAULT  UND __cxa_finalize@GLIBC_2.2.5 (3)

Symbol table '.symtab' contains 38 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS Scrt1.o
     2: 000000000000038c    32 OBJECT  LOCAL  DEFAULT    4 __abi_tag
     3: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
     4: 0000000000001090     0 FUNC    LOCAL  DEFAULT   16 deregister_tm_clones
     5: 00000000000010c0     0 FUNC    LOCAL  DEFAULT   16 register_tm_clones
     6: 0000000000001100     0 FUNC    LOCAL  DEFAULT   16 __do_global_dtors_aux
     7: 0000000000004018     1 OBJECT  LOCAL  DEFAULT   26 completed.0
     8: 0000000000003da0     0 OBJECT  LOCAL  DEFAULT   22 __do_global_dtors_aux_fini_array_entry
     9: 0000000000001140     0 FUNC    LOCAL  DEFAULT   16 frame_dummy
    10: 0000000000003d98     0 OBJECT  LOCAL  DEFAULT   21 __frame_dummy_init_array_entry
    11: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS link_main.c
    12: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
    13: 00000000000020e0     0 OBJECT  LOCAL  DEFAULT   20 __FRAME_END__
    14: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS 
    15: 0000000000003da8     0 OBJECT  LOCAL  DEFAULT   23 _DYNAMIC
    16: 0000000000002004     0 NOTYPE  LOCAL  DEFAULT   19 __GNU_EH_FRAME_HDR
    17: 0000000000003fb8     0 OBJECT  LOCAL  DEFAULT   24 _GLOBAL_OFFSET_TABLE_
    18: 0000000000004010     8 OBJECT  GLOBAL DEFAULT   25 bias_ptr
    19: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34
    20: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_deregisterTMCloneTable
    21: 0000000000004000     0 NOTYPE  WEAK   DEFAULT   25 data_start
    22: 0000000000004018     0 NOTYPE  GLOBAL DEFAULT   25 _edata
    23: 000000000000116c     0 FUNC    GLOBAL HIDDEN    17 _fini
    24: 0000000000004000     0 NOTYPE  GLOBAL DEFAULT   25 __data_start
    25: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
    26: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND add_bias
    27: 0000000000004008     0 OBJECT  GLOBAL HIDDEN    25 __dso_handle
    28: 0000000000002000     4 OBJECT  GLOBAL DEFAULT   18 _IO_stdin_used
    29: 0000000000004020     0 NOTYPE  GLOBAL DEFAULT   26 _end
    30: 0000000000001060    38 FUNC    GLOBAL DEFAULT   16 _start
    31: 0000000000000000     0 OBJECT  GLOBAL DEFAULT  UND bias
    32: 0000000000004018     0 NOTYPE  GLOBAL DEFAULT   26 __bss_start
    33: 0000000000001149    34 FUNC    GLOBAL DEFAULT   16 main
    34: 0000000000004018     0 OBJECT  GLOBAL HIDDEN    25 __TMC_END__
    35: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_registerTMCloneTable
    36: 0000000000000000     0 FUNC    WEAK   DEFAULT  UND __cxa_finalize@GLIBC_2.2.5
    37: 0000000000001000     0 FUNC    GLOBAL HIDDEN    12 _init

File: libprovider.so

Symbol table '.dynsym' contains 8 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __cxa_finalize
     2: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_registerTMCloneTable
     3: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_deregisterTMCloneTable
     4: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
     5: 0000000000004008     4 OBJECT  GLOBAL DEFAULT   19 bias
     6: 0000000000001121    24 FUNC    GLOBAL DEFAULT   10 add_bias
     7: 0000000000004010     4 OBJECT  GLOBAL DEFAULT   20 scratch

Symbol table '.symtab' contains 28 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
     2: 0000000000001040     0 FUNC    LOCAL  DEFAULT   10 deregister_tm_clones
     3: 0000000000001070     0 FUNC    LOCAL  DEFAULT   10 register_tm_clones
     4: 00000000000010b0     0 FUNC    LOCAL  DEFAULT   10 __do_global_dtors_aux
     5: 000000000000400c     1 OBJECT  LOCAL  DEFAULT   20 completed.0
     6: 0000000000003e60     0 OBJECT  LOCAL  DEFAULT   15 __do_global_dtors_aux_fini_array_entry
     7: 00000000000010f0     0 FUNC    LOCAL  DEFAULT   10 frame_dummy
     8: 0000000000003e58     0 OBJECT  LOCAL  DEFAULT   14 __frame_dummy_init_array_entry
     9: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS provider.c
    10: 00000000000010f9    40 FUNC    LOCAL  DEFAULT   10 update_scratch
    11: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
    12: 00000000000020c8     0 OBJECT  LOCAL  DEFAULT   13 __FRAME_END__
    13: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS 
    14: 0000000000003e68     0 OBJECT  LOCAL  DEFAULT   16 _DYNAMIC
    15: 0000000000004010     0 OBJECT  LOCAL  DEFAULT   19 __TMC_END__
    16: 0000000000004000     0 OBJECT  LOCAL  DEFAULT   19 __dso_handle
    17: 0000000000001000     0 FUNC    LOCAL  DEFAULT    7 _init
    18: 0000000000002000     0 NOTYPE  LOCAL  DEFAULT   12 __GNU_EH_FRAME_HDR
    19: 000000000000113c     0 FUNC    LOCAL  DEFAULT   11 _fini
    20: 0000000000003fe8     0 OBJECT  LOCAL  DEFAULT   18 _GLOBAL_OFFSET_TABLE_
    21: 0000000000004010     4 OBJECT  GLOBAL DEFAULT   20 scratch
    22: 0000000000004008     4 OBJECT  GLOBAL DEFAULT   19 bias
    23: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __cxa_finalize
    24: 0000000000001121    24 FUNC    GLOBAL DEFAULT   10 add_bias
    25: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_registerTMCloneTable
    26: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_deregisterTMCloneTable
    27: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
```

```bash
$ readelf -W --dyn-syms app-shared libprovider.so

File: app-shared

Symbol table '.dynsym' contains 8 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34 (2)
     2: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND _ITM_deregisterTMCloneTable
     3: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
     4: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND add_bias
     5: 0000000000000000     0 OBJECT  GLOBAL DEFAULT  UND bias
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
     5: 0000000000004008     4 OBJECT  GLOBAL DEFAULT   19 bias
     6: 0000000000001121    24 FUNC    GLOBAL DEFAULT   10 add_bias
     7: 0000000000004010     4 OBJECT  GLOBAL DEFAULT   20 scratch
```


```bash
$ readelf -W -r app-pie app-shared

File: app-pie

Relocation section '.rela.dyn' at offset 0x530 contains 9 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000003df0  0000000000000008 R_X86_64_RELATIVE                         1120
0000000000003df8  0000000000000008 R_X86_64_RELATIVE                         10e0
0000000000004008  0000000000000008 R_X86_64_RELATIVE                         4008
0000000000004010  0000000000000008 R_X86_64_RELATIVE                         4018
0000000000003fd8  0000000100000006 R_X86_64_GLOB_DAT      0000000000000000 __libc_start_main@GLIBC_2.34 + 0
0000000000003fe0  0000000200000006 R_X86_64_GLOB_DAT      0000000000000000 _ITM_deregisterTMCloneTable + 0
0000000000003fe8  0000000300000006 R_X86_64_GLOB_DAT      0000000000000000 __gmon_start__ + 0
0000000000003ff0  0000000400000006 R_X86_64_GLOB_DAT      0000000000000000 _ITM_registerTMCloneTable + 0
0000000000003ff8  0000000500000006 R_X86_64_GLOB_DAT      0000000000000000 __cxa_finalize@GLIBC_2.2.5 + 0

File: app-shared

Relocation section '.rela.dyn' at offset 0x580 contains 9 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000003d98  0000000000000008 R_X86_64_RELATIVE                         1140
0000000000003da0  0000000000000008 R_X86_64_RELATIVE                         1100
0000000000004008  0000000000000008 R_X86_64_RELATIVE                         4008
0000000000003fd8  0000000100000006 R_X86_64_GLOB_DAT      0000000000000000 __libc_start_main@GLIBC_2.34 + 0
0000000000003fe0  0000000200000006 R_X86_64_GLOB_DAT      0000000000000000 _ITM_deregisterTMCloneTable + 0
0000000000003fe8  0000000300000006 R_X86_64_GLOB_DAT      0000000000000000 __gmon_start__ + 0
0000000000003ff0  0000000600000006 R_X86_64_GLOB_DAT      0000000000000000 _ITM_registerTMCloneTable + 0
0000000000003ff8  0000000700000006 R_X86_64_GLOB_DAT      0000000000000000 __cxa_finalize@GLIBC_2.2.5 + 0
0000000000004010  0000000500000001 R_X86_64_64            0000000000000000 bias + 0

Relocation section '.rela.plt' at offset 0x658 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000003fd0  0000000400000007 R_X86_64_JUMP_SLOT     0000000000000000 add_bias + 0
```

把这三组回显和前文的 `.dynamic`、`LD_DEBUG` 对在一起，构建期链接器留下的每一条线索与运行时动态链接器的每一步动作就完全对上号了：

| 观察对象 | `app-shared`（引用方） | `libprovider.so`（提供方） | 与 `app-pie` / 前文回显的对照 |
| --- | --- | --- | --- |
| `.dynsym` vs `.symtab` | `.dynsym` 仅 8 条（全是外部 `UND` 符号）；`.symtab` 38 条（含 `main`、`bias_ptr` 等） | `.dynsym` 仅 8 条（含导出的 `bias`、`add_bias`、`scratch`）；`.symtab` 28 条（含 `LOCAL` 函数 `update_scratch`） | 动态链接只读映射入内存的 `.dynsym`，`LOCAL` 内部符号与未导出的主程序符号不会进入动态符号表 |
| 符号 `bias`（数据） | `.dynsym` `#5`：`OBJECT GLOBAL`，`Ndx = UND` | `.dynsym` `#5`：`OBJECT GLOBAL`，`Ndx = 19`（`.data`），`Value = 0x4008` | `app-shared` 在 `.rela.dyn` 的 `0x4010`（`bias_ptr`）留下 `R_X86_64_64 bias + 0`；而 `app-pie` 同位置只需 `R_X86_64_RELATIVE 4018` |
| 符号 `add_bias`（函数） | `.dynsym` `#4`：`FUNC GLOBAL`，`Ndx = UND` | `.dynsym` `#6`：`FUNC GLOBAL`，`Ndx = 10`（`.text`），`Value = 0x1121` | `app-shared` 在 `.rela.plt`（偏移 `0x658`）新增 1 条 `R_X86_64_JUMP_SLOT add_bias + 0`（`Offset 0x3fd0`）；`app-pie` 无 `.rela.plt` |

具体可以总结为四点：

1. **`.dynsym` 与 `.symtab` 的分工非常清楚**：`-s` 同时打印了两张表，`--dyn-syms` 只保留动态链接器真正读取的 `.dynsym`。像 `libprovider.so` 里的 `LOCAL` 函数 `update_scratch`（`.symtab` `#10`）和 `app-shared` 自身的 `main`、`bias_ptr`，都只留在 `.symtab` 中；真正跨文件动态交互的 `add_bias` 与 `bias`，则在 `app-shared` 的 `.dynsym` 里记为 `UND`，在 `libprovider.so` 的 `.dynsym` 里给出实际节号和偏移（`Ndx = 10` / `0x1121` 与 `Ndx = 19` / `0x4008`）。
2. **`0x4010`（`bias_ptr`）的重定位类型变化，解释了前文 `RELACOUNT` 为何从 4 降到 3**：在 `app-shared` 的 `.symtab` 里可以看到 `bias_ptr` 就在 `0x4010`。在 `app-pie` 中，`bias` 已被静态并入自身（`0x4018`），所以 `0x4010` 只需要一条不涉及符号查找的 `R_X86_64_RELATIVE`（共 4 条）；而在 `app-shared` 中，`bias` 改由共享库提供，这一条就变成了依赖 `.dynsym` `#5` 的 `R_X86_64_64`（`Info = 0x0000000500000001` 高 32 位正是符号索引 `5`），相对重定位也随之减少为 3 条，与 `.dynamic` 里的 `RELACOUNT: 4 → 3` 精确对应。
3. **`.rela.plt` 唯一的一条记录，精准兑现了前文的 `JMPREL`**：`app-shared` 的 `.rela.plt` 位于偏移 `0x658`、共 1 条 24 字节，与 `.dynamic` 中的 `JMPREL: 0x658`、`PLTRELSZ: 24 (bytes)`、`PLTREL: RELA` 完全一致。它的 `Info = 0x0000000400000007` 指向 `.dynsym` `#4`（`add_bias`），修补位置 `Offset = 0x3fd0` 是 `.got` 中对应的跳转槽（`R_X86_64_JUMP_SLOT`）。
4. **把构建期与运行期串成因果链（并注意 PIE 基址边界）**：对比 [03](03_link_and_relocation.md) 中 `main.o` 的静态重定位，链接成 `app-shared` 后，构建期链接器写入的是“依赖清单（`NEEDED: [libprovider.so]`）+ 未定义动态符号（`UND`）+ 两条动态重定位（`0x4010` 修 `bias`、`0x3fd0` 修 `add_bias`）”；运行时动态链接器接手后，按这两条记录在 `libprovider.so` 中查出定义并回填真实地址——正对应上一节 `LD_DEBUG` 里 `app-shared` 绑定 `bias` 和 `add_bias` 的两行日志。这里的 `Offset` 与 `Value` 都是 ELF 相对虚拟地址，由于 `app-shared` 与 `libprovider.so` 均为 `ET_DYN`，落到进程内存时还要分别加上各自的运行时装载基址。

## 把 `.bss` 对应到加载段

[02](02_sections_and_symbols.md) 里看到 `.bss` 的类型是 `NOBITS`，在磁盘文件中不占字节，但程序运行时仍需要为其中的变量分配清零后的内存空间。这次 `scratch` 定义在共享库 `libprovider.so` 中，而加载器映射文件时不看节表、只看 `PT_LOAD`。这一节用两条命令把节表里的 `.bss` 和加载段里的补零区间对上号：

- `readelf -W -S libprovider.so`：在节表中确认 `.bss` 的类型、文件偏移、虚拟地址和大小，验证它在磁盘文件中不占空间；
- `readelf -W -l libprovider.so`：在程序头表和 `Section to Segment mapping` 中找到包含 `.bss` 的可写 `LOAD` 段，对比 `FileSiz` 与 `MemSiz`，算出加载时需要在段末尾补零的范围。

```bash
$ readelf -W -S libprovider.so
There are 25 section headers, starting at offset 0x3528:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .note.gnu.property NOTE            00000000000002a8 0002a8 000020 00   A  0   0  8
  [ 2] .note.gnu.build-id NOTE            00000000000002c8 0002c8 000024 00   A  0   0  4
  [ 3] .gnu.hash         GNU_HASH        00000000000002f0 0002f0 000030 00   A  4   0  8
  [ 4] .dynsym           DYNSYM          0000000000000320 000320 0000c0 18   A  5   1  8
  [ 5] .dynstr           STRTAB          00000000000003e0 0003e0 000066 00   A  0   0  1
  [ 6] .rela.dyn         RELA            0000000000000448 000448 0000d8 18   A  4   0  8
  [ 7] .init             PROGBITS        0000000000001000 001000 00001b 00  AX  0   0  4
  [ 8] .plt              PROGBITS        0000000000001020 001020 000010 10  AX  0   0 16
  [ 9] .plt.got          PROGBITS        0000000000001030 001030 000010 10  AX  0   0 16
  [10] .text             PROGBITS        0000000000001040 001040 0000f9 00  AX  0   0 16
  [11] .fini             PROGBITS        000000000000113c 00113c 00000d 00  AX  0   0  4
  [12] .eh_frame_hdr     PROGBITS        0000000000002000 002000 00002c 00   A  0   0  4
  [13] .eh_frame         PROGBITS        0000000000002030 002030 00009c 00   A  0   0  8
  [14] .init_array       INIT_ARRAY      0000000000003e58 002e58 000008 08  WA  0   0  8
  [15] .fini_array       FINI_ARRAY      0000000000003e60 002e60 000008 08  WA  0   0  8
  [16] .dynamic          DYNAMIC         0000000000003e68 002e68 000150 10  WA  5   0  8
  [17] .got              PROGBITS        0000000000003fb8 002fb8 000030 08  WA  0   0  8
  [18] .got.plt          PROGBITS        0000000000003fe8 002fe8 000018 08  WA  0   0  8
  [19] .data             PROGBITS        0000000000004000 003000 00000c 00  WA  0   0  8
  [20] .bss              NOBITS          000000000000400c 00300c 00000c 00  WA  0   0  4
  [21] .comment          PROGBITS        0000000000000000 00300c 00002d 01  MS  0   0  1
  [22] .symtab           SYMTAB          0000000000000000 003040 0002a0 18     23  21  8
  [23] .strtab           STRTAB          0000000000000000 0032e0 000171 00      0   0  1
  [24] .shstrtab         STRTAB          0000000000000000 003451 0000d6 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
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

把 `libprovider.so` 的节表和程序头表对在一起，就能看清不占文件字节的 `.bss` 在加载时是如何变成清零内存的：

| 视角 / 条目 | 关键字段 | 数值与对应关系 |
| --- | --- | --- |
| 节表 `[19] .data` | `PROGBITS`，`Address 0x4000`，`Off 0x3000`，`Size 0x0c` | 磁盘与内存均占 12 字节，结束于文件偏移 `0x300c` / 虚拟地址 `0x400c` |
| 节表 `[20] .bss` | `NOBITS`，`Address 0x400c`，`Off 0x300c`，`Size 0x0c` | 内存占 12 字节（`0x400c`–`0x4018`），磁盘占 0 字节 |
| 节表 `[21] .comment` | `PROGBITS`，`Off 0x300c`，`Size 0x2d` | 文件偏移与 `.bss` 同为 `0x300c`，直接印证 `.bss` 在文件中不占字节 |
| 程序头 `03` 号 `LOAD` 段（`RW`） | `Offset 0x2e58`，`VirtAddr 0x3e58`，`FileSiz 0x1b4`，`MemSiz 0x1c0` | `0x2e58 + 0x1b4 = 0x300c`（到 `.data` 末尾）；`MemSiz - FileSiz = 0x0c`（12 字节），与 `.bss` 大小精确一致 |

结合回显，可以总结为三点：

1. **节表直接证明 `.bss` 在磁盘上占 0 字节**：`[19] .data` 结束于文件偏移 `0x300c`，`[20] .bss`（`NOBITS`）虽然声明了 `Size = 0x0c`（12 字节），但紧随其后的 `[21] .comment` 仍从同一个文件偏移 `0x300c` 开始，说明磁盘文件里没有为 `.bss` 写入任何字节。
2. **加载段通过 `MemSiz > FileSiz` 接管 `.bss` 补零**：`Section to Segment mapping` 显示 `.bss` 位于 `03` 号可写 `LOAD` 段的末尾。该段从文件映射的 `FileSiz = 0x1b4` 字节正好到 `.data` 末尾（`0x2e58 + 0x1b4 = 0x300c`），而内存大小 `MemSiz = 0x1c0` 比文件大小多出 `0x0c`（12）字节（虚拟地址 `0x400c`–`0x4018`），刚好覆盖 `.bss`（包含上一节符号表中位于 `0x400c` 的 `completed.0`、`0x4010` 的 `scratch` 以及对齐填充）。
3. **节表与程序头表的分工明确**：节表用来按名字查找 `.bss` 及其内部符号；而运行时加载器不读取节表，只按 `PT_LOAD` 建立映射——先把前 `0x1b4` 字节从文件映入内存，再将段末尾多出的 `0x0c` 字节统一清零，从而让 `scratch` 等未初始化数据在进程启动后天然具有零值。

完成这组 C 产物的动态加载验证后，[第 6 部分](06_back_to_ascend_c_hello_world.md)把同一套方法放回 Ascend C Hello World 的 NPU 构建产物上复盘。

# 参考链接

- [Linux ld.so 手册](https://man7.org/linux/man-pages/man8/ld.so.8.html)
- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
