---
experiment_time: 2026-12-21
last_edit_time: 2026-12-24
description: 在 WSL2 上构建并运行 CPU 模式的 Ascend C Hello World，结合进程日志、Host 反汇编与调试库头文件追踪每个 Block 的打印过程。
conclusion: 本次发射由 8 个子进程分别调用本机 x86-64 函数 hello_world()，Block 0 至 7 各打印一次。父进程等待子进程退出后，发射调用返回。
---
# Ascend C Hello World 的 CPU 调试与 Block 执行过程

在 WSL2 上用 CPU 模式发射一次 `hello_world`，从打印结果和进程退出信息出发，追踪调试库怎样为各个 Block 准备执行环境、调用 Kernel 并等待执行结束。

## 0. 实验环境与源码

构建、运行和文件分析均在 WSL2 的 Ubuntu 24.04.4 LTS（x86-64，无昇腾板卡）上完成。使用 CANN 9.1.0、毕昇（clang 15.0.5）、CMake 3.28.3、GNU readelf 2.42 和 GNU objdump。实验工作目录为 `/mnt/e/github/AI-Kernel-101/lab/hello_world/`。下文的 `$HOME` 表示当前用户的主目录，日志中用它代写安装路径的用户目录部分。

本次构建使用以下两个文件。表中列出各自的 Git 对象 ID，便于核对源码版本。

| 文件 | 用途 | Git 对象 ID |
| --- | --- | --- |
| [src/hello_world.cpp](../src/hello_world.cpp) | 定义 Kernel 和 Host 程序入口 `main` | `2e5818380cfbd6ad2e05e652004f3eeea71b45a2` |
| [src/CMakeLists.txt](../src/CMakeLists.txt) | 指定按 ASC 语言编译源码，生成可执行文件 `demo` | `6b580db8d8c3b9bc507578519ea57e0beb96df6b` |

**Kernel 定义**（[第 11–14 行](../src/hello_world.cpp#L11-L14)）。每个逻辑 Block 用 `GetBlockIdx()` 取得自己的编号，用 `GetBlockNum()` 取得 Block 总数，并打印这两个值。

```cpp
__global__ __vector__ void hello_world()
{
    printf("[Block (%ld/%ld)]: Hello World!!!\n", AscendC::GetBlockIdx(), AscendC::GetBlockNum());
}
```

**Host 发射与同步**（[`main` 第 46–50 行](../src/hello_world.cpp#L46-L50)）。`stream` 是 Host 在[第 41–44 行](../src/hello_world.cpp#L41-L44)用 `aclrtCreateStream` 创建的 Stream 句柄。Host 在发射调用返回后打印一行提示，再调用 `aclrtSynchronizeStream` 等待该 Stream 上的任务完成。`CheckAcl` 检查接口的返回值并打印结果。

```cpp
hello_world<<<8, 0, stream>>>();
std::printf("[HOST] Kernel launch call returned; waiting for Stream completion.\n");
if (!CheckAcl(aclrtSynchronizeStream(stream), "aclrtSynchronizeStream")) {
    break;
}
```

发射参数 `8` 指定了 8 个逻辑 Block，因此预期日志中从 `(0/8)` 到 `(7/8)` 各出现一次。

## 1. 构建与运行

### 1.1 配置和构建

在实验目录执行 [cpu-build.sh](../cpu-build.sh)。脚本加载 CANN 的环境配置文件 `$HOME/Ascend/cann/set_env.sh`，选择 CPU 调试模式和 `dav-2201` 目标架构，依次完成配置、构建和运行。

```bash
cd /mnt/e/github/AI-Kernel-101/lab/hello_world
bash cpu-build.sh
```

脚本创建 `results/cpu-build/`，并在这个目录中执行各阶段的命令。[脚本第 15–21 行](../cpu-build.sh#L15-L21) 用 `tee` 将标准输出和错误输出同时显示在终端并保存到相应的日志。下面是本节用到的文件。

```text
results/cpu-build/
├── configure.log          CMake 配置日志
├── build.log              编译和链接命令及其输出
├── run.log                demo 的运行日志
└── build/                 CMake 构建目录
    ├── CMakeCache.txt     本次配置使用的参数
    ├── CMakeFiles/        各构建目标的中间文件
    └── demo               可执行文件
```

**配置。** 脚本用 `cmake --fresh` 生成构建目录。`build/CMakeCache.txt` 第 37、65 行分别记录目标架构和运行模式。

```text
CMAKE_ASC_ARCHITECTURES:STRING=dav-2201
CMAKE_ASC_RUN_MODE:UNINITIALIZED=cpu
```

`configure.log` 第 2 行给出了 CMake 选用的毕昇编译器路径。

```text
-- CMAKE_ASC_COMPILER: $HOME/Ascend/cann-9.1.0/bin/bisheng
```

**编译。** 脚本用 `cmake --build build --verbose --parallel 1` 构建 `demo`。`--verbose` 让实际的编译和链接命令出现在 `build.log` 中。下面两条命令均以 `build/` 为工作目录，按参数分行，省略其余头文件目录、库搜索路径和部分公共选项。

`build.log` 第 15 行将 `hello_world.cpp` 编译为目标文件 `CMakeFiles/demo.dir/hello_world.cpp.o`。

```text
$HOME/Ascend/cann-9.1.0/bin/bisheng
    -std=c++17 --npu-arch=dav-2201 -g
    -D_GLIBCXX_USE_CXX11_ABI=0 -D__NPU_ARCH__=2201 --run-mode=cpu
    -isystem$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include
    --npu-arch=dav-2201 -MD -MT CMakeFiles/demo.dir/hello_world.cpp.o
    -MF CMakeFiles/demo.dir/hello_world.cpp.o.d
    -o CMakeFiles/demo.dir/hello_world.cpp.o -c --asc-aicore-lang
    /mnt/e/github/AI-Kernel-101/lab/hello_world/src/hello_world.cpp
```

`--run-mode=cpu` 选择 CPU 调试模式。`-isystem` 指定的 `tikicpulib/lib/include/` 是调试库的头文件目录。`-MF` 指定编译依赖清单 `hello_world.cpp.o.d`，其中列出了本次编译实际用到的头文件。

**链接。** `build.log` 第 18 行再次调用毕昇，把上一步的目标文件链接成 `demo`。

```text
$HOME/Ascend/cann-9.1.0/bin/bisheng
    --npu-arch=dav-2201 -g -D_GLIBCXX_USE_CXX11_ABI=0 -D__NPU_ARCH__=2201
    --run-mode=cpu -Wl,--disable-new-dtags
    CMakeFiles/demo.dir/hello_world.cpp.o -o demo
    -Wl,-Bdynamic,--no-as-needed -lascendc_acl_stub -lpem_davinci
    -lcpudebug_cceprint -lcpudebug_npuchk -lcpudebug_stubreg -lcpudebug
    -lc_sec -lstdc++ -lruntime
```

链接时也传入了 `--run-mode=cpu`。`-lascendc_acl_stub` 引入 ACL 桩库，`-lcpudebug` 等选项引入 CPU 调试库。`build.log` 第 20 行记录了构建结果。

```text
[100%] Built target demo
```

### 1.2 运行日志

脚本在 `results/cpu-build/` 中执行 `./build/demo`。以下是 `results/cpu-build/run.log` 的完整内容，左侧补上了行号。

```text
 1   [ascendc_acl_stub.cpp][check_interface:325]
 2   [HOST][OK] aclInit: ret=0
 3   [HOST][OK] aclrtSetDevice: ret=0
 4   [HOST][OK] aclrtCreateStream: ret=0
 5   [Block (1/8)]: Hello World!!!
 6   [Block (6/8)]: Hello World!!!
 7   [Block (3/8)]: Hello World!!!
 8   [Block (2/8)]: Hello World!!!
 9   [Block (0/8)]: Hello World!!!
10   [Block (4/8)]: Hello World!!!
11   [SUCCESS][CORE_0][pid 121] exit success!
12   [SUCCESS][CORE_1][pid 122] exit success!
13   [SUCCESS][CORE_2][pid 123] exit success!
14   [SUCCESS][CORE_3][pid 124] exit success!
15   [SUCCESS][CORE_4][pid 125] exit success!
16   [Block (5/8)]: Hello World!!!
17   [SUCCESS][CORE_5][pid 126] exit success!
18   [SUCCESS][CORE_6][pid 127] exit success!
19   [Block (7/8)]: Hello World!!!
20   [SUCCESS][CORE_7][pid 128] exit success!
21   [HOST] Kernel launch call returned; waiting for Stream completion.
22   [HOST][OK] aclrtSynchronizeStream: ret=0
23   [HOST][OK] aclrtDestroyStream: ret=0
24   [HOST][OK] aclrtResetDevice: ret=0
25   [HOST][OK] aclFinalize: ret=0
```

从 `aclInit` 到 `aclFinalize` 的 7 次 ACL 调用均返回 0，Block 0 至 7 各打印了一次。第 5–19 行的打印顺序为 1、6、3、2、0、4、5、7。其间还出现了源码中没有写出的 `[SUCCESS]` 提示，分别带有 `CORE_0` 至 `CORE_7` 和进程号（PID）121 至 128。最后一条退出提示在第 20 行，紧接着才是 `main` 中的发射返回提示。

## 2. Host 如何调用 Kernel

### 2.1 可执行文件与调试库

构建脚本结束后，当前 Bash 仍在实验目录中。进入 `results/`，另建 `cpu-build-extra/` 存放分析结果，与脚本生成的 `cpu-build/` 并列。

```bash
cd results
mkdir -p cpu-build-extra
```

**后续命令均在 `lab/hello_world/results/` 下执行。** 用 `readelf -h` 依次读取目标文件和可执行文件的 ELF 文件头，保存到 `cpu-build-extra/headers.log`。用 `readelf -W -d` 读取 `demo` 的动态节，保存到 `cpu-build-extra/dynamic.log`。

```bash
readelf -h cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o cpu-build/build/demo \
  > cpu-build-extra/headers.log
readelf -W -d cpu-build/build/demo > cpu-build-extra/dynamic.log
```

`headers.log` 第 10–11、32–33 行分别给出 `hello_world.cpp.o` 和 `demo` 的类型及架构。

```text
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Type:                              DYN (Position-Independent Executable file)
  Machine:                           Advanced Micro Devices X86-64
```

`dynamic.log` 第 5–10、13、23 行列出了与调试库、运行时（runtime）及位置无关可执行文件（PIE）标志有关的条目。

```text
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

用 GNU objdump 将 `demo` 的反汇编结果写入 `cpu-build-extra/host-gnu.log`。`-d` 展开机器指令，`-C` 还原 C++ 函数名，`--no-show-raw-insn` 省略指令的原始字节。

```bash
objdump -d -C --no-show-raw-insn cpu-build/build/demo > cpu-build-extra/host-gnu.log
```

从源码中 `main` 发射 `hello_world` 的位置入手。`host-gnu.log` 第 229–232 行是 `main` 中引用 `hello_world()` 的指令及随后三条指令。下文反汇编摘录调整了空格，左列为十六进制地址。

```text
27092: lea  -0x119(%rip),%rdi   # 26f80 <hello_world()>
27099: mov  %rbx,%rsi
2709c: mov  $0x8,%edx
270a1: call 27d90 <void AscendC::RunKernelFunctionOnCpu<void (*)()>(void (*)(), char const*, unsigned int)>
```

按 [Linux x86-64 函数传参约定](../../compile_link_load/report/appendix_x86_64_asm.md#6-hello-world-的函数传参与间接调用)，`lea` 把 `hello_world()` 的地址 `0x26f80` 放到第一个参数寄存器 `%rdi`，`mov $0x8,%edx` 把 Block 数 8 放到第三个参数寄存器。`call` 的目标是 `RunKernelFunctionOnCpu`。也就是说，`main` 把 Kernel 作为函数指针交给了调试框架。

顺着 `0x26f80` 找到 `host-gnu.log` 第 160–184 行的 `hello_world()`。以下保留函数入口、两个打印参数的准备过程和最后的跳转，省略栈帧建立与恢复等指令。

```text
0000000000026f80 <hello_world()>:
26f86: mov    0xc12b(%rip),%rax    # 330b8 <g_coreType@Base>
26f8d: mov    0xc12c(%rip),%rcx    # 330c0 <block_idx@Base>
26f94: mov    (%rcx),%rcx
26f97: mov    0xc12a(%rip),%rdx    # 330c8 <g_taskRation@Base>
26f9e: movslq (%rdx),%rdx
26fa1: imul   %rcx,%rdx
26fa5: mov    0xc124(%rip),%rsi    # 330d0 <sub_block_idx@Base>
26fac: movslq (%rsi),%rbx
26faf: add    %rdx,%rbx
26fb2: cmpl   $0x2,(%rax)
26fb5: cmovne %rcx,%rbx
26fb9: call   317e0 <get_block_num()@plt>
26fbe: lea    -0x220ed(%rip),%rdi  # 4ed8 <_IO_stdin_used+0x78>
26fc5: mov    %rbx,%rsi
26fc8: mov    %rax,%rdx
26fd3: jmp    31770 <printf@plt>
```

函数读取 `block_idx` 和 `sub_block_idx` 等状态，把选出的编号保存在 `%rbx`。`get_block_num()` 返回的总数在 `%rax` 中。跳到 `printf` 前，`%rdi` 指向格式字符串，`%rsi` 和 `%rdx` 分别接收编号和总数，对应源码中的两个 `%ld`。

### 2.3 函数指针与进程管理

回到 `main` 的 `0x270a1`，`call` 的目标地址是 `0x27d90`。从 `host-gnu.log` 第 1180 行的 `RunKernelFunctionOnCpu` 入口开始，跟踪第一个参数寄存器 `%rdi` 中的函数指针。以下按地址摘出第 1180–1807 行中的指针保存、进程管理、Block 处理和间接调用指令。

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

要核对 `fork()` 后的分支，先在第 1.1 节的编译依赖清单 `cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o.d` 中定位调试库头文件。第 4 行列出了负责发射的 `cpu_debug_launch.h`，路径就在 `-isystem` 指定的目录下。

```text
$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include/cpu_debug_launch.h \
```

在 `cpu_debug_launch.h` 中查找反汇编里出现的函数名 `RunKernelFunctionOnCpu`。第 26 行调用了它。以下摘录该文件第 17 行的包含语句和第 21–27 行的调用代码。

```cpp
#include "kern_fwk.h"

template <typename T, typename... Args>
inline void AscCPUKernelLaunch(
    unsigned numBlocks, void* dynicsize, aclrtStream stream, const char *mangling, T kernelFunc, Args... args)
{
    AscendC::SetKernelMode(KernelModeRegister::GetInstance().GetKenelMode(mangling));
    AscendC::RunKernelFunctionOnCpu(kernelFunc, mangling, numBlocks, args...);
}
```

沿着 `#include "kern_fwk.h"` 继续找函数定义。`hello_world.cpp.o.d` 第 302 行给出了这个头文件的实际路径。

```text
$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include/kern_fwk.h \
```

`kern_fwk.h` 第 77–78 行定义了函数模板。第一个参数 `kernelFunc` 接收函数指针，第三个参数 `numBlocks` 接收 Block 数，与第 2.2 节中 `%rdi` 和 `%edx` 的传参顺序一致。

```cpp
template<typename T, typename... Args>
void RunKernelFunctionOnCpu(T kernelFunc, const char* funcName, unsigned numBlocks, Args... args)
```

以下摘录 `kern_fwk.h` 第 106–174 行中创建进程、调用 Kernel 和等待退出的代码。左侧保留源文件行号，省略初始化、信号处理和异常处理等代码。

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

`kern_fwk.h` 第 139 行在调用 Kernel 前执行 `set_ffts_base_addr`。第 2.3 节的反汇编也显示，`0x2886d` 调用该函数，紧接着的 `0x28872` 就是间接调用。

第 2.1 节中 `demo` 直接依赖 `libcpudebug_cceprint.so` 和 `libcpudebug_npuchk.so`。运行目录下的 `cpu-build/cceprint/` 保存调试库记录的调用，`cpu-build/npuchk/` 保存相应的检查结果。以文件名中编号为 0 的一组记录为例。

`cpu-build/cceprint/_Z11hello_worldv_0_0_vec.cce` 第 2 行记录了传入的地址。

```text
set_ffts_base_addr((uint64_t)0x70e7627f96a0);
```

`cpu-build/npuchk/_Z11hello_worldv_0_0_vec_npuchk.log` 第 2、4 行用十进制记录同一地址，并给出检查结果。

```text
### set_ffts_base_addr((uint64_t)124139092285088);

[set_ffts_base_addr] unsupported
```

逐份核对编号 0 至 7 的文件，8 份 `.cce` 文件都记录了这项调用，8 份检查日志的第 4 行都将它标记为 `unsupported`。第 1.2 节的 `run.log` 显示，随后 8 个 Block 都完成了打印。

## 4. 调试程序中保留的 Device 二进制

### 4.1 提取内嵌二进制

第 1.1 节的编译命令除了 `--run-mode=cpu`，还指定了 `--npu-arch=dav-2201` 和 `--asc-aicore-lang`。为查找编译器生成的 Device 二进制，用 `readelf -W -S` 读取链接前后的节表，保存到 `cpu-build-extra/sections.log`。

```bash
readelf -W -S cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o cpu-build/build/demo \
  > cpu-build-extra/sections.log
```

在节名中查找编译选项里的 `aicore`，两份节表都列出了 `.aicore_binary`。以下摘录 `sections.log` 第 6 行的表头、第 10 行的目标文件条目和第 372 行的可执行文件条目。

```text
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 3] .aicore_binary    PROGBITS        0000000000000000 0004c8 01f578 00  WA  0   0  8
  [26] .aicore_binary    PROGBITS        0000000000034180 031180 01f578 00  WA  0   0  8
```

`Off` 是文件偏移，`Size` 是节长，两列都用十六进制表示。链接后偏移从 `0x4c8` 变为 `0x31180`，长度均为 `0x1f578`（128376 字节）。

用 GNU dd 按字节跳过 `skip` 指定的偏移，再读取 `count` 指定的长度。目标文件中的切片保存为 `cpu-build-extra/obj.bin`，可执行文件中的切片保存为 `cpu-build-extra/demo.bin`。用 `cmp` 逐字节比较两份切片，紧接着用 `echo $?` 显示上一条命令的退出码。

```bash
dd if=cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o of=cpu-build-extra/obj.bin \
  iflag=skip_bytes,count_bytes skip=$((0x4c8)) count=$((0x1f578)) status=none
dd if=cpu-build/build/demo of=cpu-build-extra/demo.bin \
  iflag=skip_bytes,count_bytes skip=$((0x31180)) count=$((0x1f578)) status=none
cmp cpu-build-extra/obj.bin cpu-build-extra/demo.bin
echo $?
```

```text
0
```

`cmp` 返回 0，两份切片逐字节一致。用 `od` 将 `obj.bin` 的前四个字节按十六进制显示，判断文件格式。

```bash
od -An -tx1 -N4 cpu-build-extra/obj.bin
```

```text
7f 45 4c 46
```

这四个字节是 ELF 魔数。用 `readelf` 解析 `obj.bin`，将文件头、节表和符号表分别写入 `cpu-build-extra/` 下的 `inner-header.log`、`inner-sections.log` 和 `inner-symbols.log`。

```bash
readelf -h cpu-build-extra/obj.bin > cpu-build-extra/inner-header.log
readelf -W -S cpu-build-extra/obj.bin > cpu-build-extra/inner-sections.log
readelf -W -s -C cpu-build-extra/obj.bin > cpu-build-extra/inner-symbols.log
```

`inner-header.log` 第 4、8、9 行给出字节序、文件类型和机器类型。

```text
  Data:                              2's complement, little endian
  Type:                              EXEC (Executable file)
  Machine:                           <unknown>: 0x1029
```

`inner-sections.log` 第 4、6、12、20、26 行列出了表头、代码节、调试信息和带有 Kernel 名称的元数据节。

```text
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 1] .text             PROGBITS        0000000000000000 0000e8 000884 00  AX  0   0  4
  [ 7] .debug_info       PROGBITS        0000000000000000 00163e 0059b8 00      0   0  1
  [15] .debug_line       PROGBITS        0000000000000000 011413 000a54 00      0   0  1
  [21] .ascend.meta._Z11hello_worldv NOTE            0000000000000000 015ac8 000018 00      0   0  4
```

`inner-symbols.log` 第 3、1421 行给出了表头和 `hello_world()` 的函数符号。`Ndx` 表示所在节的编号，`Size` 表示函数占用的字节数。

```text
   Num:    Value          Size Type    Bind   Vis      Ndx Name
  1417: 0000000000000000  2180 FUNC    GLOBAL DEFAULT    1 hello_world()
```

切片本身是一个小端序、类型为 `EXEC` 的 ELF。`readelf` 将其机器类型显示为 `0x1029`。结合编译目标和 `.ascend.meta._Z11hello_worldv` 中的 Kernel 名称，可以识别出这份内嵌的 Device ELF。

`hello_world()` 的节索引为 1，对应 `.text`。函数与该节的起始地址都是 0，函数大小 2180 字节恰好等于节长 `0x884`。整个 Device ELF 还包括 `.debug_info`、`.debug_line` 等调试信息。

### 4.2 两个同名函数与装载入口

为区分内嵌 Device ELF 与 Host 程序中的同名函数，用 `readelf` 读取 Host 目标文件的符号表，保存到 `cpu-build-extra/symbols.log`。

```bash
readelf -W -s -C cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o \
  > cpu-build-extra/symbols.log
```

第 4.1 节的节表显示，`.aicore_binary` 在目标文件中是第 3 节。以下摘录 `symbols.log` 第 6、344 行，分别对应第 3 节起点的符号和 Host 函数 `hello_world()`。

```text
     2: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT    3 fatbinData
   340: 0000000000000110    88 FUNC    GLOBAL DEFAULT    1 hello_world()
```

外层目标文件中的 `hello_world()` 占 88 字节，内层同名函数占 2180 字节。再用 `readelf` 直接查看可执行文件 `demo` 的符号表，确认链接后的函数地址。以下从终端输出中摘出第 109 号符号。

```bash
readelf -W -s -C cpu-build/build/demo
```

```text
109: 0000000000026f80 88 FUNC GLOBAL DEFAULT 16 hello_world()
```

地址 `0x26f80` 与 `main` 放入 `%rdi` 的值相同，大小仍为 88 字节。调试框架调用的正是这个 x86-64 函数。

回到 Host 目标文件，`fatbinData` 标记了 `.aicore_binary` 的起点。`symbols.log` 第 8–9 行还有两个同名前缀的数据符号，分别表示指针和长度。

```text
4: 0000000000000008 8 OBJECT LOCAL DEFAULT 4 fatbinDataPtr
5: 0000000000000010 8 OBJECT LOCAL DEFAULT 4 fatbinDataLength
```

用 `fatbinDataPtr` 在第 2.2 节生成的 `cpu-build-extra/host-gnu.log` 中定位读取指针的指令。以下摘录第 121 行的函数入口和第 129–132 行的参数准备与调用指令。

```text
0000000000026ef0 <__cce_rtLinkedDevBinaryEagerLoad>:
26f13: mov  0xd246(%rip),%rdi   # 34160 <fatbinDataPtr>
26f1a: mov  0xd247(%rip),%rsi   # 34168 <fatbinDataLength>
26f21: lea  0x2cb30(%rip),%rdx  # 53a58 <binHandle>
26f28: call 26e70 <BishengDevBinaryEagerRegister>
```

`__cce_rtLinkedDevBinaryEagerLoad` 将指针和长度放入 `%rdi` 和 `%rsi`，再调用 `BishengDevBinaryEagerRegister`。`host-gnu.log` 第 92、115 行给出了后者的入口和调用装载接口的指令。

```text
0000000000026e70 <BishengDevBinaryEagerRegister>:
26ed7: call 31760 <aclrtBinaryLoadFromData@plt>
```

再向上追踪调用关系。`host-gnu.log` 第 357–358 行显示，跳到 `__cce_rtLinkedDevBinaryEagerLoad` 的指令位于 `cceModuleCtor` 入口。

```text
00000000000272f0 <cceModuleCtor>:
272f0: jmp  26ef0 <__cce_rtLinkedDevBinaryEagerLoad>
```

`cceModuleCtor` 跳转到 `__cce_rtLinkedDevBinaryEagerLoad`，后者把指针和长度交给 `BishengDevBinaryEagerRegister`。这条静态装载路径通向 `aclrtBinaryLoadFromData`。第 2 节从 `main` 追到的打印路径则通向本机 `printf`。

## 5. 实验结论与文件位置

### 实验结论

- **本次 CPU 调试用 8 个子进程模拟 8 个逻辑 Block，每个子进程调用一次本机的 `hello_world()`。** 调试框架在每次 `fork()` 前设置当前 Block 的执行上下文。各子进程执行同一段代码，从各自的上下文中取得编号和总数，因此 `(0/8)` 到 `(7/8)` 各打印一次。

- **`demo` 中有两份 `hello_world()`，本次打印走的是 Host 的 x86-64 代码。** `main` 传给 `RunKernelFunctionOnCpu` 的地址 `0x26f80` 指向 88 字节的本机函数，沿这个函数可以追到 `printf`。另一份同名函数占 2180 字节，保存在 `demo` 内嵌的 128376 字节 Device ELF 中。

- **父进程等到所有子进程退出，发射调用才返回。** 子进程各自打印，父进程按创建顺序逐个调用 `waitpid`。本次最先打印的是 Block 1，退出提示却从 `CORE_0` 到 `CORE_7` 依次出现。发射调用返回后，`main` 再调用 `aclrtSynchronizeStream`，返回值为 0。

- **调试库将 `set_ffts_base_addr` 标记为不支持，本次打印仍然完成。** 这项调用发生在子进程调用 Kernel 之前。8 份检查日志均记录了 `unsupported`，对应的 8 个子进程均成功退出。

### 文件位置

```text
lab/hello_world/
├── cpu-build.sh                             配置、构建与运行脚本
├── src/
│   ├── CMakeLists.txt
│   └── hello_world.cpp
└── results/
    ├── cpu-build/                           原始实验记录
    │   ├── configure.log、build.log         配置与构建日志
    │   ├── run.log                          Block 打印与子进程退出记录
    │   ├── build/
    │   │   ├── demo                         Host 可执行文件
    │   │   └── CMakeFiles/demo.dir/
    │   │       ├── hello_world.cpp.o        Host 目标文件
    │   │       └── hello_world.cpp.o.d      调试库头文件的实际路径
    │   ├── cceprint/*.cce                   各 Block 的调试调用记录
    │   └── npuchk/*_npuchk.log              调试库检查结果
    └── cpu-build-extra/                     事后分析结果
        ├── host-gnu.log                     Host 反汇编与进程管理调用
        ├── sections.log                     链接前后的节表
        ├── obj.bin、demo.bin                链接前后提取的 Device ELF
        └── inner-*.log                      Device ELF 的文件头、节表和符号表

$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include/
├── cpu_debug_launch.h                       CPU 调试模式的发射入口
└── kern_fwk.h                               子进程创建、Kernel 调用与退出等待
```

`results/` 仅保存在本地。
