---
experiment_time: 2026-12-21
last_edit_time: 2026-12-24
description: 记录在 WSL2 上以 CPU 和 SIM 模式构建、运行 Ascend C Hello World 的过程，并与云端 NPU 的构建参数、运行日志和二进制产物对比。
conclusion: 三种模式下，8 个逻辑 Block 各打印一次 Hello World，Stream 同步成功。CPU 模式通过子进程调用本机 x86-64 函数；SIM 与 NPU 内嵌的 Device ELF 均为 7152 字节且逐字节一致，Host 侧的注册与发射路径也相互对应。SIM 额外链接了仿真库，仿真模型记录的 2296 条指令均与 Device ELF 中对应位置的机器码相符。
---
# Ascend C Hello World 的 CPU、SIM 与 NPU 构建及执行对比

同一份 Ascend C Hello World 源码可以在 CPU、SIM 和 NPU 三种模式下构建并运行。本次在 WSL2 环境中分别完成 CPU 与 SIM 模式的构建和运行，结合[云端 NPU 实验](npu-build-hello-world-analysis.md)保留的产物，按“构建参数 → 运行现象 → 动态依赖与内嵌 ELF → Host 调用路径 → SIM 指令校验”的顺序，拆解三种模式从编译到执行的实际差异。

## 0. 实验环境与数据来源

| 项目 | CPU、SIM | NPU |
| --- | --- | --- |
| 执行时间与环境 | 2026-12-21，WSL2，Ubuntu 24.04.4 LTS，x86-64 | 2026-11-21，云端，AArch64，实际 NPU 型号未记录 |
| 仓库根目录 | `/mnt/e/github/AI-Kernel-101` | `/mnt/workspace/ai-kernel-101` |
| 工具链 | CANN 9.1.0，毕昇（clang 15.0.5），CMake 3.28.3 | CANN 9.1.0，CMake 3.20.5 |
| 构建脚本 | [cpu-build.sh](../cpu-build.sh)、[sim-build.sh](../sim-build.sh) | [npu-build.sh](../npu-build.sh) |

三种模式共用 [hello_world.cpp](../src/hello_world.cpp) 与 [CMakeLists.txt](../src/CMakeLists.txt)，固定编译目标 `dav-2201` 和发射参数 `hello_world<<<8, 0, stream>>>()`，仅切换 `CMAKE_ASC_RUN_MODE`。两份源码的 Git 对象 ID 如下：

```text
$ git hash-object src/hello_world.cpp src/CMakeLists.txt
2e5818380cfbd6ad2e05e652004f3eeea71b45a2
6b580db8d8c3b9bc507578519ea57e0beb96df6b
```

本地静态分析均在 WSL2 的 `lab/hello_world/` 目录下完成，使用 GNU readelf 2.42、GNU objdump 与 CANN 附带的 `llvm-objdump`（LLVM 15.0.5）。每种模式的原始记录位于 `results/<模式>-build/`，分析产物位于 `results/<模式>-build-extra/`。

## 1. WSL2 上的构建与运行

### 1.1 试跑与脚本调整

在仓库根目录执行两份脚本，两者均先加载 `$HOME/Ascend/cann/set_env.sh`，再将配置、构建和运行输出写入各自记录目录：

```bash
bash lab/hello_world/cpu-build.sh
bash lab/hello_world/sim-build.sh
```

试跑过程中发现了两处影响记录整洁与完整性的问题，随后对脚本做了调整：

- SIM 运行时会在当前工作目录生成 360 个 `.dump` 文件。将 SIM 的执行目录单独切到 `results/sim-build/runtime/`，使仿真转储与构建日志分离。
- 复跑时使用 `--clean-first` 虽然会重新执行编译和链接，但配置阶段会复用旧的 CMake 缓存，导致 `configure.log` 不再打印编译器路径。两份脚本统一改用 `cmake --fresh`（CMake 3.24 及以上）以确保每次配置记录完整。

### 1.2 最终复测

移出试跑目录后重新执行两份脚本。脚本中 `$experiment` 指向 `lab/hello_world/` 的绝对路径，开启 `set -eo pipefail`，并通过 `tee` 将各阶段的标准输出和错误输出合并写入 `configure.log`、`build.log` 和 `run.log`。

CPU 脚本在 `$experiment/results/cpu-build/` 中执行：

```bash
cmake --fresh -S "$experiment/src" -B build \
  -DCMAKE_ASC_RUN_MODE=cpu -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
  2>&1 | tee configure.log

cmake --build build --verbose --parallel 1 2>&1 | tee build.log

./build/demo 2>&1 | tee run.log
```

SIM 脚本在 `$experiment/results/sim-build/` 中执行，配置参数改为 `-DCMAKE_ASC_RUN_MODE=sim`，其余配置和构建命令与 CPU 相同，运行阶段切入 `runtime/` 子目录：

```bash
mkdir -p runtime
(cd runtime && ../build/demo) 2>&1 | tee run.log
```

复测顺序执行两份脚本均返回 0，两份 `configure.log` 都完整记录了毕昇编译器路径。下文 CPU 和 SIM 的所有分析数据均取自本轮复测产物。

## 2. 三种模式的构建与运行日志

既然同一份源码在三种模式下都能跑通，先从构建参数和运行日志入手，定位它们最早在哪个阶段开始分叉。

### 2.1 编译和链接参数

读取三份 `CMakeCache.txt` 中的模式与架构配置，并从 `build.log` 中提取实际调用的 `bisheng` 命令：

```bash
for mode in cpu sim npu; do
  d=results/$mode-build
  grep -E '^CMAKE_ASC_(RUN_MODE|ARCHITECTURES):' "$d/build/CMakeCache.txt"
  grep -nE 'bisheng|Built target' "$d/build.log"
done
```

三份缓存的 `CMAKE_ASC_ARCHITECTURES` 均为 `dav-2201`，`CMAKE_ASC_RUN_MODE` 分别为 `cpu`、`sim`、`npu`。配置阶段，SIM 的 `configure.log` 比 CPU 多出一行仿真器提示：

```text
-- ASC Simulator enabled: $ASCEND_HOME_PATH/tools/simulator/dav_2201/lib
```

三份 `build.log` 都只记录了两次毕昇调用：先用 `-c --asc-aicore-lang` 将 `hello_world.cpp` 编译为 `hello_world.cpp.o`，再将其链接为可执行文件 `demo`（最终均输出 `[100%] Built target demo`）。三者的关键参数差异如下：

| 模式（编译 / 链接行号） | 编译 `hello_world.cpp` | 链接 `demo` |
| --- | --- | --- |
| CPU（第 15 / 18 行） | 带 `--run-mode=cpu`、`-g`、`-D__NPU_ARCH__=2201` 与 `tikicpulib/lib/include` 头文件目录 | 保留 `--run-mode=cpu`，显式链接 `-lascendc_acl_stub -lpem_davinci` 及多个 `-lcpudebug*` |
| SIM（第 15 / 18 行） | 带 `--npu-arch=dav-2201`，未见 `--run-mode=sim` | 加入 `tools/simulator/dav_2201/lib` 搜索路径与 RPATH，显式链接 `-lruntime_camodel -lnpu_drv_camodel` |
| NPU（第 12 / 15 行） | 与 SIM 的编译选项一致 | 仅传目标架构、目标文件与 `-o demo`，未显式列出仿真库 |

查阅本机 CANN 9.1.0 的 `CMakeASCInformation.cmake`（`$ASCEND_HOME_PATH/x86_64-linux/tikcpp/ascendc_kernel_cmake/asc_modules/CMakeASCInformation.cmake` 第 163–260 行）可以印证这一分叉：CMake 模块在 CPU 分支同时接管了编译和链接选项（并将 `dav-2201` 映射到 `Ascend910B1` 路径），而 SIM 分支主要在链接阶段追加仿真库。

也就是说，CPU 模式从编译阶段起就走上了独立路径；SIM 与 NPU 在编译阶段保持一致，分叉出现在链接阶段。

### 2.2 脚本运行结果

从三份 `run.log` 中筛选 Host 接口状态、Kernel 打印、子进程退出以及仿真模型启停记录，对照输出行序：

```bash
for mode in cpu sim npu; do
  log=results/$mode-build/run.log
  nl -ba "$log" | grep -E 'HOST|Hello World|SUCCESS|Model (Start|Stop)'
done
```

三份日志中，从 `aclInit` 到 `aclFinalize` 的 7 步 Host ACL 调用均返回 0，逻辑 Block 0 至 7 也都各打印了一次 `[Block (i/8)]: Hello World!!!`。但输出出现的位置呈现出明显差异：

| 模式 | 发射调用返回提示 | Stream 同步成功提示 | Hello World 正文及 Block 编号顺序 |
| --- | --- | --- | --- |
| CPU | 第 21 行 | 第 22 行 | 第 5–19 行（1、6、3、2、0、4、5、7），中间穿插子进程退出提示 |
| SIM | 第 48 行 | 第 49 行 | 第 51–58 行（0 至 7）；第 49 行同步提示旁已出现 `[AIV Block i/8]` 前缀 |
| NPU | 第 4 行 | 第 5 行 | 第 7–14 行（0 至 7），前缀与正文在同一行 |

（注：[云端 NPU 手动执行](npu-build-hello-world-analysis.md#21-手动执行)时曾先显示 Block 4–7、再显示 0–3，可见打印行序本身并不固定。）

最引人注意的现象有两个：第一，CPU 模式的 8 行 Hello World 全部出现在“发射调用返回”之前，且夹杂着子进程退出信息；第二，SIM 日志额外记录了仿真模型（`PEM MODEL`）的启动与停止。接下来拆解三份程序的动态依赖和内嵌二进制，看它们在产物层面究竟有何不同。

## 3. Host 动态依赖与内嵌的 Device ELF

本节将 Host 目标文件 `hello_world.cpp.o` 和可执行文件 `demo` 称为外层 ELF，将内嵌在 `.aicore_binary` 节中的 Device ELF 称为内层 ELF。

### 3.1 外层 ELF 类型与直接依赖

批量导出 CPU 与 SIM 产物的文件头、动态节、节表和目标文件符号表，与 NPU 同名分析文件对照：

```bash
for mode in cpu sim; do
  d=results/$mode-build
  out=$d-extra
  mkdir -p "$out"
  obj="$d/build/CMakeFiles/demo.dir/hello_world.cpp.o"
  demo="$d/build/demo"
  readelf -h "$obj" "$demo" > "$out/headers.log"
  readelf -Wd "$demo" > "$out/dynamic.log"
  readelf -WS "$obj" "$demo" > "$out/sections.log"
  readelf -WsC "$obj" > "$out/symbols.log"
done
```

三份目标文件均为可重定位文件（`REL`），三个 `demo` 均为位置无关可执行文件（PIE）；CPU 与 SIM 为 x86-64，NPU 为 AArch64。三份 `dynamic.log` 中与运行模式相关的直接共享库依赖（`NEEDED`）对照如下：

| 直接依赖 | CPU | SIM | NPU |
| --- | --- | --- | --- |
| `libruntime.so` | 有 | 有 | 有 |
| `libascendcl.so` | 无 | 有 | 有 |
| `libcpudebug_acl_stub.so`、`libcpudebug.so`、`libpem_davinci.so` | 有 | 无 | 无 |
| `libruntime_camodel.so`、`libnpu_drv_camodel.so` | 无 | 有 | 无 |

依赖列表与第 2.1 节的链接参数一一对应：CPU 模式未直接依赖 `libascendcl.so`，转而链接 CPU 调试桩库（`run.log` 首行出现的 `[ascendc_acl_stub.cpp][check_interface:325]` 正来自该桩库）；SIM 模式在 NPU 相同依赖的基础上多出 `libruntime_camodel.so` 与 `libnpu_drv_camodel.so`。

### 3.2 内嵌二进制的提取和比较

检索三份节表中的 `.aicore_binary`，确认内嵌 Device ELF 在链接前后的文件偏移与大小：

```bash
grep -H '\.aicore_binary' results/{cpu,sim,npu}-build-extra/sections.log
```

出乎意料的是，不仅 SIM 和 NPU，连 CPU 模式的目标文件和可执行文件都包含 `.aicore_binary` 节（NPU 产物中 Host 对该节的指针、长度与重定位（relocation）分析见 [NPU 报告第 5–6 节](npu-build-hello-world-analysis.md#5-目标文件中的-device-elf-与-host-引用)）：

| 模式 | `.o` 中的偏移 | `demo` 中的偏移 | 节大小（十六进制） | 字节数 |
| --- | ---: | ---: | ---: | ---: |
| CPU | `0x4c8` | `0x31180` | `0x1f578` | 128376 |
| SIM | `0x660` | `0x3a888` | `0x1bf0` | 7152 |
| NPU | `0x700` | `0x32f00` | `0x1bf0` | 7152 |

按节表偏移和长度提取 CPU 与 SIM 链接前后的 `.aicore_binary`（存为 `obj.bin` 和 `demo.bin`），与 [NPU 已有切片](npu-build-hello-world-analysis.md#71-比较链接前后的字节)一起做逐字节比较并计算 SHA-256 摘要，同时导出内层 ELF 的文件头、节表和符号表：

```bash
set -eo pipefail
for mode in cpu sim; do
  d=results/$mode-build
  out=$d-extra
  for part in obj demo; do
    file="$d/build/demo"
    [ "$part" = obj ] && file="$d/build/CMakeFiles/demo.dir/hello_world.cpp.o"
    read -r off size < <(readelf -WS "$file" | awk '/] \.aicore_binary / {print $(NF-6),$(NF-5)}')
    dd if="$file" of="$out/$part.bin" iflag=skip_bytes,count_bytes \
      skip=$((16#$off)) count=$((16#$size)) status=none
  done
  cmp "$out/obj.bin" "$out/demo.bin"
  readelf -h "$out/obj.bin" > "$out/inner-header.log"
  readelf -WS "$out/obj.bin" > "$out/inner-sections.log"
  readelf -WsC "$out/obj.bin" > "$out/inner-symbols.log"
done
cmp results/{sim,npu}-build-extra/obj.bin
sha256sum results/{cpu,sim,npu}-build-extra/{obj,demo}.bin | tee results/sim-build-extra/compare-three.log
```

校验结果明确：

- 三种模式各自的 `obj.bin` 与 `demo.bin` 均逐字节一致，说明链接阶段只是搬移 `.aicore_binary`，并未改写其内容。
- SIM 与 NPU 的 Device ELF 均为 7152 字节，`cmp` 返回 0，跨架构（x86-64 vs AArch64）编译出的内嵌 Device 二进制完全相同：

```text
CPU       dbfef06b7f37472f4b5b5c51cae846caaed71ac9e07de6d29fab2179be7a6699
SIM、NPU  e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559
```

### 3.3 Device ELF 的代码节与 Kernel 符号

查看三份内层 ELF 的架构标识、代码节 `.text` 与 `hello_world()` 符号信息：

```bash
grep -EH 'Machine:|\] \.text |FUNC.*hello_world\(\)' results/{cpu,sim,npu}-build-extra/inner-*.log
```

三份内层文件都是小端 `EXEC`，`Machine` 字段均为 `<unknown>: 0x1029`，`hello_world()` 均位于 `.text + 0` 且长度等于整个 `.text` 节：

| 模式 | `.text` 文件偏移 | `.text` 长度 | `hello_world()` 大小 |
| --- | ---: | ---: | ---: |
| CPU | `0xe8` | `0x884` | 2180 字节 |
| SIM、NPU | `0xe8` | `0x870` | 2160 字节 |

CPU 与 SIM 的内层 ELF 体积相差 121224 字节，但代码节 `.text` 仅差 20 字节。查看 `results/cpu-build-extra/inner-sections.log` 可见，CPU 内层 ELF 多出了 `.debug_info`、`.debug_line`、`.rela.debug_str_offsets` 等调试节，与 CPU 编译命令自动附加的 `-g` 选项相呼应。

至此可以看到：连 CPU 产物里都嵌着完整的 Device ELF，而 SIM 与 NPU 的 Device ELF 更是逐字节一致。因此，仅看二进制中携带了什么映像，还不足以确认运行期实际执行了哪份代码，必须反汇编 Host 侧的 Kernel 发射路径。

## 4. Host 发射 Kernel 的调用路径

先统一导出后续分析所需的反汇编日志：三份 `demo` 用 `llvm-objdump` 存为 `host-disasm.log`；SIM 与 NPU 的 `.o` 带重定位信息存为 `object-disasm.log`；CPU 的 `demo` 另用 GNU `objdump` 存为 `host-gnu.log` 以便直接查看符号与 PLT 注释。

```bash
source "$HOME/Ascend/cann/set_env.sh"
for mode in cpu sim npu; do
  d=results/$mode-build
  out=$d-extra
  llvm-objdump -dC --no-show-raw-insn "$d/build/demo" > "$out/host-disasm.log"
done
for mode in sim npu; do
  d=results/$mode-build
  out=$d-extra
  llvm-objdump -drC --no-show-raw-insn "$d/build/CMakeFiles/demo.dir/hello_world.cpp.o" > "$out/object-disasm.log"
done
objdump -dC --no-show-raw-insn results/cpu-build/build/demo > results/cpu-build-extra/host-gnu.log
```

### 4.1 CPU 模式的本机函数调用

从 `host-gnu.log` 中定位 `main` 发射 `hello_world<<<8, 0, stream>>>()` 的指令，并检查传入的 `hello_world()` 函数体：

```bash
host=results/cpu-build-extra/host-gnu.log
sed -n '/<main>:/,/^$/p' "$host" | grep -F -A3 '<hello_world()>'
sed -n '/<hello_world()>:/,/^$/p' "$host" | grep -E '>:|call|jmp'
```

```text
27092: lea  -0x119(%rip),%rdi   # 26f80 <hello_world()>
27099: mov  %rbx,%rsi
2709c: mov  $0x8,%edx
270a1: call 27d90 <void AscendC::RunKernelFunctionOnCpu<void (*)()>(void (*)(), char const*, unsigned int)>

0000000000026f80 <hello_world()>:
26fb9: call 317e0 <get_block_num()@plt>
26fd3: jmp  31770 <printf@plt>
```

按 [x86-64 函数传参约定](../../compile_link_load/report/appendix_x86_64_asm.md#6-hello-world-的函数传参与间接调用)，`main` 将本机 x86-64 函数 `hello_world()` 的地址（`0x26f80`）作为第一个参数、Block 数 `8` 作为第三个参数，传给 `AscendC::RunKernelFunctionOnCpu`。而 `0x26f80` 处的 `hello_world()` 本身就是一个普通本机函数，内部调用 `get_block_num()@plt` 并尾跳转到 `printf@plt`——与第 3.3 节内嵌 Device ELF 里的同名 Kernel 符号属于两份不同的代码。

接着在 `RunKernelFunctionOnCpu` 中追踪第一个参数 `%rdi` 的去向以及进程管理调用：

```bash
sed -n '/^0.*<void AscendC::RunKernelFunctionOnCpu.*>:/,/^$/p' "$host" |
  grep -E '>:|mov +%rdi,|call'
```

关键指令摘录如下：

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

函数入口先把传入的 `hello_world()` 地址存到 `-0xe0(%rbp)`，后续又通过 `call *-0xe0(%rbp)` 间接调用，同时内部出现了 `fork` 和 `waitpid`。顺着编译依赖文件 `hello_world.cpp.o.d`（第 4、302 行），可以在 `tikicpulib/lib/include/` 下找到本次编译包含的 `cpu_debug_launch.h`（第 26 行调用）和 `kern_fwk.h`（第 78 行定义），对照源码即可看清父子进程的分支逻辑：

```bash
inc="$HOME/Ascend/cann-9.1.0/tools/tikicpulib/lib/include"
grep -nE '/(cpu_debug_launch|kern_fwk)\.h' results/cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o.d
nl -ba "$inc/kern_fwk.h" | sed -n '106,174p'
```

核心逻辑摘录如下：

```cpp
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
...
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

整个链路完全闭合：父进程根据 `get_process_num()` 循环 `fork()`，子进程在 `pid == 0` 分支内执行 `AscendCBlockBegin` → `set_ffts_base_addr` → 本机 `hello_world()` → `AscendCBlockEnd` 后退出；父进程随后循环 `waitpid` 等待所有子进程结束并打印退出成功提示。

回到 `results/cpu-build/run.log` 核对，日志正好记录了 8 个子进程（PID 121–128）的退出提示，最后一个子进程在第 20 行退出完毕后，第 21 行才打印 Host 的发射调用返回提示：

```text
11:[SUCCESS][CORE_0][pid 121] exit success!
...
19:[Block (7/8)]: Hello World!!!
20:[SUCCESS][CORE_7][pid 128] exit success!
21:[HOST] Kernel launch call returned; waiting for Stream completion.
22:[HOST][OK] aclrtSynchronizeStream: ret=0
```

这也直接解释了第 2.2 节的观察：CPU 模式下，发射函数本身通过 `waitpid` 同步等待全部子进程执行完毕，因此 8 行 Hello World 全部出现在发射调用返回之前。

### 4.2 CPU 模式的二进制引用与调试日志

既然 CPU 模式实际执行的是本机 `hello_world()`，产物中那份 128376 字节的 `.aicore_binary` 是否仍在代码里有引用？参考 [NPU 报告第 5.2 节](npu-build-hello-world-analysis.md#52-目标文件中的符号位置)定位的 `fatbinData` 符号，在 CPU 的符号表和反汇编中追踪其去向：

```bash
grep 'fatbinData' results/cpu-build-extra/symbols.log
grep -A3 '<fatbinDataPtr>' "$host"
awk '/^[[:xdigit:]]+ <.*>:/ {fn=$0} /<fatbinDataPtr>/ {print fn}' "$host"
sed -n '/<BishengDevBinaryEagerRegister>:/,/^$/p' "$host" | grep -w call
grep -B1 'jmp .*<__cce_rtLinkedDevBinaryEagerLoad>' "$host"
```

```text
2: 0000000000000000 0 NOTYPE LOCAL DEFAULT 3 fatbinData
4: 0000000000000008 8 OBJECT LOCAL DEFAULT 4 fatbinDataPtr
5: 0000000000000010 8 OBJECT LOCAL DEFAULT 4 fatbinDataLength

00000000000272f0 <cceModuleCtor>:
272f0: jmp  26ef0 <__cce_rtLinkedDevBinaryEagerLoad>

0000000000026ef0 <__cce_rtLinkedDevBinaryEagerLoad>:
26f13: mov  0xd246(%rip),%rdi   # 34160 <fatbinDataPtr>
26f1a: mov  0xd247(%rip),%rsi   # 34168 <fatbinDataLength>
26f21: lea  0x2cb30(%rip),%rdx  # 53a58 <binHandle>
26f28: call 26e70 <BishengDevBinaryEagerRegister>

0000000000026e70 <BishengDevBinaryEagerRegister>:
26e96: call 31750 <memset@plt>
26ed7: call 31760 <aclrtBinaryLoadFromData@plt>
```

可见 CPU 产物在静态代码层面仍保留了完整的 Fatbin 装载路径：`cceModuleCtor` → `__cce_rtLinkedDevBinaryEagerLoad` → `BishengDevBinaryEagerRegister` → `aclrtBinaryLoadFromData@plt`。

此外，`kern_fwk.h` 第 139 行在调用 `kernelFunc` 之前执行了 `set_ffts_base_addr`。查看 `results/cpu-build/` 运行目录，CPU 调试库额外生成了 `cceprint/` 和 `npuchk/` 两个日志目录，检索该调用对应的记录：

```bash
grep -nH 'set_ffts_base_addr' results/cpu-build/{npuchk,cceprint}/* | head -n 4
grep -nH 'unsupported' results/cpu-build/npuchk/*.log | cut -d: -f2- | sort | uniq -c
grep -l 'set_ffts_base_addr' results/cpu-build/cceprint/*.cce | wc -l
```

```text
results/cpu-build/npuchk/_Z11hello_worldv_0_0_vec_npuchk.log:2:### set_ffts_base_addr((uint64_t)124139092285088);
results/cpu-build/npuchk/_Z11hello_worldv_0_0_vec_npuchk.log:4:[set_ffts_base_addr] unsupported
...
      8 4:[set_ffts_base_addr] unsupported
8
```

8 份 `.cce` 文件都记录了该调用，8 份 `npuchk` 日志的第 4 行均报告 `[set_ffts_base_addr] unsupported`。即便 Hello World 最终打印正常，CPU 调试库对发射前准备操作的支持仍存在边界。

<a id="43-sim-与-npu-的内核发射及注册调用"></a>

### 4.3 SIM 与 NPU 的 Device 二进制注册和 Kernel 发射

转向 SIM 和 NPU 的 `object-disasm.log`（目标文件反汇编，保留符号重定位信息），检查 `main` 发射 Kernel 以及 `__cce_rtKernelEagerLaunch` 内部的调用关系：

```bash
for mode in sim npu; do
  echo "=== $mode ==="
  f=results/$mode-build-extra/object-disasm.log
  sed -n '/<main>:/,/^$/p' "$f" | grep -B1 -A13 -w hello_world
  sed -n '/<__cce_rtKernelEagerLaunch>:/,/^$/p' "$f" |
    grep -B1 -E 'R_X86_64_PLT32|R_AARCH64_CALL26'
done
```

关键指令与重定位记录摘录如下（左列为目标文件 `.text` 节内偏移）：

```text
=== sim ===
# main 中准备参数并发射
3f5: leaq (%rip), %rdi # 0x3fc
     00000000000003f8: R_X86_64_PC32 hello_world-0x4
400: movl $8, %esi
40d: callq 0x412
     000000000000040e: R_X86_64_PLT32 __cce_rtKernelEagerLaunch-0x4

# __cce_rtKernelEagerLaunch 内部调用
216: callq 0x21b
     0000000000000217: R_X86_64_PLT32 AscendGetFuncFromBinary-0x4
277: callq 0x27c
     0000000000000278: R_X86_64_PLT32 AscendLaunchKernelWithHostArgs-0x4

=== npu ===
# main 中准备参数并发射
434: adrp x0, 0x0
     0000000000000434: R_AARCH64_ADR_PREL_PG_HI21 hello_world
438: add x0, x0, #0
     0000000000000438: R_AARCH64_ADD_ABS_LO12_NC hello_world
448: mov w1, #8
454: bl 0x454
     0000000000000454: R_AARCH64_CALL26 __cce_rtKernelEagerLaunch

# __cce_rtKernelEagerLaunch 内部调用
24c: bl 0x24c
     000000000000024c: R_AARCH64_CALL26 AscendGetFuncFromBinary
2b8: bl 0x2b8
     00000000000002b8: R_AARCH64_CALL26 AscendLaunchKernelWithHostArgs
```

除了指令集和寄存器约定不同（x86-64 使用 `%rdi`/`%esi`，AArch64 使用 `x0`/`w1`），SIM 与 NPU 的发射路径完全一致：`main` 将外层 `hello_world` 地址与 Block 数 `8` 传给 `__cce_rtKernelEagerLaunch`，后者依次引用 `AscendGetFuncFromBinary` 和 `AscendLaunchKernelWithHostArgs`。

接着在同一份反汇编中核对 Device 二进制的注册路径，按 `aclrtBinaryLoadFromData`、`BishengDevBinaryEagerRegister` 和 `__cce_rtLinkedDevBinaryEagerRegister` 逐层向上查找调用者：

```bash
for mode in sim npu; do
  echo "=== $mode ==="
  awk '
    /^[[:xdigit:]]+ <.*>:/ {fn=$0}
    /R_/ && /(aclrtBinaryLoadFromData|BishengDevBinaryEagerRegister|__cce_rtLinkedDevBinaryEagerRegister)/ {
      print fn; print "  " $0
    }
  ' "results/$mode-build-extra/object-disasm.log"
done
```

```text
=== sim ===
0000000000000000 <BishengDevBinaryEagerRegister>:
  0000000000000068: R_X86_64_PLT32 aclrtBinaryLoadFromData-0x4
0000000000000140 <__cce_rtLinkedDevBinaryEagerRegister>:
  000000000000017d: R_X86_64_PLT32 BishengDevBinaryEagerRegister-0x4
0000000000000610 <cceModuleCtor>:
  0000000000000618: R_X86_64_PLT32 __cce_rtLinkedDevBinaryEagerRegister-0x4

=== npu ===
0000000000000000 <BishengDevBinaryEagerRegister>:
  0000000000000078: R_AARCH64_CALL26 aclrtBinaryLoadFromData
0000000000000140 <__cce_rtLinkedDevBinaryEagerRegister>:
  0000000000000184: R_AARCH64_CALL26 BishengDevBinaryEagerRegister
0000000000000668 <cceModuleCtor>:
  0000000000000670: R_AARCH64_JUMP26 __cce_rtLinkedDevBinaryEagerRegister
```

两条注册链也完全对称：SIM 和 NPU 均由 `cceModuleCtor` → `__cce_rtLinkedDevBinaryEagerRegister` → `BishengDevBinaryEagerRegister` → `aclrtBinaryLoadFromData` 负责把内嵌 Device ELF 交给运行时（runtime），而 CPU 模式下 `cceModuleCtor` 的跳转目标是 `__cce_rtLinkedDevBinaryEagerLoad`。

综合第 3、4 节，SIM 与 NPU 不仅内嵌了逐字节相同的 Device ELF，Host 侧的注册和发射路径也一一对应，差异收敛在链接阶段引入的 `camodel` 仿真库。为了进一步确认 SIM 仿真器在运行时实际执行的正是这份内嵌代码，下一节将仿真指令日志与 Device ELF 中的机器码逐条核对。

## 5. SIM 任务记录与指令比对

### 5.1 仿真任务与指令文件

先查看 SIM 的 `run.log` 与 `runtime/` 目录中的任务记录，确认仿真器的执行规模与日志格式：

```bash
sim=results/sim-build
rt="$sim/runtime"
grep -nE 'MODEL|Model|tick' "$sim/run.log"
ls -1 "$rt"/*.toml
find "$rt" -maxdepth 1 -name '*.dump' -printf '%f\n' | cut -d. -f3- | sort | uniq -c
```

```text
35:>>>> " PEM MODEL "
36:>>>> Total no. of 1 chip(s) Model Init Success!
39:[INFO] Model Start Time: 2026-12-21 17:01:57
59:[INFO] Model Stop Time: 2026-12-21 17:02:02
60:Model RUN TIME: 5231.31 ms
61:[INFO] Total tick: 12508
62:[INFO] Model stopped successfully.

profile_aic_log0.toml  profile_aiv_log0.toml  profile_dmu_log0.toml
profile_network_log0.toml  profile_stream_log0.toml  profile_subtask_log0.toml
profile_task_log0.toml

     72 ccu_log.dump
     72 dcache_log.dump
     72 ifu.icache_log.dump
     72 instr_log.dump
     72 instr_popped_log.dump
```

`runtime/` 中共有 7 份 `profile_*.toml` 和 5 类共 360 份 `.dump` 文件（每类 72 份，按 `coreN.{cubecore,veccore}M` 命名）。检查 `profile_subtask_log0.toml`、`profile_aiv_log0.toml`，并筛出非空的指令日志 `*.instr_log.dump`：

```bash
grep -E '\[network|type =|block_dim' "$rt/profile_subtask_log0.toml"
grep 'block_id' "$rt/profile_aiv_log0.toml" | awk '{print $3}' | paste -sd, -
find "$rt" -maxdepth 1 -name '*.instr_log.dump' -size +0c -printf '%f\n' | sort
head -n 2 "$rt/core0.veccore0.instr_log.dump"
```

```text
[network.stream2.task0.subtask0.thread0]
type = "AIV"
block_dim = 8
0,1,2,3,4,5,6,7

core0.veccore0.instr_log.dump
core0.veccore1.instr_log.dump
core1.veccore0.instr_log.dump
core1.veccore1.instr_log.dump
core2.veccore0.instr_log.dump
core2.veccore1.instr_log.dump
core3.veccore0.instr_log.dump
core3.veccore1.instr_log.dump

[info] [00000824] (PC: 0x1154a000) SCALAR : (Binary: 0x073a7fc0) MOV_XD_IMM XD:X29=0x7fc0, IMM:0x7fc0,
[info] [00000825] (PC: 0x1154a004) SCALAR : (Binary: 0x077b0010) MOVK XD:X29=0x107fc0, IMM:0x10, UIMM:0x1,
```

仿真记录与运行日志完全吻合：这是一个 `type = "AIV"`、`block_dim = 8`、`block_id` 为 0–7 的子任务；72 份 `*.instr_log.dump` 中恰好有 8 份非空，分布在 `core0` 至 `core3` 的 `veccore0` 和 `veccore1`。日志每行同时给出了程序计数器（`PC`）、32 位机器码（`Binary`）和指令名，具备与 Device ELF 直接比对的条件。

### 5.2 指令地址与内层代码的对应关系

进一步检查 8 份非空日志的首条 PC 和样本末尾的 PC 顺序，并与 SIM 内层 ELF（`obj.bin`）`.text` 起点 `0xe8` 处的前 16 字节（小端 32 位字）对照：

```bash
for file in "$rt"/*.instr_log.dump; do
  [ -s "$file" ] && head -n 1 "$file"
done | grep -oE 'PC: 0x[[:xdigit:]]+' | sort | uniq -c
tail -n 6 "$rt/core0.veccore0.instr_log.dump" | grep -oE 'PC: 0x[[:xdigit:]]+'
od -Ax -tx4 -j $((0xe8)) -N 16 results/sim-build-extra/obj.bin
```

```text
      8 PC: 0x1154a000

PC: 0x1154a864
PC: 0x1154a860
PC: 0x1154a86c
PC: 0x1154a850
PC: 0x1154a858
PC: 0x1154a868

0000e8 073a7fc0 077b0010 029e3880 003bd781
0000f8
```

这里有两个关键信息：

1. 8 份日志都从 `PC: 0x1154a000` 起步，而 `obj.bin` 在 `.text` 起点 `0xe8` 处的前两个 32 位字 `0x073a7fc0`、`0x077b0010` 正好与前两条指令（`0x1154a000`、`0x1154a004`）的 `Binary` 完全一致。
2. 样本末尾 `0x1154a86c` 出现在 `0x1154a850` 之前，说明日志行并非按地址严格递增，比对时必须按每行自身的 PC 单独换算偏移。

按 `0x1154a000` 对应 `.text + 0` 建立映射（即 `文件偏移 = 0xe8 + (PC - 0x1154a000)`），用 Python 脚本对全部 8 份非空指令日志做逐条校验（完整输出保存在 `results/sim-build-extra/trace-check.log`）：

```bash
python3 - <<'PY' | tee results/sim-build-extra/trace-check.log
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

8 份非空日志各有 287 条指令，共 `8 × 287 = 2296` 条，按上述映射 100% 匹配 `.text` 中对应位置的机器码。整个 `.text` 节共有 `0x870 / 4 = 540` 个 4 字节指令槽位，本次执行覆盖了其中 287 个不同位置，直接证实 SIM 仿真器运行的就是内嵌在 `.aicore_binary` 中的 Device 指令。

## 6. 实验结论与文件位置

本次基于 2026-12-21 WSL2 上的 CPU、SIM 复测结果和 2026-11-21 云端 NPU 历史记录，在 `dav-2201` 目标架构与 8 个逻辑 Block 条件下完成三模式对照。

### 实验结论

- **运行结果**：三种模式下，Host 7 步 ACL 调用和 `aclrtSynchronizeStream` 均返回 0，逻辑 Block 0 至 7 各打印一次 Hello World。CPU 模式的 8 行打印全部出现在发射调用返回之前，SIM 与 NPU 的正文均出现在 Stream 同步成功之后。
- **CPU 模式**：从编译阶段起通过 `--run-mode=cpu` 进入独立路径。`main` 将本机 x86-64 函数 `hello_world()` 传给 `RunKernelFunctionOnCpu`，由其 `fork()` 出的 8 个子进程调用并由父进程 `waitpid` 同步回收。产物同时保留了 128376 字节的 Device ELF 与静态装载路径；8 份 `npuchk` 日志均报告发射前的 `set_ffts_base_addr` 不受支持。
- **SIM 与 NPU 模式**：尽管 Host 架构分别为 x86-64 与 AArch64，两者内嵌的 Device ELF 均为 7152 字节且逐字节一致，Host 侧的注册链（`cceModuleCtor` → `__cce_rtLinkedDevBinaryEagerRegister` → `BishengDevBinaryEagerRegister` → `aclrtBinaryLoadFromData`）与发射链（`__cce_rtKernelEagerLaunch` → `AscendGetFuncFromBinary` / `AscendLaunchKernelWithHostArgs`）也一一对应。两者的主要分叉在链接阶段：SIM 额外链接了 `libruntime_camodel.so` 与 `libnpu_drv_camodel.so`。
- **SIM 指令校验**：仿真器记录了一个包含 8 个逻辑 Block 的 AIV 子任务。8 份非空指令日志共 2296 条记录均与 Device ELF `.text` 对应位置的机器码一致，覆盖 540 个指令槽位中的 287 个。

### 未验证事项

- **动态调用时序与 CPU 桩库行为**：第 4 节的调用关系基于静态反汇编与重定位，未跟踪运行期间的函数调用时刻与动态符号绑定，也未核对 CPU 桩库在运行期如何处理内嵌的 Device ELF；后续可从 `cceModuleCtor` 与 `aclrtBinaryLoadFromData` 的运行期调用入手验证。
- **调度细节、真机轨迹与性能**：终端日志行序不能还原 Block 的调度顺序与物理核分配，本次也未建立 `block_id` 与 8 份 `instr_log.dump` 的对应关系；云端未采集 NPU 指令轨迹，无法逐条比对 SIM 与真机的指令执行序列。本次只做功能与产物对照，SIM 日志中的 `Model RUN TIME`（5231.31 ms）和 `Total tick`（12508）不能用于推算真机耗时。
- **调试节体积对照**：未单独开关 `-g` 量化它对 CPU 内嵌 Device ELF 体积（128376 字节 vs 7152 字节）的具体贡献。

### 文件位置

以下原始记录与分析文件均保存在本地 `lab/hello_world/results/` 中：

```text
lab/hello_world/results/
├── cpu-build/                         本地 CPU 脚本及调试库产物
│   ├── build/、configure.log、build.log、run.log
│   ├── build/CMakeFiles/demo.dir/hello_world.cpp.o.d
│   └── cceprint/、npuchk/、stub_reg.log
├── sim-build/                         本地 SIM 脚本及仿真器产物
│   ├── build/、configure.log、build.log、run.log
│   └── runtime/                       profile_*.toml、*.dump
├── npu-build/                         云端原始记录（自 npu-build.tar.gz 整理）
│   └── build/、configure.log、build.log、run.log
├── cpu-build-extra/                   CPU 静态分析产物
│   ├── headers.log、dynamic.log、sections.log、symbols.log
│   ├── obj.bin、demo.bin、inner-*.log
│   └── host-disasm.log、host-gnu.log
├── sim-build-extra/                   SIM 静态分析与比对产物
│   ├── headers.log、dynamic.log、sections.log、symbols.log
│   ├── obj.bin、demo.bin、inner-*.log
│   ├── host-disasm.log、object-disasm.log
│   └── compare-three.log、trace-check.log
└── npu-build-extra/                   NPU 静态分析产物
    ├── headers.log、dynamic.log、sections.log、symbols.log
    ├── obj.bin、demo.bin、inner-*.log、compare.log
    └── host-disasm.log、object-disasm.log
```

本地 CANN 9.1.0 头文件 `cpu_debug_launch.h` 与 `kern_fwk.h` 位于 `$ASCEND_HOME_PATH/tools/tikicpulib/lib/include/`。复跑脚本会覆写同名目录，若需保留本轮数据，需将 `*-build/` 与 `*-build-extra/` 成对归档；更换构建产物复核时，地址、节偏移和起始 PC 以对应轮次记录为准。
