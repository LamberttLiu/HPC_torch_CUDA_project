---
experiment_time: 2026-12-21
last_edit_time: 2026-12-24
description: 在 WSL2 上构建并运行 CPU 模式的 Ascend C Hello World，结合进程日志、Host 反汇编与调试库头文件追踪每个 Block 的打印过程。
conclusion: 本次发射由 8 个子进程分别调用本机 x86-64 函数 hello_world()，Block 0 至 7 各打印一次。父进程等待子进程退出后，发射调用返回。
---
# Ascend C Hello World 的 CPU 调试与 Block 执行过程

在 WSL2 上用 CPU 模式发射一次 `hello_world`，从打印结果和进程退出信息出发，追踪调试库怎样为各个 Block 准备执行环境、调用 Kernel 并等待执行结束。

## 0. 实验环境与源码

构建、运行和文件分析均在 WSL2 的 Ubuntu 24.04.4 LTS（x86-64，无昇腾板卡）上完成。使用 CANN 9.1.0、毕昇（clang 15.0.5）、CMake 3.28.3、GNU readelf 2.42 和 GNU objdump。以下命令在同一个 Bash 会话中执行。回显中的 `$HOME` 代表用户目录，反汇编摘录按列调整了空格。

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

### 1.1 配置和构建

[cpu-build.sh](../cpu-build.sh) 加载 `$HOME/Ascend/cann/set_env.sh`，用 `cmake --fresh` 配置工程，再编译、链接并运行 `demo`。脚本用 `tee` 分别保存三个阶段的输出。

```bash
bash cpu-build.sh
```

先从配置缓存确认模式和目标架构，再从构建日志提取传给毕昇的参数。以下摘出目标架构、运行模式、调试库相关选项和输出路径，行号相同的选项来自同一条命令。

```bash
d=results/cpu-build
grep -E '^CMAKE_ASC_(RUN_MODE|ARCHITECTURES):' "$d/build/CMakeCache.txt"
grep -E 'CMAKE_ASC_COMPILER' "$d/configure.log"
grep -noE -- '--[^ ]+|-isystem[^ ]+|-MF [^ ]+|-o [^ ]+|-c --[^ ]+|-l[^ ]+|Built target demo' "$d/build.log"
```

```text
CMAKE_ASC_ARCHITECTURES:STRING=dav-2201
CMAKE_ASC_RUN_MODE:UNINITIALIZED=cpu
-- CMAKE_ASC_COMPILER: $HOME/Ascend/cann-9.1.0/bin/bisheng
15:--npu-arch=dav-2201
15:--run-mode=cpu
15:-isystem$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include
15:--npu-arch=dav-2201
15:-MF CMakeFiles/demo.dir/hello_world.cpp.o.d
15:-o CMakeFiles/demo.dir/hello_world.cpp.o
15:-c --asc-aicore-lang
18:--npu-arch=dav-2201
18:--run-mode=cpu
18:-isystem$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include
18:--run-mode=cpu
18:-o demo
18:-lascendc_acl_stub
18:-lpem_davinci
18:-lcpudebug_cceprint
18:-lcpudebug_npuchk
18:-lcpudebug_stubreg
18:-lcpudebug
20:Built target demo
```

第 15 行用 `-c` 将源码编译成目标文件 `hello_world.cpp.o`，第 18 行把它链接成可执行文件 `demo`。两次调用都传入 `--run-mode=cpu`。编译时加入了 `tikicpulib` 的头文件目录，`-MF` 指定的 `hello_world.cpp.o.d` 记录了实际包含的头文件。链接时引入了 ACL 桩库和一组 CPU 调试库。

### 1.2 运行日志

脚本在 `$d` 下执行 `./build/demo`。按行号查看完整输出。

```bash
grep -n '^' "$d/run.log"
```

```text
1:[ascendc_acl_stub.cpp][check_interface:325]
2:[HOST][OK] aclInit: ret=0
3:[HOST][OK] aclrtSetDevice: ret=0
4:[HOST][OK] aclrtCreateStream: ret=0
5:[Block (1/8)]: Hello World!!!
6:[Block (6/8)]: Hello World!!!
7:[Block (3/8)]: Hello World!!!
8:[Block (2/8)]: Hello World!!!
9:[Block (0/8)]: Hello World!!!
10:[Block (4/8)]: Hello World!!!
11:[SUCCESS][CORE_0][pid 121] exit success!
12:[SUCCESS][CORE_1][pid 122] exit success!
13:[SUCCESS][CORE_2][pid 123] exit success!
14:[SUCCESS][CORE_3][pid 124] exit success!
15:[SUCCESS][CORE_4][pid 125] exit success!
16:[Block (5/8)]: Hello World!!!
17:[SUCCESS][CORE_5][pid 126] exit success!
18:[SUCCESS][CORE_6][pid 127] exit success!
19:[Block (7/8)]: Hello World!!!
20:[SUCCESS][CORE_7][pid 128] exit success!
21:[HOST] Kernel launch call returned; waiting for Stream completion.
22:[HOST][OK] aclrtSynchronizeStream: ret=0
23:[HOST][OK] aclrtDestroyStream: ret=0
24:[HOST][OK] aclrtResetDevice: ret=0
25:[HOST][OK] aclFinalize: ret=0
```

从 `aclInit` 到 `aclFinalize` 的 7 次 ACL 调用均返回 0，Block 0 至 7 各打印了一次。第 5–19 行的打印顺序为 1、6、3、2、0、4、5、7。其间还出现了源码中没有写出的 `[SUCCESS]` 提示，分别带有 `CORE_0` 至 `CORE_7` 和进程号（PID）121 至 128。最后一条退出提示在第 20 行，紧接着才是 `main` 中的发射返回提示。

## 2. Host 如何调用 Kernel

### 2.1 可执行文件与调试库

沿着构建日志中的调试库名称，检查 `demo` 的直接依赖。以下把分析结果写入 `$out`。

```bash
obj="$d/build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$d/build/demo"
out="$d-extra"
mkdir -p "$out"
readelf -h "$obj" "$demo" > "$out/headers.log"
readelf -W -d "$demo" > "$out/dynamic.log"
grep -E 'Type:|Machine:' "$out/headers.log"
grep -E 'FLAGS_1|NEEDED.*(cpudebug|pem_davinci|libruntime\.)' "$out/dynamic.log"
```

```text
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Type:                              DYN (Position-Independent Executable file)
  Machine:                           Advanced Micro Devices X86-64
 0x0000000000000001 (NEEDED)             Shared library: [libcpudebug_acl_stub.so]
 0x0000000000000001 (NEEDED)             Shared library: [libpem_davinci.so]
 0x0000000000000001 (NEEDED)             Shared library: [libcpudebug_cceprint.so]
 0x0000000000000001 (NEEDED)             Shared library: [libcpudebug_npuchk.so]
 0x0000000000000001 (NEEDED)             Shared library: [libcpudebug_stubreg.so]
 0x0000000000000001 (NEEDED)             Shared library: [libcpudebug.so]
 0x0000000000000001 (NEEDED)             Shared library: [libruntime.so]
 0x000000006ffffffb (FLAGS_1)            Flags: PIE
```

按输入顺序，`hello_world.cpp.o` 是 x86-64 可重定位文件，`demo` 是 x86-64 位置无关可执行文件（PIE）。`NEEDED` 列出了 `libcpudebug_acl_stub.so`、`libcpudebug.so` 和调试日志相关的动态库。接下来从 `main` 定位发射语句实际调用的函数。

### 2.2 发射点与本机函数

用 `objdump` 反汇编 `demo`。`-d` 展开机器指令，`-C` 还原 C++ 函数名。先在 `main` 中查找对 `hello_world` 的引用，以下摘录省略指令的原始字节并对齐空格。

```bash
host="$out/host-gnu.log"
objdump -d -C --no-show-raw-insn "$demo" > "$host"
sed -n '/<main>:/,/^$/p' "$host" | grep -F -A3 '<hello_world()>'
```

```text
27092: lea  -0x119(%rip),%rdi   # 26f80 <hello_world()>
27099: mov  %rbx,%rsi
2709c: mov  $0x8,%edx
270a1: call 27d90 <void AscendC::RunKernelFunctionOnCpu<void (*)()>(void (*)(), char const*, unsigned int)>
```

按 [Linux x86-64 函数传参约定](../../compile_link_load/report/appendix_x86_64_asm.md#6-hello-world-的函数传参与间接调用)，`lea` 把 `hello_world()` 的地址 `0x26f80` 放到第一个参数寄存器 `%rdi`，`mov $0x8,%edx` 把 Block 数 8 放到第三个参数寄存器。`call` 的目标是 `RunKernelFunctionOnCpu`。也就是说，`main` 把 Kernel 作为函数指针交给了调试框架。

先看这个指针指向的本机函数。下面摘录与两个打印参数有关的指令，保留入口和最后的跳转。

```bash
sed -n '/<hello_world()>:/,/^$/p' "$host"
```

```text
0000000000026f80 <hello_world()>:
26f8d: mov    0xc12c(%rip),%rcx    # 330c0 <block_idx@Base>
26f94: mov    (%rcx),%rcx
26fa5: mov    0xc124(%rip),%rsi    # 330d0 <sub_block_idx@Base>
26fac: movslq (%rsi),%rbx
26faf: add    %rdx,%rbx
26fb5: cmovne %rcx,%rbx
26fb9: call   317e0 <get_block_num()@plt>
26fbe: lea    -0x220ed(%rip),%rdi  # 4ed8 <_IO_stdin_used+0x78>
26fc5: mov    %rbx,%rsi
26fc8: mov    %rax,%rdx
26fd3: jmp    31770 <printf@plt>
```

函数读取 `block_idx` 和 `sub_block_idx` 等状态，把选出的编号保存在 `%rbx`。`get_block_num()` 返回的总数在 `%rax` 中。跳到 `printf` 前，`%rdi` 指向格式字符串，`%rsi` 和 `%rdx` 分别接收编号和总数，对应源码中的两个 `%ld`。

### 2.3 函数指针与进程管理

沿着第一个参数 `%rdi` 查看 `RunKernelFunctionOnCpu` 如何调用这个函数。

```bash
sed -n '/^0.*<void AscendC::RunKernelFunctionOnCpu.*>:/,/^$/p' "$host" |
  grep -E '>:|mov +%rdi,|call'
```

下面按地址摘出函数入口、指针保存、进程管理和间接调用附近的指令，省略初始化、异常处理和清理等调用。

```text
0000000000027d90 <void AscendC::RunKernelFunctionOnCpu<void (*)()>(void (*)(), char const*, unsigned int)>:
27da9: mov  %rdi,-0xe0(%rbp)
27e54: call 31a40 <get_process_num()@plt>
27f53: call 31a80 <set_block_dim(int)@plt>
27f58: call 31a90 <fork@plt>
28466: call 31af0 <waitpid@plt>
28856: call 31bb0 <AscendCBlockBegin(int, char const*, int, unsigned long const*)@plt>
2886d: call 31bd0 <set_ffts_base_addr(unsigned long)@plt>
28872: call *-0xe0(%rbp)
2888a: call 31bf0 <AscendCBlockEnd(int, char const*, int, unsigned long const*)@plt>
```

`0x27da9` 将函数指针存入栈上的 `-0xe0(%rbp)`，`0x28872` 的 `call *-0xe0(%rbp)` 取出同一个指针并调用。这个函数还调用了 `fork` 和 `waitpid`。按地址排列的指令中，`waitpid` 出现在间接调用之前。要分清哪些指令由父进程执行、哪些由子进程执行，需要查看分支条件。

## 3. 调试框架怎样执行各个 Block

### 3.1 父进程和子进程的分工

第 1.1 节的 `-isystem` 选项给出了调试库的头文件目录。用刚从反汇编中找到的 `RunKernelFunctionOnCpu` 在该目录搜索，摘出普通调用和定义，省略宏中的另一处调用。

```bash
inc="$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include"
(cd "$inc" && grep -nH 'RunKernelFunctionOnCpu(' *.h)
```

```text
cpu_debug_launch.h:26:    AscendC::RunKernelFunctionOnCpu(kernelFunc, mangling, numBlocks, args...);
kern_fwk.h:78:void RunKernelFunctionOnCpu(T kernelFunc, const char* funcName, unsigned numBlocks, Args... args)
```

`cpu_debug_launch.h` 第 26 行调用这个函数，`kern_fwk.h` 第 78 行给出定义。定义中的 `kernelFunc` 和 `numBlocks` 对应第 2.2 节的第一个和第三个参数。再查第 1.1 节 `-MF` 指定的依赖清单，核对这两个文件是否参与了本次编译。

```bash
grep -nE '/(cpu_debug_launch|kern_fwk)\.h' "$obj.d"
grep -n 'kern_fwk.h' "$inc/cpu_debug_launch.h"
```

```text
4:  $HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include/cpu_debug_launch.h \
302:  $HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include/kern_fwk.h \
17:#include "kern_fwk.h"
```

两份头文件都在依赖清单中，`cpu_debug_launch.h` 还直接包含了 `kern_fwk.h`。从定义处往下读，摘录与进程创建、Kernel 调用和退出有关的行，省略初始化、信号处理和异常处理。

```bash
nl -ba "$inc/kern_fwk.h" | sed -n '78,175p'
```

```text
106      block_num = numBlocks;
107      int processNum = get_process_num();
116      for (idx = 0; idx < processNum; ++idx) {
117          set_block_dim(idx);
118          int pid = fork();
119          blks[idx] = pid;
120          GetProcessId().push_back(pid);
121          procNameMap.insert({ pid, AscendC::GetCoreName(idx) });
122          if (pid == 0) {
135              #ifndef ASCENDC_NPUCHK_OFF
136              AscendCBlockBegin(static_cast<int32_t>(block_idx), funcName, argn, kargs);
137              #endif
139              set_ffts_base_addr(reinterpret_cast<uint64_t>(ffts_addr));
140              #ifndef ASCENDC_NPUCHK_OFF
142                  kernelFunc(args...);
149              AscendCBlockEnd(static_cast<int32_t>(block_idx), funcName, argn, kargs);
150              #else
151              kernelFunc(args...);
153              #endif
154              exit(0);
155          }
156      }
168      if (idx >= processNum) {
169          for (idx = 0; idx < processNum; ++idx) {
171              waitpid(blks[idx], &status, 0);
172              if (status == 0) {
173                  std::cout << "[SUCCESS][" << procNameMap[blks[idx]] <<
174                      "][pid " + std::to_string(blks[idx]) + "] exit success!" << std::endl;
```

- 第 106–118 行先保存发射传入的 Block 总数，再由 `get_process_num()` 给出循环次数。每轮先调用 `set_block_dim(idx)` 设置当前执行上下文，再调用 `fork()` 创建子进程。
- 子进程中 `fork()` 返回 0，进入第 122 行的分支。反汇编中间接调用的前后分别有 `AscendCBlockBegin` 和 `AscendCBlockEnd`，对应启用检查时第 142 行的 `kernelFunc(args...)`，执行第 2.2 节的本机 `hello_world()`。子进程在第 154 行退出。
- 父进程保存每个子进程的 PID，完成创建循环后逐个调用 `waitpid`，检查退出状态并打印 `[SUCCESS]`。

回看第 1.2 节，PID 121–128 对应 8 条成功退出记录，正好与这次发射的 8 个 Block 相符。父进程按数组下标等待，因而 `CORE_0` 到 `CORE_7` 的退出提示按编号排列。各子进程自行调用 `printf`，所以 Hello World 的编号顺序可以与退出提示不同。等父进程收完所有退出状态，发射调用才返回到 `main`。

### 3.2 调试日志

头文件第 139 行和反汇编中紧邻间接调用的 `0x2886d` 都指向 `set_ffts_base_addr`。第 2.1 节的动态依赖里有负责打印和检查的调试库。先列出 `demo` 的工作目录，再从生成的文件中查找这次调用。

```bash
ls -1 "$d"
```

```text
build
build.log
cceprint
configure.log
npuchk
run.log
stub_reg.log
```

`cceprint/`、`npuchk/` 与调试库名称对应。以下各取编号 0 的一份文件，摘录调用和检查提示。

```bash
grep -nH 'set_ffts_base_addr' "$d"/{cceprint,npuchk}/*
```

```text
results/cpu-build/cceprint/_Z11hello_worldv_0_0_vec.cce:2:set_ffts_base_addr((uint64_t)0x70e7627f96a0);
results/cpu-build/npuchk/_Z11hello_worldv_0_0_vec_npuchk.log:4:[set_ffts_base_addr] unsupported
```

统计记录这项调用的 `.cce` 文件数，再按行号和内容汇总检查日志中的 `unsupported` 提示。

```bash
grep -l 'set_ffts_base_addr' "$d"/cceprint/*.cce | wc -l
grep -nH 'unsupported' "$d"/npuchk/*.log | cut -d: -f2- | sort | uniq -c
```

```text
8
      8 4:[set_ffts_base_addr] unsupported
```

8 份 `.cce` 文件记录了该调用，8 份检查日志的第 4 行均标记它为 `unsupported`。本次运行继续执行了后面的 Kernel 打印。

## 4. 调试程序中保留的 Device 二进制

### 4.1 提取内嵌二进制

第 1.1 节的编译命令还传入了 `--npu-arch=dav-2201`。列出目标文件和可执行文件的节表，先按编译选项 `--asc-aicore-lang` 中的 `aicore` 查找相关节。以下摘出 `.aicore_binary` 及表头。两行依次来自 `.o` 和 `demo`。

```bash
readelf -W -S "$obj" "$demo" > "$out/sections.log"
grep -m1 '\[Nr\]' "$out/sections.log"
grep -i aicore "$out/sections.log"
```

```text
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 3] .aicore_binary    PROGBITS        0000000000000000 0004c8 01f578 00  WA  0   0  8
  [26] .aicore_binary    PROGBITS        0000000000034180 031180 01f578 00  WA  0   0  8
```

`Off` 给出节在文件中的起始偏移，`Size` 给出长度。链接后偏移从 `0x4c8` 变为 `0x31180`，长度均为 `0x1f578`（128376 字节）。将这两组值代入 `dd`，按字节提取并比较。

```bash
dd if="$obj" of="$out/obj.bin" iflag=skip_bytes,count_bytes \
  skip=$((0x4c8)) count=$((0x1f578)) status=none
dd if="$demo" of="$out/demo.bin" iflag=skip_bytes,count_bytes \
  skip=$((0x31180)) count=$((0x1f578)) status=none
cmp "$out/obj.bin" "$out/demo.bin"
echo $?
```

```text
0
```

`cmp` 返回 0，两份切片逐字节一致。先读取 `obj.bin` 的前四个字节，判断切片的文件格式。

```bash
od -An -tx1 -N4 "$out/obj.bin"
```

```text
7f 45 4c 46
```

这四个字节是 ELF 魔数。用 `readelf` 查看文件头、节表和符号表，核对代码节、调试信息和 `hello_world()` 的位置。

```bash
readelf -h "$out/obj.bin" > "$out/inner-header.log"
readelf -W -S "$out/obj.bin" > "$out/inner-sections.log"
readelf -W -s -C "$out/obj.bin" > "$out/inner-symbols.log"
grep -E 'Data:|Type:|Machine:' "$out/inner-header.log"
grep -E '\] \.(text |ascend\.meta\.|debug_info |debug_line )' "$out/inner-sections.log"
grep -F 'hello_world()' "$out/inner-symbols.log" | grep FUNC
```

```text
  Data:                              2's complement, little endian
  Type:                              EXEC (Executable file)
  Machine:                           <unknown>: 0x1029
  [ 1] .text             PROGBITS        0000000000000000 0000e8 000884 00  AX  0   0  4
  [ 7] .debug_info       PROGBITS        0000000000000000 00163e 0059b8 00      0   0  1
  [15] .debug_line       PROGBITS        0000000000000000 011413 000a54 00      0   0  1
  [21] .ascend.meta._Z11hello_worldv NOTE            0000000000000000 015ac8 000018 00      0   0  4
  1417: 0000000000000000  2180 FUNC    GLOBAL DEFAULT    1 hello_world()
```

切片本身是一个小端序、类型为 `EXEC` 的 ELF。`readelf` 将其机器类型显示为 `0x1029`。结合编译目标和 `.ascend.meta._Z11hello_worldv` 中的 Kernel 名称，可以识别出这份内嵌的 Device ELF。

`hello_world()` 的节索引为 1，对应 `.text`。函数与该节的起始地址都是 0，函数大小 2180 字节恰好等于节长 `0x884`。整个 Device ELF 还包括 `.debug_info`、`.debug_line` 等调试信息。

### 4.2 两个同名函数与装载入口

在外层目标文件中查找同名函数，并按 `Ndx` 检查第 3 节 `.aicore_binary` 起点的符号。以下摘录相关条目。

```bash
readelf -W -s -C "$obj" > "$out/symbols.log"
grep -E 'DEFAULT +3 |FUNC.*hello_world\(\)$' "$out/symbols.log"
```

```text
     2: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT    3 fatbinData
   340: 0000000000000110    88 FUNC    GLOBAL DEFAULT    1 hello_world()
```

外层目标文件中的 `hello_world()` 占 88 字节，内层同名函数占 2180 字节。要确认第 2.2 节传给调试框架的地址对应哪一个函数，再查链接后的 `demo`。

```bash
readelf -WsC "$demo" | grep 'FUNC.*hello_world()$'
```

```text
109: 0000000000026f80 88 FUNC GLOBAL DEFAULT 16 hello_world()
```

地址 `0x26f80` 与 `main` 放入 `%rdi` 的值相同，大小仍为 88 字节。调试框架调用的正是这个 x86-64 函数。

内嵌二进制另有一个入口标记。上面的目标文件符号表中，`fatbinData` 位于第 3 节的偏移 0。按名称查找相关符号，除起点外还有以下两项。

```bash
grep 'fatbinData' "$out/symbols.log"
```

```text
4: 0000000000000008 8 OBJECT LOCAL DEFAULT 4 fatbinDataPtr
5: 0000000000000010 8 OBJECT LOCAL DEFAULT 4 fatbinDataLength
```

用指针名 `fatbinDataPtr` 在 `demo` 的反汇编中定位读取位置，连同后三条指令一起查看。

```bash
grep -A3 '<fatbinDataPtr>' "$host"
```

```text
26f13: mov  0xd246(%rip),%rdi   # 34160 <fatbinDataPtr>
26f1a: mov  0xd247(%rip),%rsi   # 34168 <fatbinDataLength>
26f21: lea  0x2cb30(%rip),%rdx  # 53a58 <binHandle>
26f28: call 26e70 <BishengDevBinaryEagerRegister>
```

`fatbinDataPtr` 和 `fatbinDataLength` 分别传入前两个参数寄存器。查看这组指令所在的函数以及 `BishengDevBinaryEagerRegister` 调用的接口。

```bash
awk '/^[[:xdigit:]]+ <.*>:/ {fn=$0} /<fatbinDataPtr>/ {print fn}' "$host"
sed -n '/<BishengDevBinaryEagerRegister>:/,/^$/p' "$host" | grep -w call
```

```text
0000000000026ef0 <__cce_rtLinkedDevBinaryEagerLoad>:
26e96: call 31750 <memset@plt>
26ed7: call 31760 <aclrtBinaryLoadFromData@plt>
```

读取指针的函数名为 `__cce_rtLinkedDevBinaryEagerLoad`。反查跳到这个入口的指令，保留上一行的函数名。

```bash
grep -B1 'jmp .*<__cce_rtLinkedDevBinaryEagerLoad>' "$host"
```

```text
00000000000272f0 <cceModuleCtor>:
272f0: jmp  26ef0 <__cce_rtLinkedDevBinaryEagerLoad>
```

`cceModuleCtor` 跳转到 `__cce_rtLinkedDevBinaryEagerLoad`，后者把指针和长度交给 `BishengDevBinaryEagerRegister`。这条静态装载路径通向 `aclrtBinaryLoadFromData`。第 2 节从 `main` 追到的打印路径则通向本机 `printf`。

## 5. 实验结论与文件位置

本次 CPU 调试中，`main` 把本机函数指针和 Block 数 8 传给 `RunKernelFunctionOnCpu`。调试框架在每次 `fork()` 前设置执行上下文，8 个子进程分别调用 `hello_world()`，打印出编号 0 至 7 和总数 8。父进程逐个等待子进程退出后返回，随后 `aclrtSynchronizeStream` 返回 0。

`demo` 还保留了 128376 字节的 Device ELF。本次打印用到的是 Host 中的 88 字节函数。8 份检查日志均将打印前的 `set_ffts_base_addr` 标记为 `unsupported`。

### 文件位置

| 本地位置 | 内容 |
| --- | --- |
| `src/`、`cpu-build.sh` | 实验源码、构建配置和脚本 |
| `results/cpu-build/` | `configure.log`、`build.log`、`run.log`、`build/` 及调试库输出 `cceprint/`、`npuchk/`、`stub_reg.log` |
| `results/cpu-build-extra/` | `host-gnu.log`、外层 ELF 分析日志、`obj.bin`、`demo.bin` 和 `inner-*.log` |
