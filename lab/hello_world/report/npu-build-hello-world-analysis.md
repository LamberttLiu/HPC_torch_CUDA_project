---
experiment_time: 2026-11-21
last_edit_time: 2026-12-21
description: 记录 Ascend C Hello World 的云端 NPU 构建与运行，追踪 Host ELF 中的指针、长度和内嵌的 Device ELF。
---
# Ascend C Hello World 的 NPU 构建与产物分析

同一份 `hello_world.cpp` 里，Host 通过 `hello_world<<<8, 0, stream>>>()` 发射内核，Device 侧的 `hello_world()` 打印 Block 编号。毕昇把两侧代码放在了哪里？链接成 `demo` 后，Host 怎样找到内嵌的 Device ELF？

本文沿用[编译、链接与装载](../../compile_link_load/README.md)的分析方法。第 1–5 节保留云端 NPU 实验现场，第 6–9 节按问题对照构建记录和本地静态复查，第 10 节打开内层 ELF。

## 0. 实验环境与证据来源

本次实验在云端 NPU 环境中运行，仓库根目录为 `/mnt/workspace/ai-kernel-101`。使用 [hello_world.cpp](../src/hello_world.cpp)、[CMakeLists.txt](../src/CMakeLists.txt) 和 [npu-build.sh](../npu-build.sh)。查询到主机架构为 `aarch64`。CANN 环境脚本路径为 `/home/developer/Ascend/cann/set_env.sh`。

脚本将日志和构建产物保存到 `lab/hello_world/results/npu-build`。

云端实验日期为 2026-11-21。配置与构建日志中的路径分别标出 CANN 9.1.0 和 CMake 3.20.5。编译目标为 `dav-2201`，现有记录未注明实际 NPU 型号。

2026-12-19 在本地 WSL2（x86_64，GNU readelf 2.42）从仓库根目录读取云端产物副本，2026-12-21 复查内层 ELF。两次本地检查都没有重新构建或运行 `demo`。下文将本地回显标为“本地复查”，长输出注明摘录范围。

## 1. 启动脚本，创建记录目录

在云端仓库根目录运行：

```bash
bash lab/hello_world/npu-build.sh
```

## 2. CMake 配置

脚本内执行的命令（把脚本中的 `record` 展开为实际路径）：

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

## 3. 编译与链接

配置结束后脚本继续运行：

```bash
cmake --build "$PWD/lab/hello_world/results/npu-build/build" \
  --verbose --parallel 1 \
  2>&1 | tee "$PWD/lab/hello_world/results/npu-build/build.log"
```

- `--verbose` 保留实际编译和链接命令；
- `--parallel 1` 让输出按单任务顺序排列。

`build.log` 记录了两次毕昇调用，分别用于编译和链接。以下摘录省略了 Make 进入和离开目录等行：

```txt
[50%] Building ASC object CMakeFiles/demo.dir/hello_world.cpp.o
/home/developer/Ascend/cann-9.1.0/bin/bisheng -std=c++17 --npu-arch=dav-2201 --npu-arch=dav-2201 -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o -MF CMakeFiles/demo.dir/hello_world.cpp.o.d -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
[100%] Linking ASC executable demo
/opt/buildtools/cmake-3.20.5-linux-aarch64/bin/cmake -E cmake_link_script CMakeFiles/demo.dir/link.txt --verbose=1
/home/developer/Ascend/cann-9.1.0/bin/bisheng --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
[100%] Built target demo
```

编译调用以 `.cpp` 为输入生成 `.o`，链接调用以 `.o` 为输入生成 `demo`。结尾的 `[100%] Built target demo` 表示目标构建完成。

`build/CMakeFiles/demo.dir/flags.make` 保存编译选项，同目录下的 `link.txt` 保存链接命令，`hello_world.cpp.o.d` 保存编译依赖。

## 4. 运行 `demo` 并核对回显

先在云端终端直接执行：

```bash
./lab/hello_world/results/npu-build/build/demo
```

终端显示 Host 侧 ACL 调用成功，并输出 Block 0 到 Block 7 的八行 Hello World。脚本运行 `demo` 时也将程序输出写入云端的 `run.log`。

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

### 本地复查 · 脚本保存的 `run.log`

从仓库根目录设置后文共用的变量。`$record` 保存原始构建日志和产物。12 月 19 日新建的复查目录现已移至 `lab/hello_world/results/ascend_c_20261219`，下方 `out` 采用迁移后的位置。复跑时另取空目录，避免覆盖已保存的记录。命令省略保存回显的 `tee` 和重定向。

```bash
export LC_ALL=C
record=lab/hello_world/results/npu-build
build="$record/build"
obj="$build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$build/demo"
out=lab/hello_world/results/ascend_c_20261219
mkdir "$out"
```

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

## 5. 执行后检查文件目录

在云端检查 `lab/hello_world/results/npu-build`，确认有三份日志和 `build/`。目录树列出主要构建产物，省略 `CMakeFiles/` 中的其他自动生成文件。`report/` 在实验结束后添加。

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
│           │       ├── flags.make
│           │       ├── link.txt
│           │       ├── hello_world.cpp.o
│           │       └── hello_world.cpp.o.d
│           └── demo
└── report/
```

## 6. 从构建规则核对两次毕昇调用

### 6.1 编译 `hello_world.cpp`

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

### 6.2 链接 `demo`

生成的 `.o` 接下来被谁使用？继续在 `build.make` 里查找 `demo` 的规则，可以看到它依赖刚才的目标文件，并通过 `cmake_link_script` 执行 `link.txt`。

```make
demo: CMakeFiles/demo.dir/hello_world.cpp.o
demo: CMakeFiles/demo.dir/build.make
demo: CMakeFiles/demo.dir/link.txt
	$(CMAKE_COMMAND) -E cmake_link_script CMakeFiles/demo.dir/link.txt --verbose=$(VERBOSE)
```

`link.txt` 中记录的是第二次毕昇调用。

```bash
/home/developer/Ascend/cann-9.1.0/bin/bisheng --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
```

### 6.3 用日志核对生成顺序

`configure.log` 末尾给出了上述构建规则所在的目录。

```text
-- Configuring done
-- Generating done
-- Build files have been written to: /mnt/workspace/ai-kernel-101/lab/hello_world/results/npu-build/build
```

再按行号查看 `build.log` 中从编译到链接的记录。

```bash
nl -ba lab/hello_world/results/npu-build/build.log | sed -n '11,17p'
```

回显摘录如下，保留原行号，略去第 16 行的 Make 退出目录提示。

```text
    11  [ 50%] Building ASC object CMakeFiles/demo.dir/hello_world.cpp.o
    12  /home/developer/Ascend/cann-9.1.0/bin/bisheng    -std=c++17 --npu-arch=dav-2201 --npu-arch=dav-2201 -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o -MF CMakeFiles/demo.dir/hello_world.cpp.o.d -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
    13  [100%] Linking ASC executable demo
    14  /opt/buildtools/cmake-3.20.5-linux-aarch64/bin/cmake -E cmake_link_script CMakeFiles/demo.dir/link.txt --verbose=1
    15   /home/developer/Ascend/cann-9.1.0/bin/bisheng  --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
    17  [100%] Built target demo
```

第 12 行把源码编译为 `hello_world.cpp.o`，第 14–15 行通过 `link.txt` 将这个目标文件链接为 `demo`，第 17 行报告构建完成。日志只展示了两次毕昇调用，内部子命令及中间产物仍待检查。

<details>
<summary>本地复查 · 对照 build.log 和 link.txt 中的毕昇命令</summary>

```bash
$ grep '/bin/bisheng ' "$record/build.log"
/home/developer/Ascend/cann-9.1.0/bin/bisheng    -std=c++17 --npu-arch=dav-2201 --npu-arch=dav-2201 -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o -MF CMakeFiles/demo.dir/hello_world.cpp.o.d -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang /mnt/workspace/ai-kernel-101/lab/hello_world/src/hello_world.cpp
 /home/developer/Ascend/cann-9.1.0/bin/bisheng  --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo

$ cat "$build/CMakeFiles/demo.dir/link.txt"
 /home/developer/Ascend/cann-9.1.0/bin/bisheng  --npu-arch=dav-2201 CMakeFiles/demo.dir/hello_world.cpp.o -o demo
```

第二条调用与 `link.txt` 一致。命令中的相对路径以云端的 `build/` 为起点。

</details>

## 7. Host 侧的 `demo` 为什么显示为 shared object？

```bash
file lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o lab/hello_world/results/npu-build/build/demo
```

现场终端依次返回下面两行。为方便对照，摘录时省略了文件路径前缀：

```text
hello_world.cpp.o: ELF 64-bit LSB relocatable, ARM aarch64, version 1 (SYSV), not stripped
demo: ELF 64-bit LSB shared object, ARM aarch64, version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux-aarch64.so.1, for GNU/Linux 3.7.0, not stripped
```

两份产物都是 64 位、小端序的 AArch64 ELF。第一行把 `.o` 标为 `relocatable`，第二行却把已经直接运行过的 `demo` 显示为 `shared object`。为了弄清这两个标签对应的 ELF 类型，接着用 `readelf -h` 查看文件头。

```bash
LC_ALL=C readelf -h lab/hello_world/results/npu-build/build/{CMakeFiles/demo.dir/hello_world.cpp.o,demo} | grep -E '^(File:|  (Class|Data|Type|Machine):)'
```

回显如下：

```text
File: lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
  Class:                             ELF64
  Data:                              2's complement, little endian
  Type:                              REL (Relocatable file)
  Machine:                           AArch64
File: lab/hello_world/results/npu-build/build/demo
  Class:                             ELF64
  Data:                              2's complement, little endian
  Type:                              DYN (Position-Independent Executable file)
  Machine:                           AArch64
```

两份文件的外层架构都是 AArch64。`hello_world.cpp.o` 是 `REL`，`demo` 是 `DYN`。现场 `file` 给出了 `shared object`，而 `readelf` 显示 `Position-Independent Executable file`。直接查 `demo` 的 `FLAGS_1`。

```bash
LC_ALL=C readelf -W -d lab/hello_world/results/npu-build/build/demo | grep -F '(FLAGS_1)'
```

```text
 0x000000006ffffffb (FLAGS_1)            Flags: PIE
```

`DT_FLAGS_1` 设置了 `DF_1_PIE`，确认本次运行的 `demo` 是 PIE。

<details>
<summary>本地复查 · 两个外层 ELF 的文件头与入口地址</summary>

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

</details>

## 8. Host 如何引用内嵌的 Device ELF？

### 8.1 在 `hello_world.cpp.o` 中找到三个数据符号

同一份源码里既有 Device 侧入口 `__global__ __vector__ void hello_world()`，也有 Host 侧的 `main()` 和 `hello_world<<<8, 0, stream>>>()` 发射调用。两侧内容在 `.o` 中留下了哪些线索？先用 `nm -C` 看符号。

```bash
nm -C lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
```

`nm -C` 的输出摘录如下：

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

外层对象同时出现了 `hello_world`、`BishengLaunchKernelWithHostArgs` 和未定义的 `aclrtBinaryLoadFromData` 等符号。先追踪 `fatbinData`、`fatbinDataPtr`、`fatbinDataLength`，看它们与哪一段字节有关。

```bash
readelf -W -S lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
```

回显共列出 22 个节，节表从文件偏移 `0x57b8` 开始。下面摘录相关行，保留原节编号：

```text
There are 22 section headers, starting at offset 0x57b8:
Section Headers:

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
```

`.o` 中有两处值得对照。第 3 节 `.aicore_binary` 从文件偏移 `0x700` 开始，长 `0x1bf0`（7152 字节）。第 13 节 `__aicore_rel_binary` 从 `0x2698` 开始，长 `0x1591`（5521 字节）。两节均为 `PROGBITS`，在编译产生的目标文件中就已有内容。

```bash
obj=lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o
readelf -W -s -C "$obj" | grep -E '(^ *Num:| (main|hello_world|fatbinData(Ptr|Length)?|cceModuleCtor)$)'
```

```text
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     2: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT    3 fatbinData
     5: 0000000000000008     8 OBJECT  LOCAL  DEFAULT    5 fatbinDataPtr
     6: 0000000000000010     8 OBJECT  LOCAL  DEFAULT    5 fatbinDataLength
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

### 8.2 指针和长度分别写在哪里？

`.rela.data` 的 `Inf=5`，对应 `.data`。检查有没有一条重定位恰好修改 `fatbinDataPtr` 所在的 `.data+0x8`。

```bash
readelf -W -r "$obj" | sed -n '/Relocation section .*rela.data/,/^$/p; /Relocation section .*rela__aicore_rel_rec/,/^$/p; /Relocation section .*rela.init_array/,/^$/p'
readelf -W -x .data "$obj"
```

重定位回显摘录如下，每组保留节名和对应条目。

```text
Relocation section '.rela.data' at offset 0x4b68 contains 1 entry:
0000000000000008  0000000f00000101 R_AARCH64_ABS64       0000000000000000 .aicore_binary + 0

Relocation section '.rela__aicore_rel_rec' at offset 0x4cc8 contains 1 entry:
0000000000000008  0000002000000101 R_AARCH64_ABS64       0000000000000000 __aicore_rel_binary + 0

Relocation section '.rela.init_array' at offset 0x4ce0 contains 1 entry:
0000000000000000  0000000e00000101 R_AARCH64_ABS64       0000000000000000 .text + 668
```

`.data` 的十六进制回显中，长度字段所在的这一行如下。

```text
  0x00000010 f01b0000 00000000                   ........
```

`.rela.data` 的唯一一条记录恰好命中 `fatbinDataPtr`，目标为 `.aicore_binary + 0`。另外两条记录给出了不同的引用关系。`__aicore_rel_rec` 在节内 `0x8` 处引用 `__aicore_rel_binary` 开头。`.init_array` 的第一个条目引用 `.text+0x668`，与符号表里 `cceModuleCtor` 的位置一致。

**本地复查**补全了指针位置的原始字节。以下从 `$out/relocations.log` 摘出 `.rela.data`，并显示 `$out/data.log` 中的整个 `.data`。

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

### 8.3 链接后，两个节分别落在哪个加载段？

```bash
readelf -W -S lab/hello_world/results/npu-build/build/demo
```

节表摘录如下。

```text
There are 34 section headers, starting at offset 0x5c5c8:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .interp           PROGBITS        00000000000002a8 0002a8 00001b 00   A  0   0  1
  [11] __aicore_rel_binary PROGBITS      0000000000008ef8 008ef8 001591 00   A  0   0  8
  [15] .text             PROGBITS        0000000000027250 017250 01aab4 00  AX  0   0 16
  [20] .init_array       INIT_ARRAY      0000000000052328 032328 000018 00  WA  0   0  8
  [22] .dynamic          DYNAMIC         0000000000052b40 032b40 000250 10  WA  7   0  8
  [26] .aicore_binary    PROGBITS        0000000000062f00 032f00 001bf0 00  WA  0   0 256
  [27] __aicore_rel_rec  PROGBITS        0000000000064af0 034af0 000018 00 WAo  0   0  8
```

两节都保留了原来的大小，但在文件中的位置变了。对照 `Off` 列，`.aicore_binary` 从 `0x700` 移到 `0x32f00`，大小仍是 `0x1bf0`。`__aicore_rel_binary` 从 `0x2698` 移到 `0x8ef8`，大小仍是 `0x1591`。`demo` 的节表里也能看到 `__aicore_rel_rec`。

<details>
<summary>本地复查 · 并排核对两份节表和目标文件符号表</summary>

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

</details>

**本地复查**从 `$out/segments.log` 摘出解释器、四个 `LOAD` 及对应的节映射。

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

### 8.4 链接成 PIE 后，谁来填入地址？

**本地复查**在 `demo` 里继续查指向 `.aicore_binary` 起点 `0x62f00` 的记录。以下从 `$out/demo-relocations.log` 摘出匹配的动态重定位，再对照完整的 `.data`。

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

### 8.5 链接前后的内容是否一致？

大小相同之后，还要看内容。先用 `readelf -x` 对照两份产物的 `.aicore_binary` 开头。

```bash
readelf -W -x .aicore_binary lab/hello_world/results/npu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o | head -13
readelf -W -x .aicore_binary lab/hello_world/results/npu-build/build/demo | head -10
```

第一段按 `.o` 中该节的文件偏移读取前 64 字节重放，第二段摘自此前保存的 `demo` 终端回显。

```text
Hex dump of section '.aicore_binary':
  0x00000000 7f454c46 02010100 00000000 00000000 .ELF............
  0x00000010 02002910 01000000 00000000 00000000 ..).............
  0x00000020 40000000 00000000 70180000 00000000 @.......p.......
  0x00000030 00009400 40003800 03004000 0e000c00 ....@.8...@.....
```

```text
Hex dump of section '.aicore_binary':
  0x00062f00 7f454c46 02010100 00000000 00000000 .ELF............
  0x00062f10 02002910 01000000 00000000 00000000 ..).............
  0x00062f20 40000000 00000000 70180000 00000000 @.......p.......
  0x00062f30 00009400 40003800 03004000 0e000c00 ....@.8...@.....
```

两段开头的 `7f 45 4c 46` 是 ELF 魔数，后面列出的字节也一致。左侧 `0x0` 和 `0x62f00` 来自各自节表的 `Address` 列。直接从文件提取整节时，要用前面查到的 `Off` 和 `Size`。此前按这两个字段读取完整字节并计算 SHA-256，结果如下。每行的摘要在 `.o` 和 `demo` 中一致。

```text
.aicore_binary       e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559
__aicore_rel_binary  0a958af6ce008216813ea5e6be330e94a06dadc301184dd9e78625a9e1a3e944
```

<details>
<summary>本地复查 · 两份 .aicore_binary 的起始字节</summary>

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

</details>

**本地复查**按节表的 `Off` 和 `Size` 提取两份 `.aicore_binary`，再逐字节比较。以下保留 12 月 19 日 `compare.log` 中的原始路径。两份文件和日志现均在第 4 节的 `$out` 下。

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

`cmp` 成功后才执行 `echo`。两份文件都是 7152 字节，内容相同，摘要与此前记录一致。`demo` 中对应的文件区间是 `[0x32f00, 0x34af0)`。`__aicore_rel_binary` 的对照依据是上面的整节摘要。

## 9. 哪些 Host 符号在链接后仍需解析？

重新检查 `demo` 中的符号。以下 `nm` 和 `readelf` 回显只摘出相关条目。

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

```bash
readelf -W -d lab/hello_world/results/npu-build/build/demo
```

```text
Dynamic section at offset 0x32b40 contains 37 entries:
  Tag        Type                         Name/Value
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x0000000000000001 (NEEDED)             Shared library: [libascendcl.so]
 0x0000000000000001 (NEEDED)             Shared library: [libruntime.so]
 0x0000000000000001 (NEEDED)             Shared library: [libstdc++.so.6]
 0x000000006ffffffb (FLAGS_1)            Flags: PIE
 0x0000000000000019 (INIT_ARRAY)         0x52328
 0x000000000000001b (INIT_ARRAYSZ)       24 (bytes)
```

**本地复查**从 `$out/dynamic.log` 摘出全部 `NEEDED` 和 `FLAGS_1`。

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
```

毕昇链接命令只显式列出了 `hello_world.cpp.o`，`demo` 却声明了 12 项直接依赖，包含 `libascendcl.so`、`libruntime.so`、`libc.so.6` 和 `libstdc++.so.6`。这些记录还不能确定运行时每个符号最终绑定到哪个库、哪个地址。

## 10. 打开内层 ELF，区分两侧的 `hello_world`

2026-12-21 在本地对第 8.5 节提取的 `obj.bin` 继续执行 `readelf`。两份提取结果已逐字节比对一致，这里只检查其中一份。完整回显在 `$out/inner-header.log`、`$out/inner-sections.log` 和 `$out/inner-symbols.log`。下面摘出文件类型、架构、代码和数据节、内核元数据及函数符号。

```bash
$ readelf -h "$out/obj.bin"
  Class:                             ELF64
  Type:                              EXEC (Executable file)
  Machine:                           <unknown>: 0x1029
  Entry point address:               0x0

$ readelf -W -S "$out/obj.bin"
There are 14 section headers, starting at offset 0x1870:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .text             PROGBITS        0000000000000000 0000e8 000870 00  AX  0   0  4
  [ 2] .rodata           PROGBITS        0000000000000870 000958 000043 01 AMS  0   0  8
  [ 3] .data             PROGBITS        0000000000001000 0010e8 000008 00  WA  0   0 256
  [ 5] .ascend.meta      NOTE            0000000000000000 001100 000028 00      0   0  4
  [ 8] __CCE_KernelArgSize NOTE            0000000000000000 0011e0 000004 00      0   0  4
  [ 9] __CCE_KernelMetaData NOTE            0000000000000000 0011e4 000004 00      0   0  4
  [10] .ascend.meta._Z11hello_worldv NOTE            0000000000000000 0011e8 000018 00      0   0  4

$ readelf -W -s -C "$out/obj.bin"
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

## 11. 结论与复查入口

毕昇第一次调用生成的 `.o` 已包含 Host 代码和内嵌的 Device ELF。第二次调用生成 AArch64 PIE，改变了 `.aicore_binary` 的位置，保留了全部字节。指针和长度位于外层 `.data`，动态重定位记录给出了装载时应填入的地址。

云端运行记录确认 8 个 Block 都打印了 Hello World。要确定内嵌 ELF 何时注册、何时加载，还需追踪 Host 侧读取指针和长度的代码，并核对运行时调用记录。

```text
lab/hello_world/results/
├── npu-build/                  云端脚本生成，本地保留副本
│   ├── configure.log、build.log、run.log
│   └── build/                  含 demo、hello_world.cpp.o 和构建规则
└── ascend_c_20261219/          本地静态复查
    ├── obj.bin、demo.bin       分别从 .o 和 demo 提取的 .aicore_binary
    ├── compare.log             逐字节比较与 SHA-256
    ├── run.log                 云端脚本日志的副本
    ├── inner-*.log             12 月 21 日补查的内层 ELF 回显
    └── 其他 *.log              12 月 19 日的外层 ELF 与构建记录复查
```

`results/` 仅保存在本地。复跑需要先取得这次构建产物或在 NPU 环境重新构建。换用其他产物时，按实际节表更新 `dd` 的偏移和长度。

## 参考资料

- [ELF 类型定义](https://refspecs.linuxfoundation.org/elf/gabi4+/ch4.eheader.html)
- [glibc 标志定义](https://github.com/bminor/glibc/blob/master/elf/elf.h)
- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
