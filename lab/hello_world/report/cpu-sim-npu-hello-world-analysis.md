---
experiment_time: 2026-12-21
last_edit_time: 2026-12-23
description: 记录在 WSL2 上以 CPU 和 SIM 模式构建、运行 Ascend C Hello World 的过程，与云端 NPU 的构建命令、运行日志和二进制产物对比。
conclusion: 三种模式下，8 个逻辑 Block 各打印一次 Hello World，Stream 同步成功。CPU 模式由子进程调用本机 x86-64 函数。SIM 与 NPU 的内嵌 Device ELF 均为 7152 字节，内容逐字节一致。SIM 额外链接了仿真库，模型记录的 2296 条指令均与内嵌代码对应位置的机器码相符。
---
# Ascend C Hello World 的 CPU、SIM 与 NPU 构建及执行对比

本次在同一台 WSL2 主机上分别以 CPU 和 SIM 模式构建并运行 Hello World。对照[云端 NPU 实验](npu-build-hello-world-analysis.md)保留的产物，核对三种模式的编译与链接参数、Host 发射调用和内嵌设备程序，并将 SIM 指令日志与提取出的设备代码逐条比对。

## 0. 实验环境与数据来源

| 项目        | CPU、SIM                                                         | NPU                                |
| --------- | --------------------------------------------------------------- | ---------------------------------- |
| 执行时间与地点   | 2026-12-21，WSL2，Ubuntu 24.04.4 LTS，x86_64                       | 2026-11-21，云端，AArch64，实际 NPU 型号未记录 |
| 构建时的仓库根目录 | `/mnt/e/github/AI-Kernel-101`                                   | `/mnt/workspace/ai-kernel-101`     |
| 工具链       | CANN 9.1.0，毕昇显示 clang 15.0.5，CMake 3.28.3                       | 日志路径显示 CANN 9.1.0、CMake 3.20.5     |
| 构建脚本      | [cpu-build.sh](../cpu-build.sh)、[sim-build.sh](../sim-build.sh) | [npu-build.sh](../npu-build.sh)    |

CPU 和 SIM 使用同一份 [hello_world.cpp](../src/hello_world.cpp) 和 [CMakeLists.txt](../src/CMakeLists.txt)，固定编译目标 `dav-2201` 和发射参数 `hello_world<<<8, 0, stream>>>()`，切换 `CMAKE_ASC_RUN_MODE`。整理时在本地 `lab/hello_world/` 下核对了两个文件的 Git 对象 ID。

```text
$ git hash-object src/hello_world.cpp src/CMakeLists.txt
2e5818380cfbd6ad2e05e652004f3eeea71b45a2
6b580db8d8c3b9bc507578519ea57e0beb96df6b
```

## 1. WSL2 上的构建与运行

### 1.1 试跑与脚本调整

在本地仓库根目录分别执行两份脚本。两者均加载 `$HOME/Ascend/cann/set_env.sh`，将配置、构建和运行日志写入各自的记录目录。

```bash
bash lab/hello_world/cpu-build.sh
bash lab/hello_world/sim-build.sh
```

- 首次试跑时，SIM 在程序工作目录生成 360 个 `.dump` 文件。随后将 SIM 的运行目录改为 `results/sim-build/runtime/`，使这些文件与构建日志分开存放。
- 复跑时，`--clean-first` 使编译和链接命令重新出现在 `build.log` 中。配置阶段复用缓存，`configure.log` 未再列出编译器路径。为保留完整的配置记录，两份脚本改用 `cmake --fresh`（CMake 3.24 及以上）。

### 1.2 最终复测

移出试跑目录后重新执行脚本。以下摘录最终版本中的配置、构建和运行命令。`$experiment` 为 `lab/hello_world/` 的绝对路径。CPU 在 `$experiment/results/cpu-build/` 中执行。

```bash
cmake --fresh -S "$experiment/src" -B build \
  -DCMAKE_ASC_RUN_MODE=cpu -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
  2>&1 | tee configure.log

cmake --build build --verbose --parallel 1 2>&1 | tee build.log

./build/demo 2>&1 | tee run.log
```

SIM 在 `$experiment/results/sim-build/` 中执行。配置时指定 `-DCMAKE_ASC_RUN_MODE=sim`，其余配置参数和构建命令与 CPU 相同。运行命令如下。

```bash
# SIM 脚本在 results/sim-build/ 中执行
mkdir -p runtime
(cd runtime && ../build/demo) 2>&1 | tee run.log
```

复测时外层 Bash 顺序调用两份脚本。以下摘录执行部分，省略移出试跑目录和语法检查的命令。

```bash
set -eo pipefail
for mode in cpu sim; do
  bash "lab/hello_world/$mode-build.sh" | tail -12
done
```

终端只显示每份脚本输出的末 12 行。脚本内的 `tee` 将各阶段的标准输出和错误输出合并保存到 `configure.log`、`build.log` 和 `run.log`。两份配置日志均记录了毕昇路径。外层 Bash 和两份脚本均启用 `pipefail`，命令组退出码为 0，未单独保存 `demo` 的 `${PIPESTATUS[0]}`。下文 CPU 和 SIM 数据均取自最终复测。

## 2. 三种模式的构建与运行日志

三种模式使用同一份源码且都能跑通，先从构建参数和运行日志入手，定位它们最早在哪个阶段开始分叉。

### 2.1 编译和链接参数

以下检查均在本地 `lab/hello_world/` 下执行。每种模式的原始文件位于 `results/<模式>-build/`，手工分析结果位于 `results/<模式>-build-extra/`。下面的脚本批量读取三份 `CMakeCache.txt` 中的模式与架构配置，并从 `build.log` 中提取实际执行的 `bisheng` 编译、链接命令，对照三种模式的参数差异。

```bash
for mode in cpu sim npu; do
  d=results/$mode-build
  grep -E '^CMAKE_ASC_(RUN_MODE|ARCHITECTURES):' "$d/build/CMakeCache.txt"
  grep -nE 'bisheng|Built target' "$d/build.log"
done
```

三份缓存的 `CMAKE_ASC_ARCHITECTURES` 都是 `dav-2201`，`CMAKE_ASC_RUN_MODE` 分别为 `cpu`、`sim`、`npu`。SIM 的 `configure.log` 比 CPU 多了下面一行，路径前缀用 `$ASCEND_HOME_PATH` 代写。

```text
-- ASC Simulator enabled: $ASCEND_HOME_PATH/tools/simulator/dav_2201/lib
```

三份 `build.log` 都记录了两次毕昇调用。编译命令使用 `-c --asc-aicore-lang` 生成 `build/CMakeFiles/demo.dir/hello_world.cpp.o`，链接命令将该文件链接成 `build/demo`。下表摘录各模式的主要差异，省略公共参数、依赖文件名和部分路径。

| 模式与编译、链接行号 | 编译 `.cpp` | 链接 `demo` |
| --- | --- | --- |
| CPU 第 15、18 行 | 有 `--run-mode=cpu`、`-g`、`-D__NPU_ARCH__=2201` 和 `tikicpulib/lib/include` | 仍有 `--run-mode=cpu`，另有 `-lascendc_acl_stub -lpem_davinci` 和多个 `-lcpudebug*` |
| SIM 第 15、18 行 | 有 `--npu-arch=dav-2201`，未见 `--run-mode=sim` | 加入 `tools/simulator/dav_2201/lib` 的搜索路径和 RPATH，显式链接 `-lruntime_camodel -lnpu_drv_camodel` |
| NPU 第 12、15 行 | 与 SIM 可见的编译选项一致 | 毕昇命令只有目标架构、目标文件和 `-o demo`，未显式列出仿真库 |

CPU、SIM 的 `build.log` 第 20 行和 NPU 的第 17 行均记录了 `[100%] Built target demo`。

本机 CANN 9.1.0 的 `$ASCEND_HOME_PATH/x86_64-linux/tikcpp/ascendc_kernel_cmake/asc_modules/CMakeASCInformation.cmake` 第 163–260 行中，CPU 分支同时设置编译和链接选项，SIM 分支在链接阶段加入仿真库。CPU 链接路径中的 `Ascend910B1` 是该模块对 `dav-2201` 的映射。该路径不能用于确认云端 NPU 型号。

从构建命令看，CPU 模式在编译和链接两步都进入了独立分支；SIM 与 NPU 的编译选项一致，可见差异集中在 SIM 链接阶段引入了仿真库。

### 2.2 脚本运行结果

对照完构建参数后，再检查三份 `run.log` 的运行表现。下面的脚本带行号筛选 Host 接口提示、内核打印、子进程退出和仿真模型启停记录，便于核对各自的输出内容与先后次序。

```bash
for mode in cpu sim npu; do
  log=results/$mode-build/run.log
  nl -ba "$log" | grep -E 'HOST|Hello World|SUCCESS|Model (Start|Stop)'
done
```

三份 `run.log` 中，从 `aclInit` 到 `aclFinalize` 的 7 条 `[HOST][OK]` 记录均显示返回值为 0。按内核输出的 `[Block (i/8)]: Hello World!!!` 统计，三种模式下 Block 0 至 7 均各打印一次。下表记录输出在各自日志中的行号及出现顺序，省略模型初始化和资源释放等信息。

| 模式 | 发射调用返回提示 | 同步成功提示 | Hello World 正文及编号顺序 |
| --- | --- | --- | --- |
| CPU | 第 21 行 | 第 22 行 | 第 5–19 行，1、6、3、2、0、4、5、7，中间穿插进程退出信息 |
| SIM | 第 48 行 | 第 49 行 | 第 51–58 行，0 至 7 |
| NPU | 第 4 行 | 第 5 行 | 第 7–14 行，0 至 7 |

SIM 的 8 个 `[AIV Block i/8]` 前缀与同步成功提示同在第 49 行，Hello World 正文从第 51 行开始。NPU 脚本日志中的前缀和正文在同一行。[云端手动执行记录](npu-build-hello-world-analysis.md#21-手动执行)中先显示 Block 4–7，再显示 0–3，未计入上表。日志行序不能确定内核的起止时间或各 Block 的实际调度顺序。

三份日志虽然都打印了 8 个 Block，但 CPU 的输出全部落在发射返回之前，SIM 日志还出现了仿真模型启停记录；要确认各自实际生成了什么程序、依赖了哪些运行库，需要继续检查构建产物。

## 3. Host 动态依赖与内嵌 ELF

本节从外到内拆解三种模式的二进制产物：先核对外层可执行文件的架构和动态依赖，再提取其中内嵌的 `.aicore_binary` 节，确认三者携带的设备映像是否相同。

### 3.1 外层 ELF 类型与直接依赖

CPU 和 SIM 的静态分析使用本地 GNU readelf 2.42。NPU 复用前次报告的同名分析文件。以下命令按整理后的存放位置列出。最初从仓库根目录执行这四条 `readelf` 命令，原始 `headers.log` 和 `sections.log` 中的 `File:` 行多一个 `lab/hello_world/` 前缀。下面的脚本批量导出 CPU 和 SIM 产物的文件头（`-h`）、动态依赖（`-Wd`）、节表（`-WS`）与目标文件符号表（`-WsC`），供后续与 NPU 同名日志对照。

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

三份外层目标文件的类型均为 `REL`，三个 `demo` 均为 PIE。CPU 和 SIM 的 Host 架构为 x86-64，NPU 的 Host 架构为 AArch64。下表摘录各自 `dynamic.log` 中与运行模式相关的 `NEEDED` 条目。

| 直接依赖 | CPU | SIM | NPU |
| --- | --- | --- | --- |
| `libruntime.so` | 有 | 有 | 有 |
| `libascendcl.so` | 未列出 | 有 | 有 |
| `libcpudebug_acl_stub.so`、`libcpudebug.so`、`libpem_davinci.so` | 有 | 未列出 | 未列出 |
| `libruntime_camodel.so`、`libnpu_drv_camodel.so` | 未列出 | 有 | 未列出 |

CPU 的 `run.log` 首行为 `[ascendc_acl_stub.cpp][check_interface:325]`，与链接命令中的 `-lascendc_acl_stub` 和动态节中的 `libcpudebug_acl_stub.so` 对应。三份程序均声明了对 `libruntime.so` 的依赖，只有 SIM 显式列出两个 `camodel` 库。本次未跟踪运行时各符号的实际绑定。

### 3.2 内嵌二进制的提取和比较

动态依赖已反映出三者的运行库差异，接着检查各自产物中是否都嵌有设备程序。下面先从三份节表日志检索 `.aicore_binary`，核对它在链接前后的文件偏移与大小。

```bash
grep -H '\.aicore_binary' results/{cpu,sim,npu}-build-extra/sections.log
```

三种模式的目标文件和可执行文件均含 `.aicore_binary`。下表摘录各自 `sections.log` 的 `Off` 和 `Size` 列。NPU 产物中的指针、长度和重定位记录见 [NPU 报告第 5–6 节](npu-build-hello-world-analysis.md#5-目标文件中的-device-elf-与-host-引用)。

| 模式 | `.o` 中的 Off | `demo` 中的 Off | 两者的 Size | 字节数 |
| --- | ---: | ---: | ---: | ---: |
| CPU | `0x4c8` | `0x31180` | `0x1f578` | 128376 |
| SIM | `0x660` | `0x3a888` | `0x1bf0` | 7152 |
| NPU | `0x700` | `0x32f00` | `0x1bf0` | 7152 |

CPU 和 SIM 分别从 `.o` 与 `demo` 提取该节，保存为 `obj.bin` 和 `demo.bin`。首次提取使用 `dd bs=1`，在 WSL 挂载盘上逐字节读写较慢。复核时改用 GNU dd 的 `iflag=skip_bytes,count_bytes`，仍以字节为单位指定偏移和长度。`awk` 取列位置对应本次 `readelf -WS` 的输出格式。下面的脚本按节表中的偏移和长度，从 CPU 和 SIM 的 `.o` 与 `demo` 中切出 `.aicore_binary` 存为 `obj.bin` 和 `demo.bin`，用 `cmp` 核对各自链接前后以及 SIM 与 NPU 之间是否逐字节一致，并导出内层 ELF 信息和六份切片的 SHA-256 摘要。

```bash
set -eo pipefail
for mode in cpu sim; do
  d=results/$mode-build
  out=$d-extra
  for part in obj demo; do
    file="$d/build/demo"
    if [ "$part" = obj ]; then file="$d/build/CMakeFiles/demo.dir/hello_world.cpp.o"; fi
    read -r off size < <(readelf -WS "$file" | awk '/] \.aicore_binary / {print $(NF-6),$(NF-5)}')
    printf '%s %s %s\n' "$file" "$off" "$size"
    dd if="$file" of="$out/$part.bin" iflag=skip_bytes,count_bytes \
      skip=$((16#$off)) count=$((16#$size)) status=none
  done
  cmp "$out/obj.bin" "$out/demo.bin"
  readelf -h "$out/obj.bin" > "$out/inner-header.log"
  readelf -WS "$out/obj.bin" > "$out/inner-sections.log"
  readelf -WsC "$out/obj.bin" > "$out/inner-symbols.log"
done
cmp results/{sim,npu}-build-extra/obj.bin
sha_files=(results/{cpu,sim,npu}-build-extra/{obj,demo}.bin)
sha256sum "${sha_files[@]}" | tee results/sim-build-extra/compare-three.log
```

三种模式各自的 `obj.bin` 与 `demo.bin` 逐字节一致。NPU 的两份文件沿用[上次提取结果](npu-build-hello-world-analysis.md#71-比较链接前后的字节)。跨模式比较时，SIM 与 NPU 的 `obj.bin` 长度均为 7152 字节，`cmp` 返回 0。以下按内容合并列出 `results/sim-build-extra/compare-three.log` 中的六条 SHA-256 摘要。

```text
CPU       dbfef06b7f37472f4b5b5c51cae846caaed71ac9e07de6d29fab2179be7a6699
SIM、NPU  e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559
```

### 3.3 内层 ELF 的代码节与内核符号

提取出的内嵌二进制本身也是独立 ELF。下面的命令从三份内层分析日志中汇总目标架构、代码节 `.text` 范围和 `hello_world()` 符号大小，核对三份设备映像的结构差异。

```bash
grep -EH 'Machine:|\] \.text |FUNC.*hello_world\(\)' results/{cpu,sim,npu}-build-extra/inner-*.log
```

三份内层 ELF 都是小端 `EXEC`，GNU readelf 对 `Machine` 都显示 `<unknown>: 0x1029`。目标架构来自构建命令。三份内层的 `hello_world()` 都从 `.text + 0` 开始，函数长度都等于所在代码节的长度。

| 模式 | 内层 `.text` 文件偏移 | `.text` 长度 | `hello_world()` 大小 |
| --- | ---: | ---: | ---: |
| CPU | `0xe8` | `0x884` | 2180 字节 |
| SIM、NPU | `0xe8` | `0x870` | 2160 字节 |

CPU 与 SIM 的内层 ELF 大小相差 121224 字节（128376 − 7152），其中代码节 `.text` 仅相差 20 字节（2180 − 2160）。`results/cpu-build-extra/inner-sections.log` 还列出了 `.debug_info`、`.debug_line`、`.rela.debug_str_offsets` 等节，与 CPU 编译命令中的 `-g` 相符。本次没有单独切换 `-g` 做对照，未确定它对文件大小的影响。

至此可见，CPU 产物同样嵌有完整的设备 ELF，SIM 与 NPU 的设备 ELF 更是逐字节一致。仅看文件里携带了什么映像，无法断定运行时实际执行了哪份代码，下一步需要反汇编 Host 侧的内核发射点。

## 4. Host 侧的内核发射调用

本次在 WSL2 上使用 CANN 附带的 LLVM 15.0.5 反汇编三份 `demo`。SIM 和 NPU 另用 `llvm-objdump -drC` 检查目标文件中的调用与重定位。CPU 补用 GNU objdump 核对本机函数和 PLT 入口。下面的脚本批量导出后续分析所需的反汇编日志：三份 `demo` 存为 `host-disasm.log`，SIM 和 NPU 的 `.o` 带重定位信息存为 `object-disasm.log`，CPU 模式的 `demo` 另用 GNU objdump 存为 `host-gnu.log`。

```bash
source "$HOME/Ascend/cann/set_env.sh"
for mode in cpu sim npu; do
  d=results/$mode-build
  out=$d-extra
  mkdir -p "$out"
  llvm-objdump -dC --no-show-raw-insn "$d/build/demo" > "$out/host-disasm.log"
done
for mode in sim npu; do
  d=results/$mode-build
  out=$d-extra
  llvm-objdump -drC --no-show-raw-insn "$d/build/CMakeFiles/demo.dir/hello_world.cpp.o" > "$out/object-disasm.log"
done
objdump -dC --no-show-raw-insn results/cpu-build/build/demo > results/cpu-build-extra/host-gnu.log
```

三份可执行文件的反汇编分别保存在各自的 `host-disasm.log` 中。下文 CPU 引用 `host-gnu.log`，SIM 和 NPU 引用各自的 `object-disasm.log`。前者记录可执行文件中的地址，后两者记录目标文件中的节内偏移。

### 4.1 CPU 模式的本机函数调用

以下摘自 `results/cpu-build-extra/host-gnu.log` 中 `main` 的内核发射位置，保留连续四行，压缩空白。

```text
27092: lea  -0x119(%rip),%rdi   # 26f80 <hello_world()>
27099: mov  %rbx,%rsi
2709c: mov  $0x8,%edx
270a1: call 27d90 <void AscendC::RunKernelFunctionOnCpu<void (*)()>(void (*)(), char const*, unsigned int)>
```

`main` 将 x86-64 函数 `hello_world()` 的地址 `0x26f80` 和 Block 数 8 传给 `RunKernelFunctionOnCpu`。`hello_world()` 在 `0x26fb9` 调用 `get_block_num()@plt`，在 `0x26fd3` 跳转到 `printf@plt`。

下表摘录 `RunKernelFunctionOnCpu` 中的函数指针读写和进程操作，省略初始化、异常处理及清理代码。

| 位置 | 指令或调用目标 | 用途 |
| --- | --- | --- |
| `0x27da9` | `mov %rdi,-0xe0(%rbp)` | 保存传入的函数指针 |
| `0x27f53`、`0x27f58` | `set_block_dim(int)@plt`、`fork@plt` | 设置 Block 信息，创建子进程 |
| `0x28856`、`0x28872`、`0x2888a` | `AscendCBlockBegin`、`call *-0xe0(%rbp)`、`AscendCBlockEnd` | 通过保存的函数指针调用 `hello_world()` |
| `0x28466` | `waitpid@plt` | 父进程等待子进程退出 |

为核对 `RunKernelFunctionOnCpu` 中进程创建与函数指针调用的源码逻辑，下面先从编译依赖文件定位对应头文件，再查看 `kern_fwk.h` 中该函数的实现。

```bash
grep -nE 'cpu_debug_launch|kern_fwk.h' results/cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o.d
sed -n '78,171p' "$ASCEND_HOME_PATH/tools/tikicpulib/lib/include/kern_fwk.h"
```

依赖文件第 4、302 行分别指向 `cpu_debug_launch.h` 和 `kern_fwk.h`。后者的 `RunKernelFunctionOnCpu` 用 `get_process_num()` 取得进程数，循环调用 `fork()`。子进程在 `pid == 0` 分支调用 `kernelFunc(args...)`，父进程在循环结束后调用 `waitpid`。

`results/cpu-build/run.log` 中有 8 条退出成功记录，PID 为 121 至 128。以下摘录最后一个 Block 的输出、最后一条退出记录及紧随其后的 Host 提示。

```text
[Block (7/8)]: Hello World!!!
[SUCCESS][CORE_7][pid 128] exit success!
[HOST] Kernel launch call returned; waiting for Stream completion.
[HOST][OK] aclrtSynchronizeStream: ret=0
```

反汇编中的间接调用、头文件中的子进程分支和本次运行记录均与子进程执行本机 `hello_world()` 的路径相符。进程数由 `get_process_num()` 决定，本例的 8 个 PID 与 8 个 Block 不足以确定其他内核的进程分配方式。

### 4.2 CPU 模式的二进制引用与调试日志

前面确认了 CPU 模式最终调用本机函数，但产物里仍保留着 `.aicore_binary`。检查 `host-gnu.log` 可见，其中还保留了装载相关代码。`cceModuleCtor` 跳转到 `__cce_rtLinkedDevBinaryEagerLoad`，其中一个分支读取 `fatbinDataPtr`、`fatbinDataLength` 并调用 `BishengDevBinaryEagerRegister`，后者引用 `aclrtBinaryLoadFromData@plt`。本次未跟踪 CPU 桩库内部对这份内嵌 ELF 的处理。

此外，CPU 调试库运行时在 `npuchk/` 下生成了 8 份检查日志。下面检索其中的 `unsupported` 记录，核对这套调试模拟路径是否存在未支持的设备操作。

```bash
grep -n unsupported results/cpu-build/npuchk/*.log
```

8 份检查日志的第 4 行均为 `[set_ffts_base_addr] unsupported`。`results/cpu-build/cceprint/` 中的 `.cce` 文件也记录了该调用。`kern_fwk.h` 第 139 行的 `set_ffts_base_addr` 位于 `kernelFunc` 调用之前。此次 Hello World 的打印结果符合预期，调试检查仍报告了这项不支持的操作。

### 4.3 SIM 与 NPU 的内核发射及注册调用

确认完 CPU 的本机调用路径后，再核对 SIM 和 NPU 在 Host 侧如何发起内核执行。下面的脚本从两份外层 `.o` 的反汇编中，分别提取 `main` 里的发射调用以及 `__cce_rtKernelEagerLaunch` 内部的目标引用，对照两者的调用链是否一致。

```bash
for mode in sim npu; do
  f=results/$mode-build-extra/object-disasm.log
  sed -n '/<main>:/,/<rtRegisterGlobals>:/p' "$f" | grep -B6 -A1 '__cce_rtKernelEagerLaunch'
  sed -n '/<__cce_rtKernelEagerLaunch>:/,/<__cce_rtRegisterGlobalSymbol>:/p' "$f" |
    grep -E 'AscendGetFuncFromBinary|AscendLaunchKernelWithHostArgs'
done
```

下表列的是外层 `.o` 的 `.text` 相对偏移。第一行取自 `main`，后两行取自 `__cce_rtKernelEagerLaunch`，省略参数准备、性能采集和错误处理分支。

| 观察位置 | SIM，x86-64 | NPU，AArch64 |
| --- | --- | --- |
| 设置 Block 数，调用发射函数 | `0x400` 处 `movl $8, %esi`，`0x40d` 处 `callq`，重定位在 `0x40e` | `0x448` 处 `mov w1, #8`，`0x454` 处 `bl`，重定位在 `0x454` |
| 引用 `AscendGetFuncFromBinary` | `0x217` | `0x24c` |
| 引用 `AscendLaunchKernelWithHostArgs` | `0x278` | `0x2b8` |

两份 `main` 都取了外层 `hello_world` 的地址，并调用 `__cce_rtKernelEagerLaunch`。该函数的正常分支依次引用 `AscendGetFuncFromBinary` 和 `AscendLaunchKernelWithHostArgs`。

两份 `object-disasm.log` 均记录了 `cceModuleCtor` 对 `__cce_rtLinkedDevBinaryEagerRegister` 的引用。`BishengDevBinaryEagerRegister` 中均有对 `aclrtBinaryLoadFromData` 的调用。反汇编可核对这些调用关系，本次未记录运行时各函数的调用时刻。

可见 SIM 与 NPU 不仅内嵌了同一份设备 ELF，Host 侧的注册和发射调用链也相互对应。为确认 SIM 仿真器实际执行的就是这份内嵌代码，下一节将仿真指令日志与提取出的设备代码逐条比对。

## 5. SIM 任务记录与指令比对

### 5.1 仿真任务与指令文件

SIM 运行时在 `runtime/` 目录下记录了任务配置和各核的指令轨迹。下面的命令依次查看子任务与 AIV Block 记录、筛出非空的指令日志并查看前两条指令，最后按 32 位小端字转储内层 `obj.bin` 代码节起点（偏移 `0xe8`，即十进制 232）的前 16 字节，初步核对两者的机器码。

```bash
cd results/sim-build/runtime
cat profile_subtask_log0.toml
grep -E 'block_id|core_id' profile_aiv_log0.toml
find . -name '*.instr_log.dump' -size +0 -print
head -n 2 core0.veccore0.instr_log.dump
cd ../../..
od -Ax -tx4 -j 232 -N 16 results/sim-build-extra/obj.bin
```

SIM 的 `run.log` 记录了 `PEM MODEL` 初始化成功和模型停止。以下摘录 `runtime/profile_subtask_log0.toml` 中的任务标识、类型及 Block 数，省略核心列表和周期统计等字段。

```text
[network.stream2.task0.subtask0.thread0]
    type = "AIV"
    block_dim = 8
```

`profile_aiv_log0.toml` 列出 8 个 Block，编号为 0 至 7。非空的 `*.instr_log.dump` 共 8 份，分布在 `core0` 至 `core3` 的 `veccore0` 和 `veccore1`。本次未核对各文件与逻辑 Block 的对应关系。

### 5.2 指令地址与内层代码的对应关系

以下摘录 `core0.veccore0.instr_log.dump` 前两条记录的 PC、Binary 和指令名，以及 `obj.bin` 中 `.text` 起点 `0xe8`（十进制 232）处的前四个小端 32 位字。

```text
PC: 0x1154a000   Binary: 0x073a7fc0   MOV_XD_IMM
PC: 0x1154a004   Binary: 0x077b0010   MOVK

0000e8 073a7fc0 077b0010 029e3880 003bd781
```

8 份日志的首条 PC 均为 `0x1154a000`。同一份日志的 PC 未按地址递增排列，例如 `core0.veccore0.instr_log.dump` 末尾的 `0x1154a86c` 出现在 `0x1154a850` 之前。

本次比对假设 `0x1154a000` 对应内层 `.text + 0`。每条记录在 `obj.bin` 中的文件偏移按 `0xe8 + (PC - 0x1154a000)` 计算。比对范围为长度 `0x870` 的代码节，每次读取 4 字节，与日志中 `Binary` 的小端字节序列比较。下面的 Python 脚本遍历全部非空指令日志，按上述偏移公式逐条比对机器码，并统计匹配条数与覆盖到的不同指令位置。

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

输出列依次为文件名、日志行数和机器码匹配行数。以下摘录首尾两份日志的结果和去重统计，完整输出保存在 `results/sim-build-extra/trace-check.log`。

```text
core0.veccore0.instr_log.dump 287 287
core3.veccore1.instr_log.dump 287 287
distinct offsets 287 of 540
```

8 份非空日志各有 287 条记录，合计 2296 条，按上述映射比对全部匹配。内层 `.text` 共含 `0x870 / 4 = 540` 个四字节位置，8 份日志合计只涉及 287 个不同位置。未出现在日志中的位置未作指令比对。

## 6. 实验结论与文件位置

本次对比使用 WSL2 上 CPU、SIM 的最终复测记录和云端 NPU 的历史记录。三种模式均以 `dav-2201` 为编译目标，发射 8 个逻辑 Block。

### 实验结论

- 三份脚本日志均记录到 `aclrtSynchronizeStream` 返回 0，Block 0 至 7 各打印一次 Hello World。CPU 的 8 条正文均出现在发射调用返回提示之前，SIM 和 NPU 的正文均出现在同步成功提示之后。记录能确认本例的输出和同步结果，不能据此还原各 Block 的实际执行时序。
- CPU 在编译和链接时均使用 `--run-mode=cpu`。`main` 将本机 `hello_world()` 的地址传给 `RunKernelFunctionOnCpu`，由子进程调用该 x86-64 函数。CPU 产物也含完整的内嵌 ELF，仅凭 `.aicore_binary` 节的存在无法判断实际执行路径。8 份 `npuchk` 日志均报告 `set_ffts_base_addr` 不受支持。
- SIM 与 NPU 的 Host 架构分别为 x86-64 和 AArch64，两个程序均通过 `__cce_rtKernelEagerLaunch` 发射内核。从两份构建产物中提取的 Device ELF 均为 7152 字节，`cmp` 确认内容逐字节一致。SIM 额外链接了 `libruntime_camodel.so` 和 `libnpu_drv_camodel.so`，运行时模型记录了 8 个 AIV Block。
- SIM 的 2296 条指令记录均与内层代码对应位置的机器码相符，去重后涉及 287 个位置。云端未采集真机指令轨迹，无法验证两者的逐条执行顺序。此次没有做性能对照，仿真日志中的 `Total tick` 和 `Model RUN TIME` 不作为 NPU 耗时依据。
- CPU 模式如何处理内嵌 ELF 仍未验证。后续可从 `cceModuleCtor` 的装载分支和 `aclrtBinaryLoadFromData` 的实际绑定入手，核对桩库的运行时调用记录。

### 文件位置

以下列出本地保留的主要文件。CPU、SIM 的 `*-build/` 由脚本和运行库生成。NPU 原始文件按云端归档 `npu-build.tar.gz` 的清单整理到 `npu-build/`。三种模式的静态分析和比对结果分别保存在 `*-build-extra/`。文件归类后按新路径重新生成了 `compare-three.log`，六份摘要均未改变。

```text
lab/hello_world/results/
├── cpu-build/                         本地 CPU 脚本及运行库生成
│   ├── build/、configure.log、build.log、run.log
│   └── cceprint/、npuchk/、stub_reg.log
├── sim-build/                         本地 SIM 脚本及仿真器生成
│   ├── build/、configure.log、build.log、run.log
│   └── runtime/                       profile_*.toml、*.dump
├── npu-build/                         云端原始记录
│   └── build/、configure.log、build.log、run.log
├── cpu-build-extra/                   本地手工分析
│   ├── headers.log、dynamic.log、sections.log、symbols.log
│   ├── obj.bin、demo.bin、inner-*.log
│   └── host-disasm.log、host-gnu.log
├── sim-build-extra/
│   ├── headers.log、dynamic.log、sections.log、symbols.log
│   ├── obj.bin、demo.bin、inner-*.log
│   ├── host-disasm.log、object-disasm.log
│   └── compare-three.log、trace-check.log
└── npu-build-extra/
    ├── headers.log、dynamic.log、sections.log、symbols.log
    ├── obj.bin、demo.bin、inner-*.log、compare.log 等
    └── host-disasm.log、object-disasm.log    本次补做的反汇编
```

`results/` 仅保存在本地。脚本复跑会改写同名日志和构建目录，保留旧结果时需将对应的 `*-build/` 和 `*-build-extra/` 配对归档。换用其他构建产物复查时，节偏移、代码长度和仿真指令的起始 PC 以对应轮次的记录为准。
