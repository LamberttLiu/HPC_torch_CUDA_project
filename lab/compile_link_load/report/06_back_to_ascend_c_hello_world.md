---
creat_time: 2026-12-12
experiment_time: 2026-12-19
last_edit_time: 2026-12-19
description: 把 01–05 在普通 Linux C 产物上验证过的 ELF 分析方法，回放到 Ascend C Hello World 的 NPU 构建产物。
---
# 第 6 部分：回到 Ascend C Hello World

前五部分从 C 源码生成目标文件（[01](01_obj_from_src_to_elf.md)），再依次分析节表与符号表（[02](02_sections_and_symbols.md)）、静态链接与重定位（[03](03_link_and_relocation.md)）、PIE 与共享库（[04](04_pie_and_shared_libs.md)）以及动态加载与运行时绑定（[05](05_from_link_to_load.md)）。这一部分把同一套方法放回 Ascend C Hello World 的构建产物上复盘。

这次追一个具体问题。Host 代码要用到的设备数据放在文件的什么位置？链接成 `demo` 后，怎样确认指针仍然指向同一段内容？

- **原始构建与运行**见 [2026-11-21 的云端 NPU 构建报告](../../hello_world/report/npu-build-hello-world-analysis.md)。Host 为 AArch64，毕昇路径含 `cann-9.1.0`，目标架构为 `dav-2201`。入口为 [hello_world.cpp](../../hello_world/src/hello_world.cpp)、[CMakeLists.txt](../../hello_world/src/CMakeLists.txt) 和 [npu-build.sh](../../hello_world/npu-build.sh)。
- **本次静态复查**在本地 WSL2（x86_64，GNU readelf 2.42）完成。从仓库根目录 `/mnt/e/github/AI-Kernel-101` 读取已保存的云端产物，没有重新编译或运行 `demo`。

```bash
export LC_ALL=C
record=lab/hello_world/results/npu-build
build="$record/build"
obj="$build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$build/demo"
out=lab/compile_link_load/results/ascend_c_20261219
mkdir "$out"
```

`$record` 是已有的构建目录。`$out` 是本次新建的本地目录，保存命令回显和提取出的两份二进制数据。下文省略保存回显用的 `tee` 或重定向，长表摘录处标出完整日志名。两处 `results/` 均由 Git 忽略，复跑时可另取一个目录名。

## 1. 从构建日志找到两次毕昇调用

```bash
$ grep '/bin/bisheng ' "$record/build.log"
/home/developer/Ascend/cann-9.1.0/bin/bisheng    -std=c++17 --npu-arch=dav-2201 --npu-arch=dav-2201 -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o -MF CMakeFiles/demo.dir/hello_world.cpp.o.d -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
 /home/developer/Ascend/cann-9.1.0/bin/bisheng  --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo

$ cat "$build/CMakeFiles/demo.dir/link.txt"
 /home/developer/Ascend/cann-9.1.0/bin/bisheng  --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
```

第一条调用带 `-c`，将 `hello_world.cpp` 编译为 `CMakeFiles/demo.dir/hello_world.cpp.o`。第二条以这个目标文件为输入，用 `-o demo` 指定输出，与 `link.txt` 一致。这里的相对路径都从云端的 `build/` 目录算起。

## 2. 确认外层 ELF 和 Host 依赖

先看文件头。以下从 `$out/headers.log` 摘出文件名、位宽、字节序、类型、架构和入口地址。

```bash
$ readelf -h "$obj" "$demo"
File: lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
  Class:                             ELF64
  Data:                              2's complement, little endian
  Type:                              REL (Relocatable file)
  Machine:                           AArch64
  Entry point address:               0x0

File: lab/hello_world/results/npu-build/build/demo
  Class:                             ELF64
  Data:                              2's complement, little endian
  Type:                              DYN (Position-Independent Executable file)
  Machine:                           AArch64
  Entry point address:               0x27250
```

`.o` 是可重定位文件（`REL`），`demo` 的类型是 `DYN`。两者的 `Machine` 都是 AArch64，描述的是最外层 ELF。沿用 [第 4 部分](04_pie_and_shared_libs.md) 的方法，再查 `demo` 的解释器和 PIE 标志。

以下从 `$out/segments.log` 摘出 `INTERP`、四个 `LOAD` 及其节映射，从 `$out/dynamic.log` 摘出全部 `NEEDED` 和 `FLAGS_1`。

```bash
$ readelf -W -l "$demo"
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  INTERP         0x0002a8 0x00000000000002a8 0x00000000000002a8 0x00001b 0x00001b R   0x1
      [Requesting program interpreter: /lib/ld-linux-aarch64.so.1]
  LOAD           0x000000 0x0000000000000000 0x0000000000000000 0x017244 0x017244 R   0x10000
  LOAD           0x017250 0x0000000000027250 0x0000000000027250 0x01b0d0 0x01b0d0 R E 0x10000
  LOAD           0x032320 0x0000000000052320 0x0000000000052320 0x000b10 0x000b10 RW  0x10000
  LOAD           0x032e30 0x0000000000062e30 0x0000000000062e30 0x001fd8 0x002728 RW  0x10000
 Section to Segment mapping:
  Segment Sections...
   01     .interp
   02     .interp .note.ABI-tag .dynsym .gnu.version .gnu.version_r .gnu.hash .dynstr .rela.dyn .rela.plt .rodata __aicore_rel_binary .gcc_except_table .eh_frame_hdr .eh_frame
   03     .text .init .fini .plt
   04     .fini_array .init_array .data.rel.ro .dynamic .got
   05     .data .tm_clone_table .aicore_binary __aicore_rel_rec .got.plt .bss

$ readelf -W -d "$demo"
Dynamic section at offset 0x32b40 contains 37 entries:
  Tag        Type                         Name/Value
 0x0000000000000001 (NEEDED)             Shared library: [libgcc_s.so.1]
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x0000000000000001 (NEEDED)             Shared library: [ld-linux-aarch64.so.1]
 0x0000000000000001 (NEEDED)             Shared library: [libascendcl.so]
 0x0000000000000001 (NEEDED)             Shared library: [libruntime.so]
 0x0000000000000001 (NEEDED)             Shared library: [liberror_manager.so]
 0x0000000000000001 (NEEDED)             Shared library: [libprofapi.so]
 0x0000000000000001 (NEEDED)             Shared library: [libunified_dlog.so]
 0x0000000000000001 (NEEDED)             Shared library: [libmmpa.so]
 0x0000000000000001 (NEEDED)             Shared library: [libascend_dump.so]
 0x0000000000000001 (NEEDED)             Shared library: [libc_sec.so]
 0x0000000000000001 (NEEDED)             Shared library: [libstdc++.so.6]
 0x000000006ffffffb (FLAGS_1)            Flags: PIE
```

`FLAGS_1` 中的 `PIE` 确认 `demo` 是位置无关可执行文件。`INTERP` 指定 `/lib/ld-linux-aarch64.so.1`。链接命令里只显式列出一个 `.o`，动态节却列出 12 项直接依赖，包括 `libascendcl.so` 和 `libruntime.so`。实际运行时各库从哪里加载，还要看云端的加载记录。

留意第 05 段。它是可读写的 `LOAD`，同时包含 `.data` 和 `.aicore_binary`。这两个节有什么关系？

## 3. 从指针和长度找到设备数据

### 3.1 用节表和符号表定位三个符号

以下从 `$out/sections.log` 摘出代码、数据和相关重定位节，从 `$out/symbols.log` 摘出 `main`、`hello_world`、三个数据符号及相关节符号。

```bash
$ readelf -W -S "$obj" "$demo"
File: lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .text             PROGBITS        0000000000000000 000040 000674 00  AX  0   0  4
  [ 3] .aicore_binary    PROGBITS        0000000000000000 000700 001bf0 00  WA  0   0 256
  [ 5] .data             PROGBITS        0000000000000000 002300 000018 00  WA  0   0  8
  [ 6] .rela.data        RELA            0000000000000000 004b68 000018 18   I 19   5  8
  [19] .symtab           SYMTAB          0000000000000000 004cf8 000690 18     21  42  8

File: lab/hello_world/results/npu-build/build/demo
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 8] .rela.dyn         RELA            00000000000035d0 0035d0 001a40 18   A  3   0  8
  [15] .text             PROGBITS        0000000000027250 017250 01aab4 00  AX  0   0 16
  [24] .data             PROGBITS        0000000000062e30 032e30 000030 00  WA  0   0  8
  [26] .aicore_binary    PROGBITS        0000000000062f00 032f00 001bf0 00  WA  0   0 256
  [31] .symtab           SYMTAB          0000000000000000 034ec0 008c88 18     33 313  8

$ readelf -W -s -C "$obj"
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     2: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT    3 fatbinData
     5: 0000000000000008     8 OBJECT  LOCAL  DEFAULT    5 fatbinDataPtr
     6: 0000000000000010     8 OBJECT  LOCAL  DEFAULT    5 fatbinDataLength
    15: 0000000000000000     0 SECTION LOCAL  DEFAULT    3 .aicore_binary
    16: 0000000000000000     0 SECTION LOCAL  DEFAULT    5 .data
    56: 000000000000037c    64 FUNC    GLOBAL DEFAULT    1 hello_world
    57: 00000000000003bc   660 FUNC    GLOBAL DEFAULT    1 main
```

沿用 [第 2 部分](02_sections_and_symbols.md) 定位 `bias` 的方法，在 `.o` 中用符号的 `Ndx` 查节号，再把节的 `Off` 与符号的 `Value` 相加。

| 符号 | 所在节 | 文件偏移 |
| --- | --- | --- |
| `fatbinData` | 3 · `.aicore_binary` | `0x700 + 0 = 0x700` |
| `fatbinDataPtr` | 5 · `.data` | `0x2300 + 0x8 = 0x2308` |
| `fatbinDataLength` | 5 · `.data` | `0x2300 + 0x10 = 0x2310` |

`0x2308` 告诉我们去哪里读这 8 个字节。要确定指针指向哪里，还得像 [第 3 部分](03_link_and_relocation.md) 追踪 `bias_ptr` 那样，找出修改这个位置的重定位记录。

### 3.2 为什么指针的八个字节全是零？

`.rela.data` 的 `Inf=5`，表示要修改第 5 节 `.data`。从 `$out/relocations.log` 只摘出这一组，随后显示完整的 `.data`。

```bash
$ readelf -W -r "$obj"
Relocation section '.rela.data' at offset 0x4b68 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000008  0000000f00000101 R_AARCH64_ABS64        0000000000000000 .aicore_binary + 0

$ readelf -W -x .data "$obj"
Hex dump of section '.data':
 NOTE: This section has relocations against it, but these have NOT been applied to this dump.
  0x00000000 01000000 00000000 00000000 00000000 ................
  0x00000010 f01b0000 00000000                   ........
```

- **指针**在第一行后 8 字节。`readelf` 提示尚未应用重定位。`Offset=0x8` 正好落在 `fatbinDataPtr` 上，`R_AARCH64_ABS64` 要在这里写入 `.aicore_binary + 0` 的地址。`Info` 的高 32 位是 `0x0f`，对应符号表编号 15 的节符号 `.aicore_binary`，与编号 2 的 `fatbinData` 同址。
- **长度**在第二行。按小端序读取 `f0 1b 00 00 00 00 00 00` 得到 `0x1bf0`，即 7152 字节，正好等于 `.aicore_binary` 的 `Size`。

### 3.3 链接成 PIE 后，谁来填入地址？

在 `demo` 里继续查指向 `.aicore_binary` 起点 `0x62f00` 的记录。以下从 `$out/demo-relocations.log` 摘出匹配的动态重定位，再对照完整的 `.data`。

```bash
$ readelf -W -r "$demo"
Relocation section '.rela.dyn' at offset 0x35d0 contains 280 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000062e48  0000000000000403 R_AARCH64_RELATIVE                        62f00

$ readelf -W -x .data "$demo"
Hex dump of section '.data':
  0x00062e30 00000000 00000000 00000000 00000000 ................
  0x00062e40 01000000 00000000 00000000 00000000 ................
  0x00062e50 f01b0000 00000000 00000000 00000000 ................
```

这次 `Offset` 是 `demo` 中的虚拟地址。文件里 `0x62e48` 对应的 8 字节仍为零，紧接着的 `0x62e50` 仍存着长度 `0x1bf0`。按 [第 5 部分](05_from_link_to_load.md) 的读法，动态链接器处理 `R_AARCH64_RELATIVE` 时，应在 `B + 0x62e48` 写入 `B + 0x62f00`，其中 `B` 是装载偏移。这个值指向第 26 节开头。这里根据重定位记录推导，未读取运行中的进程内存。

## 4. 链接前后，整节内容是否一致？

```bash
$ readelf -W -x .aicore_binary "$obj" | head -n 8
Hex dump of section '.aicore_binary':
  0x00000000 7f454c46 02010100 00000000 00000000 .ELF............
  0x00000010 02002910 01000000 00000000 00000000 ..).............
  0x00000020 40000000 00000000 70180000 00000000 @.......p.......
  0x00000030 00009400 40003800 03004000 0e000c00 ....@.8...@.....
  0x00000040 01000000 05000000 e8000000 00000000 ................
  0x00000050 00000000 00000000 00000000 00000000 ................

$ readelf -W -x .aicore_binary "$demo" | head -n 8
Hex dump of section '.aicore_binary':
  0x00062f00 7f454c46 02010100 00000000 00000000 .ELF............
  0x00062f10 02002910 01000000 00000000 00000000 ..).............
  0x00062f20 40000000 00000000 70180000 00000000 @.......p.......
  0x00062f30 00009400 40003800 03004000 0e000c00 ....@.8...@.....
  0x00062f40 01000000 05000000 e8000000 00000000 ................
  0x00062f50 00000000 00000000 00000000 00000000 ................
```

两边都以 ELF 魔数 `7f 45 4c 46` 开头。注意 `demo` 左侧的 `0x62f00` 是节地址。要从文件提取字节，得用节表的 `Off=0x32f00`。也可以用第 05 段换算一次，`0x32e30 + (0x62f00 - 0x62e30) = 0x32f00`。

按两份节表的 `Off` 跳过文件开头，分别读取 `Size=0x1bf0` 个字节。用 `wc` 检查实际长度，再逐字节比较，并与原构建报告中的 SHA-256 核对。

```bash
$ dd if="$obj" of="$out/obj.bin" bs=1 skip=$((0x700)) count=$((0x1bf0)) status=none
$ dd if="$demo" of="$out/demo.bin" bs=1 skip=$((0x32f00)) count=$((0x1bf0)) status=none
$ wc -c "$out/obj.bin" "$out/demo.bin"
 7152 lab/compile_link_load/results/ascend_c_20261219/obj.bin
 7152 lab/compile_link_load/results/ascend_c_20261219/demo.bin
14304 total
$ cmp "$out/obj.bin" "$out/demo.bin" && echo "cmp: identical"
cmp: identical
$ sha256sum "$out/obj.bin" "$out/demo.bin"
e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559  lab/compile_link_load/results/ascend_c_20261219/obj.bin
e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559  lab/compile_link_load/results/ascend_c_20261219/demo.bin
```

`cmp` 成功后才执行 `echo`。本次链接把 `.aicore_binary` 的文件偏移从 `0x700` 改到 `0x32f00`，7152 个字节全部相同，摘要也和原报告一致。

## 5. 回看云端 NPU 运行日志

下面是本地保存的原始 `run.log` 全文。原构建报告第 4 节另录了手工运行的终端回显，两次可见的 Block 顺序不同。

```bash
$ cat "$record/run.log"
[HOST][OK] aclInit: ret=0
[HOST][OK] aclrtSetDevice: ret=0
[HOST][OK] aclrtCreateStream: ret=0
[HOST] Kernel launch call returned; waiting for Stream completion.
[HOST][OK] aclrtSynchronizeStream: ret=0
[HOST][OK] aclrtDestroyStream: ret=0
[AIV Block 0/8] [Block (0/8)]: Hello World!!!
[AIV Block 1/8] [Block (1/8)]: Hello World!!!
[AIV Block 2/8] [Block (2/8)]: Hello World!!!
[AIV Block 3/8] [Block (3/8)]: Hello World!!!
[AIV Block 4/8] [Block (4/8)]: Hello World!!!
[AIV Block 5/8] [Block (5/8)]: Hello World!!!
[AIV Block 6/8] [Block (6/8)]: Hello World!!!
[AIV Block 7/8] [Block (7/8)]: Hello World!!!
[HOST][OK] aclrtResetDevice: ret=0
[HOST][OK] aclFinalize: ret=0
```

这份日志中，Host 侧的 `aclrtSynchronizeStream` 返回 0，Block 0 到 7 各输出一次。手工运行时先看到 Block 4 到 7，再看到 0 到 3。两份输出都不能用来推断各 Block 的实际调度顺序。

## 6. 本次复查小结

| 问题 | 本次能核对到的结果 | 证据 |
| --- | --- | --- |
| 毕昇生成了什么？ | `hello_world.cpp → hello_world.cpp.o → demo`，外层从 AArch64 REL 变成 AArch64 PIE | `build.log`、`link.txt`、`-h`、`-d` |
| Host 启动时需要什么？ | 解释器为 `/lib/ld-linux-aarch64.so.1`，动态节列出 12 项直接依赖 | `-l`、`-d` |
| 从哪里找到设备数据？ | `.o` 中的 `fatbinDataPtr` 指向 `.aicore_binary` 开头，长度为 `0x1bf0`。在 `demo` 中整节位于文件区间 `[0x32f00, 0x34af0)`，内容不变 | `-S`、`-s`、`-r`、`-x`、`cmp` |
| 云端实际打印了什么？ | 8 个 Block 各一行 Hello World | 既有 NPU `run.log` |

静态检查追到了 Host 文件里的设备数据。要继续追查运行时何时注册、加载这段数据，可以从 Host 侧读取指针和长度的代码入手，再对照云端运行记录。

### 本地文件位置

```text
lab/
├── hello_world/results/npu-build/             原有云端实验副本
│   ├── configure.log、build.log、run.log
│   └── build/
│       ├── CMakeFiles/demo.dir/               含 link.txt、hello_world.cpp.o
│       └── demo
└── compile_link_load/results/ascend_c_20261219/  本次静态复查
    ├── *.log                                 命令输出，含原 run.log 的副本
    ├── obj.bin                               从 .o 提取的 .aicore_binary
    └── demo.bin                              从 demo 提取的 .aicore_binary
```

## 参考资料

- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
