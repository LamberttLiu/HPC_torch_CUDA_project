---
experiment_time: 2026-11-21
last_edit_time: 2026-12-21
description: 记录 Ascend C Hello World 的云端 NPU 构建与运行，追踪 Host ELF 中的指针、长度和内嵌的 Device ELF。
---
# Ascend C Hello World 的 NPU 构建与产物分析

同一份 `hello_world.cpp` 里，Host 通过 `hello_world<<<8, 0, stream>>>()` 发射内核，Device 侧的 `hello_world()` 打印 Block 编号。毕昇把两侧代码放在了哪里？链接成 `demo` 后，Host 怎样找到内嵌的 Device ELF？

本文沿用[编译、链接与装载](../../compile_link_load/README.md)的分析方法。先从构建日志找到毕昇生成的目标文件和可执行文件，再沿 Host 侧的指针和长度定位内嵌的 Device ELF。

## 0. 实验环境与证据来源

本次实验在云端 NPU 环境中运行，仓库根目录为 `/mnt/workspace/ai-kernel-101`。使用 [hello_world.cpp](../src/hello_world.cpp)、[CMakeLists.txt](../src/CMakeLists.txt) 和 [npu-build.sh](../npu-build.sh)。查询到主机架构为 `aarch64`。CANN 环境脚本路径为 `/home/developer/Ascend/cann/set_env.sh`。

云端实验日期为 2026-11-21。配置与构建日志中的路径分别标出 CANN 9.1.0 和 CMake 3.20.5。编译目标为 `dav-2201`，现有记录未注明实际 NPU 型号。

静态分析使用本地 WSL2（x86_64，GNU readelf 2.42）中的云端构建产物副本。构建日志、运行回显和分析结果统一保存在 `lab/hello_world/results/npu-build/`。

## 1. 在云端构建 Hello World

从仓库根目录启动脚本。脚本加载 CANN 环境，创建记录目录并保存配置、构建和运行日志。

```bash
bash lab/hello_world/npu-build.sh
```

### 1.1 配置 NPU 模式

下面两条 CMake 命令把脚本中的 `record` 展开为实际路径。

```bash
cmake -S "$PWD/lab/hello_world/src" \
  -B "$PWD/lab/hello_world/results/npu-build/build" \
  -DCMAKE_ASC_RUN_MODE=npu \
  -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
  2>&1 | tee "$PWD/lab/hello_world/results/npu-build/configure.log"
```

本次指定 `CMAKE_ASC_RUN_MODE=npu` 和 `CMAKE_ASC_ARCHITECTURES=dav-2201`。标准输出和错误输出同时显示在终端并保存到 `configure.log`。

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

```bash
cmake --build "$PWD/lab/hello_world/results/npu-build/build" \
  --verbose --parallel 1 \
  2>&1 | tee "$PWD/lab/hello_world/results/npu-build/build.log"
```

`--verbose` 让 Make 打印实际命令，`--parallel 1` 限制为单任务构建。以下从 `build.log` 摘出两次毕昇调用及构建进度，保留行号，省略第 16 行的 Make 退出目录提示。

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

第 12 行将 `hello_world.cpp` 编译为 `hello_world.cpp.o`。第 14–15 行通过 `link.txt` 把这个目标文件链接成 `demo`。第 17 行报告目标构建完成。日志只展示了两次毕昇调用，内部子命令及中间产物仍待检查。

## 2. 核对 NPU 运行回显

### 2.1 手工执行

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

### 2.2 脚本保存的输出

脚本执行 `demo` 时用 `2>&1 | tee "$record/run.log"` 保存输出。以下命令从仓库根目录读取日志和产物，后文沿用这组变量。静态分析命令省略了保存回显用的重定向和 `tee`。

```bash
export LC_ALL=C
record=lab/hello_world/results/npu-build
build="$record/build"
obj="$build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$build/demo"
```

`run.log` 中的 Host 输出与手工运行一致。以下仅摘出顺序不同的八行 Block 输出，完整日志见 `$record/run.log`。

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

两份记录中的 `aclrtSynchronizeStream` 都返回 0，Block 0 到 7 各打印一次。手工运行先看到 4–7，再看到 0–3。脚本日志中按 0–7 排列。可见的打印顺序不足以判断 Block 的实际调度顺序。

## 3. 从构建规则核对毕昇的输入和输出

执行后在云端记录目录中确认了 `configure.log`、`build.log`、`run.log` 和 `build/`。第 1 节中，毕昇编译命令带了两次 `--npu-arch=dav-2201`，链接命令只带了一次。先检查生成这两条命令的规则。

### 3.1 源文件如何交给 ASC 编译器？

在 `build/CMakeFiles/demo.dir/build.make` 中，生成 `hello_world.cpp.o` 的规则依赖 `flags.make`、源文件和 `compiler_depend.ts`。

```make
CMakeFiles/demo.dir/hello_world.cpp.o: CMakeFiles/demo.dir/flags.make
CMakeFiles/demo.dir/hello_world.cpp.o: /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
CMakeFiles/demo.dir/hello_world.cpp.o: CMakeFiles/demo.dir/compiler_depend.ts
	@$(CMAKE_COMMAND) -E cmake_echo_color --switch=$(COLOR) --green --progress-dir=/mnt/workspace/ai-kernel-101/lab/hello_world/results/npu-build/build/CMakeFiles --progress-num=$(CMAKE_PROGRESS_1) "Building ASC object CMakeFiles/demo.dir/hello_world.cpp.o"
	 /home/developer/Ascend/cann-9.1.0/bin/bisheng $(ASC_DEFINES) $(ASC_INCLUDES)  -std=c++17 $(ASC_FLAGS) -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o -MF CMakeFiles/demo.dir/hello_world.cpp.o.d -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
```

`build.log` 把这一步称为 `Building ASC object`。下面这行 `CMakeLists.txt` 将 `.cpp` 交给 ASC 编译规则，毕昇命令带有 `--asc-aicore-lang` 和 `-std=c++17`。同一次调用还通过 `-MD`、`-MF` 和 `-MT` 为 `hello_world.cpp.o` 生成依赖清单 `hello_world.cpp.o.d`。

```cmake
set_source_files_properties(hello_world.cpp PROPERTIES LANGUAGE ASC)
```

编译规则里还有三个待展开的 Make 变量。顺着 `build.make` 中的 `include CMakeFiles/demo.dir/flags.make` 找到它们的值。

```make
ASC_DEFINES =

ASC_INCLUDES =

ASC_FLAGS =  --npu-arch=dav-2201 --npu-arch=dav-2201
```

本次 `ASC_DEFINES` 和 `ASC_INCLUDES` 为空，`ASC_FLAGS` 则含有两个相同的 `--npu-arch=dav-2201`。Make 展开这个变量后，两项都出现在实际编译命令里，与 `build.log` 的回显一致。

### 3.2 哪个目标文件参与链接？

生成的 `.o` 接下来被谁使用？继续在 `build.make` 里查找 `demo` 的规则，可以看到它依赖刚才的目标文件，并通过 `cmake_link_script` 执行 `link.txt`。

```make
demo: CMakeFiles/demo.dir/hello_world.cpp.o
demo: CMakeFiles/demo.dir/build.make
demo: CMakeFiles/demo.dir/link.txt
	$(CMAKE_COMMAND) -E cmake_link_script CMakeFiles/demo.dir/link.txt --verbose=$(VERBOSE)
```

再把 `build.log` 中的毕昇调用与 `link.txt` 对照。

```bash
grep '/bin/bisheng ' "$record/build.log"
cat "$build/CMakeFiles/demo.dir/link.txt"
```

两条命令的输出分别保存在 `$record/bisheng.log` 和 `$record/link.log`。`link.txt` 与第 1.2 节日志第 15 行一致，显式输入只有 `CMakeFiles/demo.dir/hello_world.cpp.o`。命令中的相对路径从云端 `build/` 目录算起。

## 4. Host 可执行文件依赖哪些库？

### 4.1 为什么 `file` 把 `demo` 标成 shared object？

```bash
file lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o lab/hello_world/results/npu-build/build/demo
```

现场终端依次返回下面两行。为方便对照，摘录时省略了文件路径前缀：

```text
hello_world.cpp.o: ELF 64-bit LSB relocatable, ARM aarch64, version 1 (SYSV), not stripped
demo: ELF 64-bit LSB shared object, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1, for GNU/Linux 3.7.0, not stripped
```

`demo` 已经能直接运行，现场的 `file` 却把它标成 `shared object`。先对照两个文件的 ELF 头。以下从 `$record/headers.log` 摘出位宽、字节序、类型、架构和入口地址。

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

两份外层 ELF 都面向 AArch64。目标文件是 `REL`，`demo` 是 `DYN`。`readelf` 进一步标出了 `Position-Independent Executable file`。下面对照符号和动态节，一起核对 PIE 标志和直接依赖。

### 4.2 哪些符号在链接后仍需解析？

对两个文件分别执行 `nm -C`，摘出程序入口、发射和加载相关的符号以及 `fatbinData` 一组数据符号。

> [!NOTE]
> `nm` 用于列出目标文件、库或可执行文件中的符号表。
> 
> `-C`（`--demangle`）会把 C++ 修饰名还原为可读名称。输出每行依次是符号地址、类型字母和符号名。
> 
> 其中 `U` 表示未定义符号（需链接或运行时解析），`T`/`t` 表示全局/局部代码段符号，`d` 表示局部已初始化数据符号。这里先用 `nm -C` 快速对比链接前后符号的解析状态，后续定位节号（`Ndx`）、大小和重定位时再配合 `readelf`。

```bash
nm -C lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
```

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

`AscendGetFuncFromBinary` 和 `AscendLaunchKernelWithHostArgs` 在 `.o` 中是 `U`，在 `demo` 中变成 `t`，说明最终文件已经包含它们的局部代码定义。`aclInit`、`aclrtBinaryLoadFromData` 等在 `demo` 中仍是 `U`。这些未定义引用引出了下一个问题：最终文件声明了哪些动态库依赖？

### 4.3 核对 PIE 标志和动态依赖

以下从 `$record/dynamic.log` 摘出全部 `NEEDED`、`FLAGS_1` 和初始化数组条目。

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

毕昇链接命令只显式列出了 `hello_world.cpp.o`，`demo` 却声明了 12 项直接依赖，包含 `libascendcl.so`、`libruntime.so`、`libc.so.6` 和 `libstdc++.so.6`。这些记录还不能确定运行时每个符号最终绑定到哪个库、哪个地址。

## 5. Host 如何引用内嵌的 Device ELF？

### 5.1 对照链接前后的节表

`nm` 同时列出了 `hello_world` 和 `fatbinData`。要区分 Host 代码和内嵌二进制，先看两份文件的节表。以下从 `$record/sections.log` 摘出代码、数据、初始化数组及相关的符号和重定位节，保留原节编号。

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

先对照节名中带 `binary` 的两项。链接后，`.aicore_binary` 的文件偏移从 `0x700` 移到 `0x32f00`，大小保持 `0x1bf0`（7152 字节）不变。`__aicore_rel_binary` 从 `0x2698` 移到 `0x8ef8`，大小保持 `0x1591`（5521 字节）不变。那么问题来了，`fatbinData` 对应哪一个？

### 5.2 在目标文件中定位指针和长度

从 `$record/symbols.log` 摘出函数、三个数据符号及其相关节符号。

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

`main` 和 `hello_world` 都落在外层 AArch64 的第 1 节 `.text`。其中 `hello_world` 占 64 字节。三个数据符号则分布在两个节中。

| 符号 | 所在节 | 文件偏移 |
| --- | --- | --- |
| `fatbinData` | 3 · `.aicore_binary` | `0x700 + 0 = 0x700` |
| `fatbinDataPtr` | 5 · `.data` | `0x2300 + 0x8 = 0x2308` |
| `fatbinDataLength` | 5 · `.data` | `0x2300 + 0x10 = 0x2310` |

### 5.3 指针位置为什么全是零？

`.rela.data` 的 `Inf=5`，对应 `.data`。检查有没有一条重定位恰好修改 `fatbinDataPtr` 所在的 `.data+0x8`。

以下从 `$record/relocations.log` 摘出修改 `.data`、`__aicore_rel_rec` 和 `.init_array` 的三组记录，再对照 `$record/data.log` 中完整的 `.data`。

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

- **指针**在第一行后 8 字节。`readelf` 提示尚未应用重定位。`Offset=0x8` 正好落在 `fatbinDataPtr` 上，`R_AARCH64_ABS64` 要在这里写入 `.aicore_binary + 0` 的地址。`Info` 的高 32 位是 `0x0f`，对应符号表编号 15 的节符号 `.aicore_binary`，与编号 2 的 `fatbinData` 同址。
- **长度**在第二行。按小端序读取 `f0 1b 00 00 00 00 00 00` 得到 `0x1bf0`，即 7152 字节，正好等于 `.aicore_binary` 的 `Size`。

另外两条记录分别指向另一个二进制节和初始化函数。`__aicore_rel_rec` 在节内 `0x8` 处引用 `__aicore_rel_binary` 开头。`.init_array` 的第一个条目引用 `.text+0x668`，与 `cceModuleCtor` 的位置一致。

## 6. 链接成 PIE 后，指针如何指向同一段内容？

### 6.1 两个节分别落在哪个加载段？

以下从 `$record/segments.log` 摘出解释器、四个 `LOAD` 及对应的节映射。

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

### 6.2 装载时应写入什么地址？

在 `demo` 里继续查指向 `.aicore_binary` 起点 `0x62f00` 的记录。以下从 `$record/demo-relocations.log` 摘出匹配的动态重定位，再对照完整的 `.data`。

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

`demo` 的 `.data` 从虚拟地址 `0x62e30` 开始。`0x62e48` 对应的 8 字节仍为零，`0x62e50` 处仍是长度 `0x1bf0`。`.rela.dyn` 在 `0x62e48` 处有一条 `R_AARCH64_RELATIVE`，加数正好等于第 26 节的地址 `0x62f00`。

按这条记录推导，设装载偏移为 `B`，动态链接器应在 `B + 0x62e48` 写入 `B + 0x62f00`，指向 `.aicore_binary` 的起点。本次没有读取运行中进程的内存。

## 7. 提取并检查 Device ELF

### 7.1 比较链接前后的字节

先对照 `.aicore_binary` 的开头。两份输出分别保存在 `$record/object-head.log` 和 `$record/demo-head.log`。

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

两边都以 ELF 魔数 `7f 45 4c 46` 开头。左侧的 `0x0` 和 `0x62f00` 对应节表的 `Address`。要比较完整内容，需按文件偏移读取。

按节表的 `Off` 和 `Size` 提取两份 `.aicore_binary`，再逐字节比较。长度、比较结果和摘要保存在 `$record/compare.log`。

```bash
# 切换转存新的二进制
$ dd if="$obj" of="$record/obj.bin" bs=1 skip=$((0x700)) count=$((0x1bf0)) status=none
$ dd if="$demo" of="$record/demo.bin" bs=1 skip=$((0x32f00)) count=$((0x1bf0)) status=none
$ wc -c "$record/obj.bin" "$record/demo.bin"
 7152 lab/hello_world/results/npu-build/obj.bin
 7152 lab/hello_world/results/npu-build/demo.bin
14304 total
$ cmp "$record/obj.bin" "$record/demo.bin" && echo "cmp: identical"
cmp: identical
$ sha256sum "$record/obj.bin" "$record/demo.bin"
e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559  lab/hello_world/results/npu-build/obj.bin
e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559  lab/hello_world/results/npu-build/demo.bin
```

`cmp` 成功后才执行 `echo`。两份 `.aicore_binary` 的 7152 个字节完全相同，在 `demo` 中占据文件区间 `[0x32f00, 0x34af0)`。另一节 `__aicore_rel_binary` 在两份文件中的整节 SHA-256 也一致，原记录如下。

```text
__aicore_rel_binary  0a958af6ce008216813ea5e6be330e94a06dadc301184dd9e78625a9e1a3e944
```

### 7.2 区分两侧的 `hello_world`

对刚提取的 `obj.bin` 继续执行 `readelf`。两份提取结果已逐字节比对一致，这里只检查其中一份。完整回显在 `$record/inner-header.log`、`$record/inner-sections.log` 和 `$record/inner-symbols.log`。下面摘出文件类型、架构、代码和数据节、内核元数据及函数符号。

```bash
$ readelf -h "$record/obj.bin"
  Class:                             ELF64
  Type:                              EXEC (Executable file)
  Machine:                           <unknown>: 0x1029
  Entry point address:               0x0

$ readelf -W -S "$record/obj.bin"
There are 14 section headers, starting at offset 0x1870:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .text             PROGBITS        0000000000000000 0000e8 000870 00  AX  0   0  4
  [ 2] .rodata           PROGBITS        0000000000000870 000958 000043 01 AMS  0   0  8
  [ 3] .data             PROGBITS        0000000000001000 0010e8 000008 00  WA  0   0 256
  [ 5] .ascend.meta      NOTE            0000000000000000 001100 000028 00      0   0  4
  [ 8] __CCE_KernelArgSize NOTE            0000000000000000 0011e0 000004 00      0   0  4
  [ 9] __CCE_KernelMetaData NOTE            0000000000000000 0011e4 000004 00      0   0  4
  [10] .ascend.meta._Z11hello_worldv NOTE            0000000000000000 0011e8 000018 00      0   0  4

$ readelf -W -s -C "$record/obj.bin"
   Num:    Value          Size Type    Bind   Vis      Ndx Name
    37: 0000000000000000  2160 FUNC    GLOBAL DEFAULT    1 hello_world()
```

GNU readelf 2.42 将内层文件识别为 `EXEC`，对 `Machine` 只给出 `<unknown>: 0x1029`。编译目标 `dav-2201` 来自构建命令。内层的 `.ascend.meta._Z11hello_worldv` 和 `hello_world()` 则把这份 ELF 与源码中的内核联系起来。

| 在哪份 ELF 中查符号 | 函数 | 所在节 | 函数大小 |
| --- | --- | --- | --- |
| 外层 `hello_world.cpp.o` | `hello_world` | 外层 `.text + 0x37c` | 64 字节 |
| 内层 `obj.bin` | `hello_world()` | 内层 `.text + 0` | 2160 字节 |

内层 `.text` 的大小是 `0x870`，恰好等于 `hello_world()` 的 2160 字节。内层还有自己的 `.rodata`、`.data` 和元数据。Host 侧的 `fatbinDataPtr` 指向整个内层 ELF 的起点，`fatbinDataLength` 记录的是整份 ELF 的 7152 字节。

由此还能定位内核代码在 `demo` 中的文件偏移。内层 `.text` 从 `obj.bin` 的 `0xe8` 开始，所以它在 `demo` 中从 `0x32f00 + 0xe8 = 0x32fe8` 开始。

## 8. 结论与文件位置

毕昇第一次调用生成的 `.o` 已包含 Host 代码和内嵌的 Device ELF。第二次调用生成 AArch64 PIE，改变了 `.aicore_binary` 的位置，保留了全部字节。指针和长度位于外层 `.data`，动态重定位记录给出了装载时应填入的地址。

云端运行记录确认 8 个 Block 都打印了 Hello World。要确定内嵌 ELF 何时注册、何时加载，还需追踪 Host 侧读取指针和长度的代码，并核对运行时调用记录。

以下目录树列出云端脚本生成的日志与 `build/`，以及静态分析保存的文件。`report/` 在实验结束后添加，`CMakeFiles/` 只列与本次检查有关的内容。

```text
lab/hello_world/
├── npu-build.sh
├── src/
│   ├── CMakeLists.txt
│   └── hello_world.cpp
├── results/
│   └── npu-build/
│       ├── configure.log
│       ├── build.log
│       ├── run.log
│       ├── bisheng.log、link.log          构建命令摘录
│       ├── obj.bin、demo.bin              两份 .aicore_binary
│       ├── compare.log                    长度、逐字节比较与摘要
│       ├── inner-*.log                    内层 ELF 分析
│       ├── 其他 *.log                     外层 ELF 分析
│       └── build/
│           ├── CMakeCache.txt
│           ├── Makefile
│           ├── cmake_install.cmake
│           ├── autogen/
│           │   ├── custom_compile_options.ini
│           │   ├── custom_opc_options.ini
│           │   └── group_proto/
│           ├── CMakeFiles/
│           │   └── demo.dir/
│           │       ├── build.make
│           │       ├── flags.make
│           │       ├── link.txt
│           │       ├── hello_world.cpp.o
│           │       └── hello_world.cpp.o.d
│           └── demo
└── report/
```

`results/` 仅保存在本地。复跑需要先取得这次构建产物或在 NPU 环境重新构建。换用其他产物时，按实际节表更新 `dd` 的偏移和长度。

## 参考资料

- [ELF 类型定义](https://refspecs.linuxfoundation.org/elf/gabi4+/ch4.eheader.html)
- [glibc 标志定义](https://github.com/bminor/glibc/blob/master/elf/elf.h)
- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
