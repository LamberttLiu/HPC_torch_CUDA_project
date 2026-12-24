---
experiment_time: 2026-12-21
last_edit_time: 2026-12-24
description: 在 WSL2 上构建并运行 SIM 模式的 Ascend C Hello World，提取 Device ELF，按仿真指令地址逐条核对机器码。
conclusion: 仿真模型记录了含 8 个逻辑 Block 的 AIV 子任务，Block 0 至 7 各打印一次。按首条 PC 对应代码节起点换算，8 份日志中的 2296 条记录均与内嵌 Device ELF 中的机器码相符，共覆盖 287 个不同位置。
---
# Ascend C Hello World 的 SIM 构建与指令比对

程序打印 Hello World 的同时，仿真模型还会记录每条指令的地址和机器码。本次从构建产物中提取 `hello_world()` 的代码，用这些记录检查模型执行的指令与编译器生成的指令如何对应。

## 0. 实验环境与源码

构建、运行和文件分析均在 WSL2 的 Ubuntu 24.04.4 LTS（x86-64，无昇腾板卡）上完成。使用 CANN 9.1.0、毕昇（clang 15.0.5）、CMake 3.28.3、GNU readelf 2.42 和 CANN 附带的 llvm-objdump（LLVM 15.0.5）。以下命令在同一个 Bash 会话中执行。回显中的 `$HOME` 代表用户目录，反汇编摘录按列调整了空格。

```bash
cd /mnt/e/github/AI-Kernel-101/lab/hello_world
git hash-object src/hello_world.cpp src/CMakeLists.txt
```

```text
2e5818380cfbd6ad2e05e652004f3eeea71b45a2
6b580db8d8c3b9bc507578519ea57e0beb96df6b
```

两行依次对应 [hello_world.cpp](../src/hello_world.cpp) 和 [CMakeLists.txt](../src/CMakeLists.txt)。查看 Kernel 定义和 `main` 中的发射语句。

```bash
sed -n '/^__global__/,/^}/p; /hello_world<<</,+2p' src/hello_world.cpp
```

```cpp
__global__ __vector__ void hello_world()
{
    printf("[Block (%ld/%ld)]: Hello World!!!\n", AscendC::GetBlockIdx(), AscendC::GetBlockNum());
}
        hello_world<<<8, 0, stream>>>();
        std::printf("[HOST] Kernel launch call returned; waiting for Stream completion.\n");
        if (!CheckAcl(aclrtSynchronizeStream(stream), "aclrtSynchronizeStream")) {
```

发射参数 `8` 指定 8 个逻辑 Block。每个 Block 打印自己的编号和总数，预期从 `(0/8)` 到 `(7/8)` 各出现一次。Host 在发射调用返回后打印一行提示，再调用 `aclrtSynchronizeStream` 等待 Stream 上的任务完成。

## 1. 构建与运行

### 1.1 配置 SIM 模式

[sim-build.sh](../sim-build.sh) 加载 `$HOME/Ascend/cann/set_env.sh`，在 `results/sim-build/` 下用 CMake 配置和构建 `demo`，随后在 `runtime/` 子目录中运行程序。脚本将三个阶段的输出分别保存为 `configure.log`、`build.log` 和 `run.log`。

```bash
bash sim-build.sh
```

先看配置缓存中的模式与目标架构，再查配置日志里选用的编译器和仿真器。

```bash
d=results/sim-build
grep -E '^CMAKE_ASC_(RUN_MODE|ARCHITECTURES):' "$d/build/CMakeCache.txt"
grep -E 'CMAKE_ASC_COMPILER|Simulator' "$d/configure.log"
```

```text
CMAKE_ASC_ARCHITECTURES:STRING=dav-2201
CMAKE_ASC_RUN_MODE:UNINITIALIZED=sim
-- CMAKE_ASC_COMPILER: $HOME/Ascend/cann-9.1.0/bin/bisheng
-- ASC Simulator enabled: $HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib
```

CMake 为 `dav-2201` 启用了 `dav_2201/lib` 下的仿真库。查看构建日志中毕昇的两次调用，确认这个目录用在了哪一步。以下保留目标架构、输入输出、仿真库路径和库名，行号相同的选项来自同一条命令。

```bash
grep -noE -- '--[^ ]+|-o [^ ]+|-c --[^ ]+|[^ ]+\.cpp|[^ ]+\.o -o [^ ]+|-Wl,[^ ]+|-l[^ ]+|Built target demo' "$d/build.log"
```

```text
15:--npu-arch=dav-2201
15:--npu-arch=dav-2201
15:-o CMakeFiles/demo.dir/hello_world.cpp.o
15:-c --asc-aicore-lang
15:/mnt/e/github/AI-Kernel-101/lab/hello_world/src/hello_world.cpp
18:--npu-arch=dav-2201
18:CMakeFiles/demo.dir/hello_world.cpp.o -o demo
18:-Wl,-rpath,$HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib
18:-Wl,-L$HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib
18:-lruntime_camodel
18:-lnpu_drv_camodel
20:Built target demo
```

第 15 行把 `hello_world.cpp` 编译成 `hello_world.cpp.o`。第 18 行将目标文件链接成 `demo`，用 `-L` 指定搜索目录，用 `-rpath` 写入程序查找共享库的路径，并显式链接 `runtime_camodel` 和 `npu_drv_camodel`。

### 1.2 模型启动与 Kernel 输出

脚本在 `runtime/` 中执行 `../build/demo`，将标准输出和错误输出合并写入上一级的 `run.log`。按行号查看模型启停、Host 接口返回值和 Kernel 输出。

```bash
grep -nE 'HOST|Hello World|MODEL|Model|tick' "$d/run.log"
```

```text
1:[HOST][OK] aclInit: ret=0
35:>>>> " PEM MODEL "
36:>>>> Total no. of 1 chip(s) Model Init Success!
39:[INFO] Model Start Time: 2026-12-21 17:01:57
44:[HOST][OK] aclrtSetDevice: ret=0
47:[HOST][OK] aclrtCreateStream: ret=0
48:[HOST] Kernel launch call returned; waiting for Stream completion.
49:[AIV Block 0/8] [AIV Block 1/8] [AIV Block 2/8] [AIV Block 3/8] [AIV Block 4/8] [AIV Block 5/8] [AIV Block 6/8] [AIV Block 7/8] [HOST][OK] aclrtSynchronizeStream: ret=0
50:[HOST][OK] aclrtDestroyStream: ret=0
51:[Block (0/8)]: Hello World!!!
52:[Block (1/8)]: Hello World!!!
53:[Block (2/8)]: Hello World!!!
54:[Block (3/8)]: Hello World!!!
55:[Block (4/8)]: Hello World!!!
56:[Block (5/8)]: Hello World!!!
57:[Block (6/8)]: Hello World!!!
58:[Block (7/8)]: Hello World!!!
59:[INFO] Model Stop Time: 2026-12-21 17:02:02
60:Model RUN TIME: 5231.31 ms
61:[INFO] Total tick: 12508
62:[INFO] Model stopped successfully.
63:[HOST][OK] aclrtResetDevice: ret=0
64:[HOST][OK] aclFinalize: ret=0
```

第 35–39 行记录了 `PEM MODEL` 初始化和启动。第 48 行显示发射调用返回，第 49 行的 8 个 `[AIV Block i/8]` 前缀与 Stream 同步成功提示出现在同一行。第 51–58 行的正文覆盖 Block 0 至 7，各一次。模型在第 59–62 行报告停止，`Model RUN TIME` 和 `Total tick` 是此次仿真的统计值。

## 2. 从 Host 程序提取 Device ELF

### 2.1 仿真库与动态依赖

构建日志给出了链接选项。下面用 `readelf` 检查可执行文件实际记录的直接依赖，先看目标文件和 `demo` 各自的架构，再筛选仿真库和运行时（runtime）相关条目。`out` 用来存放本地分析结果。

```bash
obj="$d/build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$d/build/demo"
out="$d-extra"
mkdir -p "$out"
readelf -h "$obj" "$demo" > "$out/headers.log"
readelf -Wd "$demo" > "$out/dynamic.log"
grep -E 'Type:|Machine:' "$out/headers.log"
grep -E 'RPATH|NEEDED.*(camodel|libascendcl|libruntime\.)' "$out/dynamic.log"
```

```text
Type: REL (Relocatable file)
Machine: Advanced Micro Devices X86-64
Type: DYN (Position-Independent Executable file)
Machine: Advanced Micro Devices X86-64
0x000000000000000f (RPATH) Library rpath: [$HOME/Ascend/cann-9.1.0/tools/simulator/dav_2201/lib]
0x0000000000000001 (NEEDED) Shared library: [libruntime_camodel.so]
0x0000000000000001 (NEEDED) Shared library: [libnpu_drv_camodel.so]
0x0000000000000001 (NEEDED) Shared library: [libascendcl.so]
0x0000000000000001 (NEEDED) Shared library: [libruntime.so]
```

两份 Host 文件均面向 x86-64。`demo` 的 `RPATH` 与配置日志中的目录一致，`NEEDED` 列出了 `libruntime_camodel.so` 和 `libnpu_drv_camodel.so`。编译命令还指定了 `--npu-arch=dav-2201`。要找到面向这个架构的指令，接着检查 Host 文件中存放的二进制。

### 2.2 链接前后的二进制

从第 1.1 节编译选项 `--asc-aicore-lang` 中取 `aicore` 作为关键词，搜索两份文件的节表。以下摘出表头及名称为 `.aicore_binary` 的两行，顺序为目标文件、可执行文件。

```bash
readelf -WS "$obj" "$demo" > "$out/sections.log"
grep -m1 '\[Nr\]' "$out/sections.log"
grep -i aicore "$out/sections.log"
```

```text
[Nr] Name Type Address Off Size ES Flg Lk Inf Al
[ 3] .aicore_binary PROGBITS 0000000000000000 000660 001bf0 00 WA 0 0 8
[27] .aicore_binary PROGBITS 000000000003d888 03a888 001bf0 00 WA 0 0 8
```

`Off` 是文件偏移，`Size` 是节长，两列均用十六进制表示。`.aicore_binary` 从目标文件的 `0x660` 移到可执行文件的 `0x3a888`，长度均为 `0x1bf0`。按这两组数据用 GNU dd 以字节为单位提取，比较内容并读取开头四字节。

```bash
dd if="$obj" of="$out/obj.bin" iflag=skip_bytes,count_bytes \
  skip=$((0x660)) count=$((0x1bf0)) status=none
dd if="$demo" of="$out/demo.bin" iflag=skip_bytes,count_bytes \
  skip=$((0x3a888)) count=$((0x1bf0)) status=none
wc -c "$out"/{obj,demo}.bin
cmp "$out/obj.bin" "$out/demo.bin" && echo 'cmp: identical'
od -An -tx1 -N4 "$out/obj.bin"
```

```text
7152 results/sim-build-extra/obj.bin
7152 results/sim-build-extra/demo.bin
14304 total
cmp: identical
7f 45 4c 46
```

两份切片均为 7152 字节，`cmp` 返回 0。开头的 `7f 45 4c 46` 是 ELF 魔数。以下用 `obj.bin` 检查这份内嵌文件。

### 2.3 定位 Kernel 的代码节

分别读取文件头、节表和符号表。用源码中的函数名 `hello_world` 定位函数符号，再把它的节索引与节表对应起来。以下选取文件类型、字节序、机器类型、代码节和 Kernel 元数据等条目。

```bash
elf="$out/obj.bin"
readelf -h "$elf" > "$out/inner-header.log"
readelf -WS "$elf" > "$out/inner-sections.log"
readelf -WsC "$elf" > "$out/inner-symbols.log"
grep -E 'Data:|Type:|Machine:' "$out/inner-header.log"
grep -E 'Num:|FUNC.*hello_world\(\)' "$out/inner-symbols.log"
grep -E '\[Nr\]|\.text |\.ascend\.meta\.' "$out/inner-sections.log"
```

```text
Data: 2's complement, little endian
Type: EXEC (Executable file)
Machine: <unknown>: 0x1029
Num: Value Size Type Bind Vis Ndx Name
37: 0000000000000000 2160 FUNC GLOBAL DEFAULT 1 hello_world()
[Nr] Name Type Address Off Size ES Flg Lk Inf Al
[ 1] .text PROGBITS 0000000000000000 0000e8 000870 00 AX 0 0 4
[10] .ascend.meta._Z11hello_worldv NOTE 0000000000000000 0011e8 000018 00 0 0 4
```

内嵌文件是小端序的 `EXEC`。GNU readelf 2.42 将 `Machine` 显示为 `<unknown>: 0x1029`，目标架构 `dav-2201` 取自编译命令。结合 `.ascend.meta._Z11hello_worldv` 和函数符号，可以定位 Device ELF 中的 Kernel。

`hello_world()` 的 `Ndx` 为 1，对应 `.text`。函数和代码节都从地址 0 开始，函数大小 2160 字节，恰好等于节长 `0x870`。因此，后面比对指令时应读取 `obj.bin` 中从文件偏移 `0xe8` 开始的 2160 字节。

## 3. Host 如何提交 Kernel

### 3.1 从发射语句找到调用目标

上一步确定了 Device 指令在文件中的位置。接着从源码的发射语句出发，检查 Host 怎样指定这个 Kernel。用 CANN 附带的 `llvm-objdump` 反汇编 Host 目标文件。`-r` 保留重定位（relocation）记录，便于从未链接的调用指令找到目标符号。先在 `main` 中搜索 `hello_world`，保留取址指令和后续调用。

```bash
dis="$out/object-disasm.log"
"$HOME/Ascend/cann-9.1.0/bin/llvm-objdump" -drC --no-show-raw-insn "$obj" > "$dis"
sed -n '/<main>:/,/^$/p' "$dis" | grep -B1 -A6 -w hello_world
```

```text
3f5: leaq (%rip), %rdi # 0x3fc
00000000000003f8: R_X86_64_PC32 hello_world-0x4
3fc: leaq -17(%rbp), %rdx
400: movl $8, %esi
405: movl $1, %ecx
40a: xorl %r9d, %r9d
40d: callq 0x412
000000000000040e: R_X86_64_PLT32 __cce_rtKernelEagerLaunch-0x4
```

左列为 Host 目标文件的节内偏移。`0x3f5` 的 `leaq` 把地址放入第一个参数寄存器 `%rdi`，`0x3f8` 的重定位记录指向 `hello_world`。`0x400` 把 Block 数 8 放入第二个参数寄存器 `%esi`。`callq` 从 `0x40d` 开始，待填的相对位移从 `0x40e` 开始。这里的重定位记录给出了调用目标 `__cce_rtKernelEagerLaunch`。

在这个函数内部沿用刚见到的 `R_X86_64_PLT32` 查找调用目标。以下摘出与函数查找和发射有关的两组记录，省略性能采集和打印调用。

```bash
sed -n '/<__cce_rtKernelEagerLaunch>:/,/^$/p' "$dis" | grep -B1 R_X86_64_PLT32
```

```text
216: callq 0x21b
0000000000000217: R_X86_64_PLT32 AscendGetFuncFromBinary-0x4
277: callq 0x27c
0000000000000278: R_X86_64_PLT32 AscendLaunchKernelWithHostArgs-0x4
```

`0x216` 处的调用引用 `AscendGetFuncFromBinary`，`0x277` 处的调用引用 `AscendLaunchKernelWithHostArgs`。前者从二进制查找函数，后者提交 Kernel。接下来查找 Host 把二进制交给运行时的入口。

### 3.2 二进制的注册路径

从 `AscendGetFuncFromBinary` 中取 `Binary` 作为关键词，查 Host 目标文件的符号表。另查发射处引用的 `hello_world`，确认它属于哪个文件。以下摘出函数和未定义符号。

```bash
readelf -WsC "$obj" > "$out/symbols.log"
grep -E '(FUNC|UND).*Binary|FUNC.*hello_world$' "$out/symbols.log"
```

```text
39: 0000000000000000 114 FUNC LOCAL DEFAULT 1 BishengDevBinaryEagerRegister
41: 0000000000000140 140 FUNC LOCAL HIDDEN 1 __cce_rtLinkedDevBinaryEagerRegister
44: 0000000000000000 0 NOTYPE GLOBAL DEFAULT UND aclrtBinaryLoadFromData
50: 0000000000000000 0 NOTYPE GLOBAL DEFAULT UND AscendGetFuncFromBinary
57: 0000000000000320 54 FUNC GLOBAL DEFAULT 1 hello_world
```

Host 目标文件中的 `hello_world` 占 54 字节，Device ELF 中的 `hello_world()` 占 2160 字节。符号表还列出了两个名称包含 `Register` 的函数和装载接口 `aclrtBinaryLoadFromData`。在反汇编中查找这三个符号的重定位记录，每次同时打印最近的函数入口，确定谁引用了谁。

```bash
awk '
  /^[[:xdigit:]]+ <.*>:/ {fn=$0}
  /R_X86_64_PLT32/ && /BinaryEagerRegister|aclrtBinaryLoadFromData/ {
    print fn; print
  }
' "$dis"
```

```text
0000000000000000 <BishengDevBinaryEagerRegister>:
0000000000000068: R_X86_64_PLT32 aclrtBinaryLoadFromData-0x4
0000000000000140 <__cce_rtLinkedDevBinaryEagerRegister>:
000000000000017d: R_X86_64_PLT32 BishengDevBinaryEagerRegister-0x4
0000000000000610 <cceModuleCtor>:
0000000000000618: R_X86_64_PLT32 __cce_rtLinkedDevBinaryEagerRegister-0x4
```

从最后一组向上读，`cceModuleCtor` 引用 `__cce_rtLinkedDevBinaryEagerRegister`，再经 `BishengDevBinaryEagerRegister` 引用 `aclrtBinaryLoadFromData`。这条路径负责注册二进制。第 3.1 节中 `main` 的发射路径则查找并提交 Kernel。要核对仿真模型执行的指令，下面回到本次运行生成的文件。

## 4. 仿真任务与指令比对

### 4.1 从任务记录找到指令日志

第 1.2 节的 `run.log` 显示模型已启动并完成运行。在脚本指定的工作目录中，先列出任务记录，再查看两种仿真核的转储文件名样本。

```bash
rt="$d/runtime"
(cd "$rt" && ls -1 *.toml)
find "$rt" -maxdepth 1 -name '*.dump' -printf '%f\n' | LC_ALL=C sort | sed -n '1p;6p'
```

```text
profile_aic_log0.toml
profile_aiv_log0.toml
profile_dmu_log0.toml
profile_network_log0.toml
profile_stream_log0.toml
profile_subtask_log0.toml
profile_task_log0.toml
core0.cubecore0.ccu_log.dump
core0.veccore0.ccu_log.dump
```

转储文件名按点号分隔，前两段标识仿真核。去掉这两段，按剩余的文件名分组计数。

```bash
find "$rt" -maxdepth 1 -name '*.dump' -printf '%f\n' |
  cut -d. -f3- | sort | uniq -c
```

```text
72 ccu_log.dump
72 dcache_log.dump
72 ifu.icache_log.dump
72 instr_log.dump
72 instr_popped_log.dump
```

**核对子任务和逻辑 Block。** 从文件名含 `subtask` 的记录中查看子任务类型和规模。以下摘出任务标识、类型及 Block 数，省略仿真核列表和周期统计等字段。

```bash
cat "$rt/profile_subtask_log0.toml"
```

```text
[network.stream2.task0.subtask0.thread0]
type = "AIV"
block_dim = 8
```

`type = "AIV"` 与运行日志中 `[AIV Block i/8]` 的前缀对应。接着检查同目录下名称含 `aiv` 的文件。先看第一个 Block 的记录，再汇总全部 `block_id`。

```bash
head -n 7 "$rt/profile_aiv_log0.toml"
grep 'block_id' "$rt/profile_aiv_log0.toml" | awk '{print $3}' | paste -sd, -
```

```text
[network.stream2.task0.subtask0.thread0.block0]
stream_id = 2
task_id = 0
subtask_id = 0
thread_id = 0
block_id = 0
core_id = 0
0,1,2,3,4,5,6,7
```

`block_id` 从 0 到 7，与 `block_dim = 8` 一致。`core_id` 是仿真模型另行记录的字段。下面按文件名分别比对各仿真核记录的指令。

**筛选有内容的指令日志。** 为逐条核对机器码，从上面的转储文件中选取 `*.instr_log.dump`，先排除空文件。

```bash
find "$rt" -maxdepth 1 -name '*.instr_log.dump' -size +0c -printf '%f\n' | sort
```

```text
core0.veccore0.instr_log.dump
core0.veccore1.instr_log.dump
core1.veccore0.instr_log.dump
core1.veccore1.instr_log.dump
core2.veccore0.instr_log.dump
core2.veccore1.instr_log.dump
core3.veccore0.instr_log.dump
core3.veccore1.instr_log.dump
```

72 份 `*.instr_log.dump` 中有 8 份非空，分布在 `core0` 至 `core3` 的 `veccore0` 和 `veccore1`。

### 4.2 从指令地址换算文件偏移

取排序后的第一份非空日志作为样本，查看开头两行，确认可用于比对的字段。

```bash
sample="$rt/core0.veccore0.instr_log.dump"
head -n 2 "$sample"
```

```text
[info] [00000824] (PC: 0x1154a000) SCALAR : (Binary: 0x073a7fc0) MOV_XD_IMM XD:X29=0x7fc0, IMM:0x7fc0,
[info] [00000825] (PC: 0x1154a004) SCALAR : (Binary: 0x077b0010) MOVK XD:X29=0x107fc0, IMM:0x10, UIMM:0x1,
```

两行都有程序计数器（PC）、机器码（`Binary`）和指令名。下面用 PC 定位指令，用 `Binary` 核对内容。

**确认起点和记录顺序。** 样本的首条 PC 是 `0x1154a000`。先取每份非空日志的第一条 PC 并统计出现次数，再检查样本末尾的 PC 顺序。

```bash
for file in "$rt"/*.instr_log.dump; do
  [ -s "$file" ] || continue
  head -n 1 "$file"
done | grep -oE 'PC: 0x[[:xdigit:]]+' | sort | uniq -c
tail -n 6 "$sample" | grep -oE 'PC: 0x[[:xdigit:]]+'
```

```text
8 PC: 0x1154a000
PC: 0x1154a864
PC: 0x1154a860
PC: 0x1154a86c
PC: 0x1154a850
PC: 0x1154a858
PC: 0x1154a868
```

8 份日志的首条 PC 相同。样本末尾 `0x1154a86c` 出现在 `0x1154a850` 之前，不能按日志行号依次读取代码节。逐条比对时要根据每行的 PC 单独计算文件偏移。

**用前两条指令检查地址换算。** 第 2.3 节的节表显示，SIM 的 Device ELF（`obj.bin`）中 `.text` 从文件偏移 `0xe8` 开始，长度为 `0x870` 字节。先从起点读 16 字节，按本地 x86-64 的小端序展示四个 32 位字。

```bash
od -Ax -tx4 -j $((0xe8)) -N 16 "$elf"
```

```text
0000e8 073a7fc0 077b0010 029e3880 003bd781
0000f8
```

第一个字 `0x073a7fc0` 与样本第一条指令的 `Binary` 相同。据此先假设首条 PC `0x1154a000` 对应 `.text + 0`。第二条指令的 PC 为 `0x1154a004`，减去首条 PC 得到节内偏移，再加代码节在文件中的起始偏移。

```text
节内偏移 = 0x1154a004 - 0x1154a000 = 0x4
文件偏移 = 0xe8 + 0x4 = 0xec
```

单独读取这个位置的 4 字节，检查换算结果。

```bash
od -Ax -tx4 -j $((0xec)) -N 4 "$elf"
```

```text
0000ec 077b0010
0000f0
```

`0x077b0010` 与第二条指令的 `Binary` 一致。下面把同一假设应用到全部非空日志，按 `0xe8 + (PC - 0x1154a000)` 逐条定位。

### 4.3 逐条比对机器码

先从 `obj.bin` 切出 `.text`。切片已经从 `0xe8` 开始，脚本中的 `i` 只需计算 PC 相对首条指令的偏移。`assert` 检查四字节对齐和读取范围，`matches` 统计每份日志中机器码相符的行数，`seen` 对所有文件涉及的偏移去重。用 `tee` 将结果保存到 `trace-check.log`。

```bash
python3 - <<'PY' | tee "$out/trace-check.log"
from pathlib import Path
import re

d = Path("results/sim-build")
code = Path("results/sim-build-extra/obj.bin").read_bytes()[0xe8:0xe8 + 0x870]
seen = set()
for path in sorted((d / "runtime").glob("*.instr_log.dump")):
    if not path.stat().st_size:
        continue
    lines = path.read_text().splitlines()
    matches = 0
    for line in lines:
        pc, word = re.search(r"PC: (0x\w+).*?Binary: (0x\w+)", line).groups()
        i = int(pc, 16) - 0x1154a000
        assert 0 <= i <= len(code) - 4 and i % 4 == 0
        seen.add(i)
        matches += code[i:i+4] == int(word, 16).to_bytes(4, "little")
    print(path.name, len(lines), matches)
print("distinct offsets", len(seen), "of", len(code) // 4)
PY
```

```text
core0.veccore0.instr_log.dump 287 287
core0.veccore1.instr_log.dump 287 287
core1.veccore0.instr_log.dump 287 287
core1.veccore1.instr_log.dump 287 287
core2.veccore0.instr_log.dump 287 287
core2.veccore1.instr_log.dump 287 287
core3.veccore0.instr_log.dump 287 287
core3.veccore1.instr_log.dump 287 287
distinct offsets 287 of 540
```

前 8 行的三列依次为文件名、记录数和匹配数。每份日志有 287 条记录，共 `8 × 287 = 2296` 条，全部匹配。最后一行按位置计数，`.text` 共含 `0x870 / 4 = 540` 个四字节位置，8 份日志合计覆盖其中 287 个。

## 5. 实验结论与文件位置

毕昇将面向 `dav-2201` 的 Device ELF 嵌入 Host 目标文件，链接时保留了全部 7152 字节，并引入 `libruntime_camodel.so` 和 `libnpu_drv_camodel.so`。运行时，仿真模型记录了一个包含 8 个逻辑 Block 的 AIV 子任务。Block 0 至 7 各打印一次，`aclrtSynchronizeStream` 返回 0。

把首条 PC `0x1154a000` 对应到 `hello_world()` 的代码起点后，模型记录的 2296 条指令在各自偏移处都与 Device ELF 中的机器码相符。这些指令记录对应 287 个不同的代码位置。

### 文件位置

| 本地位置 | 内容 |
| --- | --- |
| `src/`、`sim-build.sh` | 实验源码、构建配置和脚本 |
| `results/sim-build/` | `configure.log`、`build.log`、`run.log` 和 `build/` |
| `results/sim-build/runtime/` | 仿真模型生成的 `profile_*.toml` 和 `*.dump` |
| `results/sim-build-extra/` | Host ELF 分析日志、`object-disasm.log`、`obj.bin`、`demo.bin`、`inner-*.log` 和 `trace-check.log` |
