---
experiment_time: 2026-11-21
last_edit_time: 2026-12-23
description: 记录 Ascend C Hello World 在云端 NPU 上的构建和运行结果，以及在本地对目标文件和可执行文件所做的静态分析。
conclusion: 云端 NPU 上手动执行和脚本运行均通过 Stream 同步，8 个逻辑 Block 各打印一次 Hello World。毕昇在编译阶段已将完整的 Device ELF 嵌入 Host 目标文件。链接后，设备程序的文件偏移从 0x700 变为 0x32f00，7152 字节的内容逐字节一致。
---
# Ascend C Hello World 的 NPU 构建与产物分析

本次实验在云端以 NPU 模式构建并运行 Ascend C Hello World，核对 8 个逻辑 Block 的打印结果。产物回传后，在本地对比 `hello_world.cpp.o` 和 `demo`，检查 Host 侧对设备程序的引用，并提取两份内嵌的 Device ELF 做逐字节比较。

## 0. 实验环境与数据来源

云端仓库根目录为 `/mnt/workspace/ai-kernel-101`。实验使用 [hello_world.cpp](../src/hello_world.cpp)、[CMakeLists.txt](../src/CMakeLists.txt) 和 [npu-build.sh](../npu-build.sh)。

- 云端运行日期为 2026-11-21，Host 架构为 `aarch64`，实际 NPU 型号未记录。
- 云端脚本加载 `/home/developer/Ascend/cann/set_env.sh`。
- 配置与构建日志中的路径分别标明 CANN 9.1.0 和 CMake 3.20.5。编译目标为 `dav-2201`。
- 本地静态分析环境为 WSL2（x86_64），使用 GNU readelf 2.42。

本地记录位于 `lab/hello_world/results/`。整理时按云端归档 `npu-build.tar.gz` 的文件清单核对，29 个原始文件保存在 `npu-build/`，提取的二进制和分析日志保存在 `npu-build-extra/`。

## 1. 云端 NPU 构建

在云端仓库根目录执行构建脚本。脚本设置 `record="$PWD/lab/hello_world/results/npu-build"`，并创建该目录。第 1.1、1.2 节的 CMake 命令已展开 `record`。

```bash
bash lab/hello_world/npu-build.sh
```

### 1.1 配置 NPU 模式

脚本首先调用 CMake 配置 NPU 模式与目标架构，并将完整配置输出保存到 `configure.log`。

```bash
cmake -S "$PWD/lab/hello_world/src" \
  -B "$PWD/lab/hello_world/results/npu-build/build" \
  -DCMAKE_ASC_RUN_MODE=npu \
  -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
  2>&1 | tee "$PWD/lab/hello_world/results/npu-build/configure.log"
```

运行模式为 `npu`，目标架构为 `dav-2201`。脚本将标准输出和错误输出合并写入 `configure.log`，同时在终端显示。配置日志全文如下。

```
-- System processer: aarch64
-- CMAKE_ASC_COMPILER: /home/developer/Ascend/cann-9.1.0/bin/bisheng
-- ASCEND_CANN_PACKAGE_LINUX_PATH: /home/developer/Ascend/cann-9.1.0/aarch64-linux
-- CMAKE_ASC_LLD_LINKER: /home/developer/Ascend/cann-9.1.0/aarch64-linux/ccec_compiler/bin/ld.lld
-- Configuring done
-- Generating done
-- Build files have been written to: /mnt/workspace/ai-kernel-101/lab/hello_world/results/npu-build/build
```

### 1.2 编译与链接

配置完成后，脚本以串行加详细日志模式执行构建，记录实际调用的编译器和链接命令。

```bash
cmake --build "$PWD/lab/hello_world/results/npu-build/build" \
  --verbose --parallel 1 \
  2>&1 | tee "$PWD/lab/hello_world/results/npu-build/build.log"
```

本次使用 `--parallel 1` 串行构建，`--verbose` 输出实际执行的命令。`build.log` 第 11–17 行摘录如下，省略第 16 行的 Make 退出目录提示。

```bash
nl -ba lab/hello_world/results/npu-build/build.log | sed -n '11,17p'
```

```text
    11  [ 50%] Building ASC object CMakeFiles/demo.dir/hello_world.cpp.o
    12  /home/developer/Ascend/cann-9.1.0/bin/bisheng    -std=c++17 --npu-arch=dav-2201 --npu-arch=dav-2201 -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o -MF CMakeFiles/demo.dir/hello_world.cpp.o.d -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
    13  [100%] Linking ASC executable demo
    14  /opt/buildtools/cmake-3.20.5-linux-aarch64/bin/cmake -E cmake_link_script CMakeFiles/demo.dir/link.txt --verbose=1
    15   /home/developer/Ascend/cann-9.1.0/bin/bisheng  --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
    17  [100%] Built target demo
```

第 12 行将 `hello_world.cpp` 编译为 `hello_world.cpp.o`。第 14–15 行通过 `link.txt` 将该目标文件链接成 `demo`。第 17 行报告构建完成。日志记录了两次毕昇调用，未列出编译器内部的子命令和中间产物。

构建生成 `demo` 后，下一步在云端执行该程序，确认内核能够按预期完成 8 个逻辑 Block 的打印与流同步。

## 2. 云端运行记录

Host 执行 `hello_world<<<8, 0, stream>>>()`，内核打印 `GetBlockIdx()` 和 `GetBlockNum()` 的返回值。以下分别记录手动执行和脚本运行时的输出。

### 2.1 手动执行

在云端终端直接运行生成的 `demo`。

```bash
./lab/hello_world/results/npu-build/build/demo
```

```txt
[HOST][OK] aclInit: ret=0
[HOST][OK] aclrtSetDevice: ret=0
[HOST][OK] aclrtCreateStream: ret=0
[HOST] Kernel launch call returned; waiting for Stream completion.
[HOST][OK] aclrtSynchronizeStream: ret=0
[HOST][OK] aclrtDestroyStream: ret=0
[AIV Block 4/8] [Block (4/8)]: Hello World!!!
[AIV Block 5/8] [Block (5/8)]: Hello World!!!
[AIV Block 6/8] [Block (6/8)]: Hello World!!!
[AIV Block 7/8] [Block (7/8)]: Hello World!!!
[AIV Block 0/8] [Block (0/8)]: Hello World!!!
[AIV Block 1/8] [Block (1/8)]: Hello World!!!
[AIV Block 2/8] [Block (2/8)]: Hello World!!!
[AIV Block 3/8] [Block (3/8)]: Hello World!!!
[HOST][OK] aclrtResetDevice: ret=0
[HOST][OK] aclFinalize: ret=0
```

### 2.2 脚本运行

脚本在云端仓库根目录执行 `demo`，将标准输出和错误输出合并保存到 `run.log`。

```bash
./lab/hello_world/results/npu-build/build/demo 2>&1 | tee "$record/run.log"
```

本地复查时从仓库根目录设置以下变量。`record` 指向云端记录的本地副本，`extra` 指向分析结果目录。后文省略静态分析命令中保存回显的重定向和 `tee`。

```bash
export LC_ALL=C
record=lab/hello_world/results/npu-build
extra=lab/hello_world/results/npu-build-extra
mkdir -p "$extra"
build="$record/build"
obj="$build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$build/demo"
```

`$record/run.log` 中的 Host 输出与手动执行时一致。摘录其中 8 行 Block 输出。

```bash
$ cat "$record/run.log"
[AIV Block 0/8] [Block (0/8)]: Hello World!!!
[AIV Block 1/8] [Block (1/8)]: Hello World!!!
[AIV Block 2/8] [Block (2/8)]: Hello World!!!
[AIV Block 3/8] [Block (3/8)]: Hello World!!!
[AIV Block 4/8] [Block (4/8)]: Hello World!!!
[AIV Block 5/8] [Block (5/8)]: Hello World!!!
[AIV Block 6/8] [Block (6/8)]: Hello World!!!
[AIV Block 7/8] [Block (7/8)]: Hello World!!!
```

两次运行的 `aclrtSynchronizeStream` 均返回 0，Block 0 至 7 各打印一次。手动执行时先显示 4–7，再显示 0–3，脚本日志中按 0–7 排列。这些记录只反映输出的可见顺序，无法确定 Block 的调度顺序或物理核分配。现有记录未单独保存 `demo` 的进程退出码。

确认云端运行正常并将产物回传本地后，下面从构建规则出发，先核对 CMake 实际生成的编译与链接命令，再逐步拆解目标文件和可执行文件的内部结构。

## 3. 构建规则与实际命令核对

归档中包含 `configure.log`、`build.log`、`run.log` 和 `build/`。`build.log` 中的编译命令包含两次 `--npu-arch=dav-2201`，链接命令包含一次。核对范围为 `build/CMakeFiles/demo.dir/` 下的 `build.make`、`flags.make` 和 `link.txt`。

### 3.1 ASC 编译

`build.make` 中生成 `hello_world.cpp.o` 的规则摘录如下。

```make
CMakeFiles/demo.dir/hello_world.cpp.o: CMakeFiles/demo.dir/flags.make
CMakeFiles/demo.dir/hello_world.cpp.o: /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
CMakeFiles/demo.dir/hello_world.cpp.o: CMakeFiles/demo.dir/compiler_depend.ts
	@$(CMAKE_COMMAND) -E cmake_echo_color --switch=$(COLOR) --green --progress-dir=/mnt/workspace/ai-kernel-101/lab/hello_world/results/npu-build/build/CMakeFiles --progress-num=$(CMAKE_PROGRESS_1) "Building ASC object CMakeFiles/demo.dir/hello_world.cpp.o"
	 /home/developer/Ascend/cann-9.1.0/bin/bisheng $(ASC_DEFINES) $(ASC_INCLUDES)  -std=c++17 $(ASC_FLAGS) -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o -MF CMakeFiles/demo.dir/hello_world.cpp.o.d -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
```

`CMakeLists.txt` 将 `hello_world.cpp` 的语言设为 `ASC`。

```cmake
set_source_files_properties(hello_world.cpp PROPERTIES LANGUAGE ASC)
```

`build.make` 中的毕昇命令包含 `--asc-aicore-lang` 和 `-std=c++17`，并通过 `-MD`、`-MF` 和 `-MT` 生成依赖清单 `hello_world.cpp.o.d`。编译参数取自 `build.make` 引入的 `flags.make`，相关变量如下。

```make
ASC_DEFINES =

ASC_INCLUDES =

ASC_FLAGS =  --npu-arch=dav-2201 --npu-arch=dav-2201
```

`ASC_DEFINES` 和 `ASC_INCLUDES` 为空。`ASC_FLAGS` 中已经有两个相同的 `--npu-arch=dav-2201`，与 `build.log` 第 12 行一致。

### 3.2 链接

`build.make` 中的 `demo` 目标依赖 `hello_world.cpp.o`，链接时通过 `cmake_link_script` 执行 `link.txt`。以下摘录依赖项和链接命令。

```make
demo: CMakeFiles/demo.dir/hello_world.cpp.o
demo: CMakeFiles/demo.dir/build.make
demo: CMakeFiles/demo.dir/link.txt
	$(CMAKE_COMMAND) -E cmake_link_script CMakeFiles/demo.dir/link.txt --verbose=$(VERBOSE)
```

从构建日志提取毕昇调用，与 `link.txt` 对照。

```bash
grep '/bin/bisheng ' "$record/build.log"
cat "$build/CMakeFiles/demo.dir/link.txt"
```

两条命令的输出分别保存在 `$extra/bisheng.log` 和 `$extra/link.log`。

`link.txt` 的内容如下。

```text
/home/developer/Ascend/cann-9.1.0/bin/bisheng  --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
```

该命令与 `build.log` 第 15 行一致，显式输入只有 `CMakeFiles/demo.dir/hello_world.cpp.o`，相对路径以云端 `build/` 为基准。

至此可以确认，构建过程只包含“编译单个 `.o`”和“链接生成 `demo`”两步，且 `link.txt` 中未显式列出任何运行库。接下来从外层 ELF 的文件类型、符号表和动态依赖入手，看毕昇在这两步里为 Host 侧生成并补入了哪些内容。

## 4. Host ELF 类型、符号与动态依赖

### 4.1 ELF 文件类型

先用 `file` 检查链接前后的两份文件，确认它们的目标架构与基本格式。

```bash
file lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o lab/hello_world/results/npu-build/build/demo
```

现场终端输出如下，省略文件路径前缀。

```text
hello_world.cpp.o: ELF 64-bit LSB relocatable, ARM aarch64, version 1 (SYSV), not stripped
demo: ELF 64-bit LSB shared object, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1, for GNU/Linux 3.7.0, not stripped
```

`file` 将 `demo` 标为 `shared object`。`readelf -h` 的结果摘自 `$extra/headers.log`，保留位宽、字节序、文件类型、架构和入口地址。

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

两份文件均为小端 ELF64，目标机器为 AArch64。`hello_world.cpp.o` 的类型为 `REL`，`demo` 的类型为 `DYN`，`readelf` 将其标为 `Position-Independent Executable file`。

### 4.2 链接前后的符号表

分别执行 `nm -C`，摘录程序入口、内核发射、二进制加载以及 `fatbinData` 相关符号。

> [!NOTE]
> `nm` 用于列出目标文件、库或可执行文件中的符号表。
> 
> `-C`（`--demangle`）会把 C++ 修饰名还原为可读名称。输出每行依次是符号地址、类型字母和符号名。
> 
> 其中 `U` 表示未定义符号（需链接或运行时解析），`T`/`t` 表示全局/局部代码段符号，`d` 表示局部已初始化数据符号。这里先用 `nm -C` 快速对比链接前后符号的解析状态，后续定位节号（`Ndx`）、大小和重定位时再配合 `readelf`。

```bash
nm -C lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
```

回显：
```text
                 U AscendGetFuncFromBinary
                 U AscendLaunchKernelWithHostArgs
0000000000000000 t BishengDevBinaryEagerRegister
0000000000000088 t BishengLaunchKernelWithHostArgs
000000000000037c T hello_world
0000000000000008 d fatbinDataPtr
0000000000000010 d fatbinDataLength
                 U aclInit
                 U aclrtBinaryLoadFromData
                 U aclrtGetFuncBySymbol
                 U aclrtLaunchKernelWithHostArgs
0000000000000668 t cceModuleCtor
0000000000000000 d fatbinData
00000000000003bc T main
```

```bash
nm -C lab/hello_world/results/npu-build/build/demo
```

回显：
```text
0000000000028c24 t AscendGetFuncFromBinary
0000000000028e08 t AscendLaunchKernelWithHostArgs
00000000000276e0 T hello_world
0000000000027250 T _start
                 U aclInit
                 U aclrtBinaryLoadFromData
                 U aclrtGetFuncBySymbol
                 U aclrtLaunchKernelWithHostArgs
0000000000027720 T main
```

`AscendGetFuncFromBinary` 和 `AscendLaunchKernelWithHostArgs` 在 `.o` 中均为未定义符号（`U`），链接后在 `demo` 中均有本地代码定义（`t`）。`aclInit`、`aclrtBinaryLoadFromData`、`aclrtGetFuncBySymbol` 和 `aclrtLaunchKernelWithHostArgs` 在两份文件中均为 `U`。

这说明链接阶段已经把 `AscendGetFuncFromBinary`、`AscendLaunchKernelWithHostArgs` 等包装函数静态链入了 `demo` 内部，而 `aclInit`、`aclrtBinaryLoadFromData` 等底层 ACL 接口仍留到运行时由动态库解析。

### 4.3 PIE 标志和直接依赖

接着查看 `demo` 的动态节，确认上述未定义符号对应哪些共享库，并核对 PIE 标志与初始化数组。以下从 `$extra/dynamic.log` 摘出全部 `NEEDED`、`FLAGS_1` 和初始化数组条目。

```bash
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
 0x0000000000000019 (INIT_ARRAY)         0x52328
 0x000000000000001b (INIT_ARRAYSZ)       24 (bytes)
```

`DT_FLAGS_1` 设置了 `DF_1_PIE`，确认 `demo` 是 PIE。入口地址 `0x27250` 与 `nm` 中的 `_start` 一致。

`link.txt` 只显式列出 `hello_world.cpp.o`。`demo` 的动态节含 12 项 `NEEDED`，其中包括 `libascendcl.so`、`libruntime.so`、`libc.so.6` 和 `libstdc++.so.6`。本次未跟踪运行时的符号绑定。

可见即使 `link.txt` 未显式指定库选项，毕昇驱动在链接时仍自动注入了 `libascendcl.so`、`libruntime.so` 等运行库。确认外层 ELF 为 AArch64 程序后，下一步需要追查 NPU 执行的设备代码藏在文件的哪一节，以及 Host 侧通过哪些符号和重定位引用它。

## 5. 目标文件中的 Device ELF 与 Host 引用

前面在符号表中已经看到 `fatbinData`、`fatbinDataPtr` 和 `fatbinDataLength`。本节通过节表、符号位置和重定位记录，把内嵌设备二进制与 Host 侧对它的引用逐一对应起来。

### 5.1 链接前后的节表

`$extra/sections.log` 记录了 `.o` 和 `demo` 的节表。以下摘录代码、数据、初始化数组及相关符号表和重定位节，保留原节编号。

```bash
$ readelf -W -S "$obj" "$demo"
File: lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
There are 22 section headers, starting at offset 0x57b8:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .text             PROGBITS        0000000000000000 000040 000674 00  AX  0   0  4
  [ 2] .rela.text        RELA            0000000000000000 003c50 000f18 18   I 19   1  8
  [ 3] .aicore_binary    PROGBITS        0000000000000000 000700 001bf0 00  WA  0   0 256
  [ 5] .data             PROGBITS        0000000000000000 002300 000018 00  WA  0   0  8
  [ 6] .rela.data        RELA            0000000000000000 004b68 000018 18   I 19   5  8
  [13] __aicore_rel_binary PROGBITS      0000000000000000 002698 001591 00   A  0   0  8
  [14] __aicore_rel_rec  PROGBITS        0000000000000000 003c30 000018 00 WAo  0   0  8
  [15] .rela__aicore_rel_rec RELA        0000000000000000 004cc8 000018 18   I 19  14  8
  [16] .init_array       INIT_ARRAY      0000000000000000 003c48 000008 00  WA  0   0  8
  [17] .rela.init_array  RELA            0000000000000000 004ce0 000018 18   I 19  16  8
  [19] .symtab           SYMTAB          0000000000000000 004cf8 000690 18     21  42  8

File: lab/hello_world/results/npu-build/build/demo
There are 34 section headers, starting at offset 0x5c5c8:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .interp           PROGBITS        00000000000002a8 0002a8 00001b 00   A  0   0  1
  [ 8] .rela.dyn         RELA            00000000000035d0 0035d0 001a40 18   A  3   0  8
  [11] __aicore_rel_binary PROGBITS      0000000000008ef8 008ef8 001591 00   A  0   0  8
  [15] .text             PROGBITS        0000000000027250 017250 01aab4 00  AX  0   0 16
  [20] .init_array       INIT_ARRAY      0000000000052328 032328 000018 00  WA  0   0  8
  [22] .dynamic          DYNAMIC         0000000000052b40 032b40 000250 10  WA  7   0  8
  [24] .data             PROGBITS        0000000000062e30 032e30 000030 00  WA  0   0  8
  [26] .aicore_binary    PROGBITS        0000000000062f00 032f00 001bf0 00  WA  0   0 256
  [27] __aicore_rel_rec  PROGBITS        0000000000064af0 034af0 000018 00 WAo  0   0  8
  [31] .symtab           SYMTAB          0000000000000000 034ec0 008c88 18     33 313  8
```

链接后，两个二进制节的文件偏移均发生变化，长度不变。内容比较结果见第 7.1 节。

| 节名 | `.o` 文件偏移 | `demo` 文件偏移 | 链接前后长度 |
| --- | ---: | ---: | ---: |
| `.aicore_binary` | `0x700` | `0x32f00` | `0x1bf0`（7152 字节） |
| `__aicore_rel_binary` | `0x2698` | `0x8ef8` | `0x1591`（5521 字节） |

### 5.2 目标文件中的符号位置

节表显示出 `.aicore_binary` 等自定义节的位置后，下面从 `$extra/symbols.log` 摘出函数、三个数据符号及其相关节符号，定位 `main`、`hello_world` 和 `fatbinData` 相关符号分别落在哪一节。

```bash
$ readelf -W -s -C "$obj"
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     2: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT    3 fatbinData
     5: 0000000000000008     8 OBJECT  LOCAL  DEFAULT    5 fatbinDataPtr
     6: 0000000000000010     8 OBJECT  LOCAL  DEFAULT    5 fatbinDataLength
    15: 0000000000000000     0 SECTION LOCAL  DEFAULT    3 .aicore_binary
    16: 0000000000000000     0 SECTION LOCAL  DEFAULT    5 .data
    23: 0000000000000668    12 FUNC    LOCAL  DEFAULT    1 cceModuleCtor
    56: 000000000000037c    64 FUNC    GLOBAL DEFAULT    1 hello_world
    57: 00000000000003bc   660 FUNC    GLOBAL DEFAULT    1 main
```

`main` 和 `hello_world` 均位于外层目标文件的第 1 节 `.text`，其中 `hello_world` 占 64 字节。`fatbinData` 位于第 3 节 `.aicore_binary` 起点，指针和长度位于第 5 节 `.data`。按节表的 `Off` 和符号表的 `Value` 计算文件偏移如下。

| 符号 | 所在节 | 文件偏移 |
| --- | --- | --- |
| `fatbinData` | 3 · `.aicore_binary` | `0x700 + 0 = 0x700` |
| `fatbinDataPtr` | 5 · `.data` | `0x2300 + 0x8 = 0x2308` |
| `fatbinDataLength` | 5 · `.data` | `0x2300 + 0x10 = 0x2310` |

### 5.3 `.data` 内容与重定位记录

确认 `fatbinDataPtr` 和 `fatbinDataLength` 位于 `.data` 后，下面核对 `.data` 的原始字节及相关重定位记录，看指针和长度在目标文件中是如何填写的。`.rela.data` 的 `Inf=5`，对应第 5 节 `.data`。以下摘录 `$extra/relocations.log` 中涉及 `.data`、`__aicore_rel_rec` 和 `.init_array` 的三组记录，以及 `$extra/data.log` 中的完整 `.data` 内容。

```bash
$ readelf -W -r "$obj"
Relocation section '.rela.data' at offset 0x4b68 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000008  0000000f00000101 R_AARCH64_ABS64        0000000000000000 .aicore_binary + 0

Relocation section '.rela__aicore_rel_rec' at offset 0x4cc8 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000008  0000002000000101 R_AARCH64_ABS64        0000000000000000 __aicore_rel_binary + 0

Relocation section '.rela.init_array' at offset 0x4ce0 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000000  0000000e00000101 R_AARCH64_ABS64        0000000000000000 .text + 668

$ readelf -W -x .data "$obj"
Hex dump of section '.data':
 NOTE: This section has relocations against it, but these have NOT been applied to this dump.
  0x00000000 01000000 00000000 00000000 00000000 ................
  0x00000010 f01b0000 00000000                   ........
```

- **指针**　`fatbinDataPtr` 位于 `.data + 0x8`，文件中的 8 字节全为零。`readelf` 提示该转储尚未应用重定位。该位置有一条 `R_AARCH64_ABS64` 记录，目标为 `.aicore_binary + 0`。`Info` 的高 32 位为 `0x0f`，对应第 15 号节符号 `.aicore_binary`，与第 2 号符号 `fatbinData` 同址。
- **长度**　`fatbinDataLength` 位于 `.data + 0x10`。按小端序读取 `f0 1b 00 00 00 00 00 00`，值为 `0x1bf0`（7152 字节），与 `.aicore_binary` 的长度一致。

`__aicore_rel_rec` 在节内偏移 `0x8` 处引用 `__aicore_rel_binary` 起点。`.init_array` 的第一个条目引用 `.text + 0x668`，与 `cceModuleCtor` 的位置一致。

在目标文件中，`fatbinDataPtr` 的指针位仍是全零，仅靠重定位记录指向 `.aicore_binary`。链接成 PIE 可执行文件 `demo` 后，该节的文件偏移已经变化，下一节继续追踪加载段和动态重定位，看进程装载时如何把这个指针修正到位。

## 6. 可执行文件的加载段与动态重定位

### 6.1 程序头与节映射

为确认 `.data` 和 `.aicore_binary` 在进程启动时如何映射到虚拟地址空间，以下从 `$extra/segments.log` 摘出解释器、四个 `LOAD` 及对应的节映射。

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
```

`INTERP` 指定 `/lib/ld-linux-aarch64.so.1`。`__aicore_rel_binary` 落在只读的 02 段，`.aicore_binary` 和 `.data` 同在可读写的 05 段。用 05 段的 `Offset` 和 `VirtAddr` 换算，`0x32e30 + (0x62f00 - 0x62e30) = 0x32f00`，与 `.aicore_binary` 的文件偏移一致。

```text
File (Offset)                           Virtual Memory (VirtAddr)
0x32e30 +-------------------------+     0x62e30 +-------------------------+
        | Segment 05 start (.data)|  ========>  | Segment 05 start (.data)|
        |        + 0xd0           |             |        + 0xd0           |
0x32f00 +-------------------------+     0x62f00 +-------------------------+
        | .aicore_binary          |  ========>  | .aicore_binary          |
        +-------------------------+             +-------------------------+
        (0x32e30 + 0xd0 = 0x32f00)              (0x62f00 - 0x62e30 = 0xd0)
```

### 6.2 `demo` 中的指针与长度

确认两节落在同一个可读写加载段后，再检查 `demo` 中的动态重定位记录和 `.data` 内容，看目标文件里的静态重定位被链接器改写成了什么。`$extra/demo-relocations.log` 中有一条加数为 `0x62f00` 的动态重定位记录。以下摘录该条记录和 `$extra/demo-data.log` 中的完整 `.data` 内容。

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

**文件检查结果**　`demo` 的 `.data` 从虚拟地址 `0x62e30` 开始。`0x62e48` 对应的 8 字节为零，`0x62e50` 处的长度为 `0x1bf0`。`.rela.dyn` 在 `0x62e48` 处有一条 `R_AARCH64_RELATIVE`，加数等于第 26 节 `.aicore_binary` 的地址 `0x62f00`。

**装载地址推导**　设装载偏移为 `B`，按该记录，动态链接器应在 `B + 0x62e48` 写入 `B + 0x62f00`，指向 `.aicore_binary` 的起点。本次没有读取运行中进程的内存。

至此已经把 Host 侧定位 `.aicore_binary` 的引用链（文件偏移、加载段虚拟地址与动态重定位）串通。最后需要把链接前后的 `.aicore_binary` 字节直接提取出来，核对链接是否改动了设备程序，并解析内层文件确认其中包含设备侧的 `hello_world()`。

## 7. 提取并检查 Device ELF

### 7.1 比较链接前后的字节

先查看链接前后两份 `.aicore_binary` 开头的十六进制内容，确认其文件头特征。`.aicore_binary` 的开头分别保存在 `$extra/object-head.log` 和 `$extra/demo-head.log`。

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

两份转储均以 ELF 魔数 `7f 45 4c 46` 开头。左侧的 `0x0` 和 `0x62f00` 对应节表的 `Address`。

按节表的 `Off` 和 `Size` 提取两份 `.aicore_binary`。`$extra/compare.log` 保存了长度、逐字节比较结果和摘要。文件归类后已按新路径复核，摘要未变。

```bash
# 二进制切片
$ dd if="$obj" of="$extra/obj.bin" bs=1 skip=$((0x700)) count=$((0x1bf0)) status=none
$ dd if="$demo" of="$extra/demo.bin" bs=1 skip=$((0x32f00)) count=$((0x1bf0)) status=none
$ wc -c "$extra/obj.bin" "$extra/demo.bin"
 7152 lab/hello_world/results/npu-build-extra/obj.bin
 7152 lab/hello_world/results/npu-build-extra/demo.bin
14304 total
$ cmp "$extra/obj.bin" "$extra/demo.bin" && echo "cmp: identical"
cmp: identical
$ sha256sum "$extra/obj.bin" "$extra/demo.bin"
e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559  lab/hello_world/results/npu-build-extra/obj.bin
e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559  lab/hello_world/results/npu-build-extra/demo.bin
```

`cmp` 返回 0，两份 `.aicore_binary` 的 7152 个字节完全相同。该节在 `demo` 中的文件区间为 `[0x32f00, 0x34af0)`。另一节 `__aicore_rel_binary` 在两份文件中的整节 SHA-256 也一致，原记录如下。

```text
__aicore_rel_binary  0a958af6ce008216813ea5e6be330e94a06dadc301184dd9e78625a9e1a3e944
```

### 7.2 内层 ELF 与两侧的 `hello_world` 符号

确认两份切片逐字节一致且以 ELF 魔数开头后，以 `obj.bin` 为代表解析内层 ELF，核对其中包含的设备侧内核信息。以下摘录文件头、代码和数据节、内核元数据及函数符号，完整回显见 `$extra/inner-header.log`、`$extra/inner-sections.log` 和 `$extra/inner-symbols.log`。

```bash
$ readelf -h "$extra/obj.bin"
  Class:                             ELF64
  Type:                              EXEC (Executable file)
  Machine:                           <unknown>: 0x1029
  Entry point address:               0x0

$ readelf -W -S "$extra/obj.bin"
There are 14 section headers, starting at offset 0x1870:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .text             PROGBITS        0000000000000000 0000e8 000870 00  AX  0   0  4
  [ 2] .rodata           PROGBITS        0000000000000870 000958 000043 01 AMS  0   0  8
  [ 3] .data             PROGBITS        0000000000001000 0010e8 000008 00  WA  0   0 256
  [ 5] .ascend.meta      NOTE            0000000000000000 001100 000028 00      0   0  4
  [ 8] __CCE_KernelArgSize NOTE            0000000000000000 0011e0 000004 00      0   0  4
  [ 9] __CCE_KernelMetaData NOTE            0000000000000000 0011e4 000004 00      0   0  4
  [10] .ascend.meta._Z11hello_worldv NOTE            0000000000000000 0011e8 000018 00      0   0  4

$ readelf -W -s -C "$extra/obj.bin"
   Num:    Value          Size Type    Bind   Vis      Ndx Name
    37: 0000000000000000  2160 FUNC    GLOBAL DEFAULT    1 hello_world()
```

GNU readelf 2.42 将内层文件识别为 `EXEC`，`Machine` 显示 `<unknown>: 0x1029`。目标架构 `dav-2201` 取自构建命令。内层 ELF 中同时存在 `.ascend.meta._Z11hello_worldv` 和函数符号 `hello_world()`。

| 文件 | 函数符号 | 节内位置 | 函数大小 |
| --- | --- | --- | --- |
| 外层 `hello_world.cpp.o` | `hello_world` | 外层 `.text + 0x37c` | 64 字节 |
| 内层 `obj.bin` | `hello_world()` | 内层 `.text + 0` | 2160 字节 |

内层 `.text` 长度为 `0x870`（2160 字节），与 `hello_world()` 的大小一致。`fatbinDataLength` 记录的 7152 字节覆盖整份内层 ELF，包含 `.text`、`.rodata`、`.data` 和元数据等内容。

内层 `.text` 在 `obj.bin` 中的文件偏移为 `0xe8`。按第 5.1 节记录的节偏移计算，内核代码在 `demo` 中的起始文件偏移为 `0x32f00 + 0xe8 = 0x32fe8`。

## 8. 实验结论与文件位置

本次使用 CANN 9.1.0，以 `dav-2201` 为编译目标，在云端构建并运行了 Hello World。结合两次运行记录和回传的构建产物，得到以下结论。

### 实验结论

- 手动执行和脚本运行时，`aclrtSynchronizeStream` 均返回 0，Block 0 至 7 各打印一次 Hello World。手动执行时先显示 4–7，再显示 0–3，脚本日志中按 0–7 排列。两次输出的内容一致，显示顺序不同，无法据此确定 Block 的调度顺序和物理核分配。
- 毕昇编译生成的 `hello_world.cpp.o` 已同时包含 AArch64 的 Host 代码和完整的 Device ELF。链接成 `demo` 后，`.aicore_binary` 的文件偏移从 `0x700` 变为 `0x32f00`。从两个文件中分别提取该节，长度均为 7152 字节，`cmp` 确认内容逐字节一致。
- 外层目标文件中的 `hello_world` 占 64 字节，内层 Device ELF 中的 `hello_world()` 占 2160 字节。符号表和重定位记录表明，Host 侧的 `fatbinDataPtr` 引用内层 ELF 的起点，`fatbinDataLength` 记录整份 ELF 的长度，因此该引用范围还包括 ELF 头、数据和内核元数据。
- 本次未检查毕昇内部的编译步骤，也未读取运行中的进程内存。装载后的指针值由 `demo` 中的动态重定位记录推导得出。设备程序何时注册、何时加载到 NPU，仍需结合读取指针和长度的代码及运行时调用记录确认。

可以用视化图，把文件的构建和嵌入关系画出来：

```mermaid
flowchart TD
    A[hello_world.cpp.o] --> B[bisheng 驱动链接]
    B --> C

    subgraph C["demo（ET_DYN / PIE）"]
        D[main]
        E[hello_world Host 函数]
        F[UND aclInit]
        G[UND aclrtBinaryLoadFromData]
        H[UND aclrtLaunchKernelWithHostArgs]
        I[".aicore_binary<br/>内嵌 Device ELF"]
        D --> E
        D --> F
        E --> G
        E --> H
    end

    subgraph J["Ascend 运行时相关共享库"]
        K[libascendcl.so]
        L[libruntime.so]
        M[其他共享库]
    end

    F -.动态绑定.-> J
    G -.动态绑定.-> J
    H -.动态绑定.-> J
    I -.提供设备侧二进制.-> N[NPU Kernel 执行]
    J --> N

    style C fill:#e8f1ff,stroke:#2563eb
    style J fill:#fff3dc,stroke:#d97706
    style I fill:#dcfce7,stroke:#16a34a
```

### 文件位置

以下列出本地保留的云端构建产物、运行日志和静态分析文件。`CMakeFiles/` 只列本次检查涉及的文件。

```text
lab/hello_world/
├── npu-build.sh
├── src/
│   ├── CMakeLists.txt
│   └── hello_world.cpp
├── results/
│   ├── npu-build/
│   │   ├── configure.log
│   │   ├── build.log
│   │   ├── run.log
│   │   └── build/
│   │       ├── CMakeCache.txt
│   │       ├── Makefile
│   │       ├── cmake_install.cmake
│   │       ├── autogen/
│   │       │   ├── custom_compile_options.ini
│   │       │   ├── custom_opc_options.ini
│   │       │   └── group_proto/
│   │       ├── CMakeFiles/
│   │       │   └── demo.dir/
│   │       │       ├── build.make
│   │       │       ├── flags.make
│   │       │       ├── link.txt
│   │       │       ├── hello_world.cpp.o
│   │       │       └── hello_world.cpp.o.d
│   │       └── demo
│   └── npu-build-extra/
│       ├── bisheng.log、link.log          构建命令摘录
│       ├── obj.bin、demo.bin              两份 .aicore_binary
│       ├── compare.log                    长度、逐字节比较与摘要
│       ├── inner-*.log                    内层 ELF 分析
│       └── 其他 *.log                     外层 ELF 分析与反汇编
└── report/
```

`results/` 仅保存在本地。复核本次结果使用 `npu-build/` 中的原始文件。重新构建后，`dd` 的偏移和长度以新产物的节表为准。

## 参考资料

- [编译、链接与装载](../../compile_link_load/README.md)
- [异构程序的构建、封装与装载](../../../knowledge/heterogeneous_execution/build_and_load.md)
- [ELF 类型定义](https://refspecs.linuxfoundation.org/elf/gabi4+/ch4.eheader.html)
- [glibc 标志定义](https://github.com/bminor/glibc/blob/master/elf/elf.h)
- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
