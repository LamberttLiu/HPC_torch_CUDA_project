---
experiment_time: 2026-12-21
last_edit_time: 2026-12-22
description: 对照 WSL 的 CPU、SIM 与云端 NPU 三份 Hello World 产物，从 Host 调用点、内嵌 ELF 和仿真指令记录判断 Kernel 的执行路径。
---
# Ascend C Hello World 在 CPU、SIM 和 NPU 模式下怎样构建和执行？

[上一次 NPU 实验](npu-build-hello-world-analysis.md)在 Host 可执行文件 `demo` 的 `.aicore_binary` 节里找到了 Device ELF。这次在 WSL 上改用 CPU 和 SIM 模式，两份程序里也都有这一节。那三次打印 Hello World 的，究竟是哪一份代码？

判断执行路径时，先看 Host 的 `main` 在发射点调用了谁，再看运行记录能否和对应的代码对上。

| 模式 | Host 怎样处理 `hello_world<<<8, 0, stream>>>()` | 执行证据 |
| --- | --- | --- |
| CPU | 把本机函数指针和 8 交给 `RunKernelFunctionOnCpu` | 子进程调用 x86-64 的 `hello_world()`，日志有 8 个 PID 的退出记录 |
| SIM | 通过 `__cce_rtKernelEagerLaunch` 提交任务，链接仿真库 | 模型记录了 8 个 AIV Block，指令日志里的机器码可以和内嵌 ELF 逐条核对 |
| NPU | 也经过 `__cce_rtKernelEagerLaunch`，使用云端 NPU 运行环境 | 真机运行日志有 8 个 Block 的输出。保留的 Device ELF 与 SIM 逐字节相同，未采集真机指令轨迹 |

## 0. 本次和哪一轮结果比较？

| 项目 | CPU、SIM | NPU |
| --- | --- | --- |
| 执行时间与地点 | 2026-12-21，WSL2，Ubuntu 24.04.4 LTS，x86_64 | 2026-11-21，云端，AArch64，实际 NPU 型号未记录 |
| 构建时的仓库根目录 | `/mnt/e/github/AI-Kernel-101` | `/mnt/workspace/ai-kernel-101` |
| 工具链 | CANN 9.1.0，毕昇显示 clang 15.0.5，CMake 3.28.3 | 日志路径显示 CANN 9.1.0、CMake 3.20.5 |
| 入口 | [cpu-build.sh](../cpu-build.sh)、[sim-build.sh](../sim-build.sh) | [npu-build.sh](../npu-build.sh)，本次只读云端产物副本并补做静态分析 |

共同入口是 [hello_world.cpp](../src/hello_world.cpp) 和 [CMakeLists.txt](../src/CMakeLists.txt)。本地两次使用同一份源码，固定 `dav-2201`、8 个 Block 和同一套工具链。整理时本地 `git hash-object src/hello_world.cpp src/CMakeLists.txt` 得到的 Git 对象 ID 分别为 `2e5818380cfbd6ad2e05e652004f3eeea71b45a2` 和 `6b580db8d8c3b9bc507578519ea57e0beb96df6b`。云端记录可核对源文件名、发射参数和编译目标，缺少当时的源码摘要。

因此 CPU 与 SIM 可以在同一台主机上对照。SIM 与 NPU 还换了 Host 架构、CMake 版本和运行环境。下文直接比较保存下来的字节，不把外层 ELF 的地址、大小或指令差异都归因于运行模式。

## 1. 在 WSL 上构建并运行

从仓库根目录分别调用脚本。复跑会改写同名日志和构建目录，需要保留旧结果时，先将对应的 `results/*-build/` 和 `results/*-build-extra/` 配对归档。

```bash
bash lab/hello_world/cpu-build.sh
bash lab/hello_world/sim-build.sh
```

两个脚本都加载 `$HOME/Ascend/cann/set_env.sh`，切换到各自的记录目录。下面摘自 CPU 脚本，SIM 把 `cpu` 换成 `sim`，运行命令另列。

```bash
cmake --fresh -S "$experiment/src" -B build \
  -DCMAKE_ASC_RUN_MODE=cpu -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
  2>&1 | tee configure.log

cmake --build build --verbose --parallel 1 2>&1 | tee build.log

./build/demo 2>&1 | tee run.log
```

```bash
# SIM 脚本在 results/sim-build/ 中执行
mkdir -p runtime
(cd runtime && ../build/demo) 2>&1 | tee run.log
```

第一次试跑时，SIM 在工作目录生成了 360 个 `.dump` 文件，后来把程序的工作目录改到 `runtime/`。复跑时还发现，单独使用 `--clean-first` 能让编译命令重新出现，但配置阶段复用缓存后，`configure.log` 里少了编译器路径。中间一轮 SIM 配置还出现过 `touch` 找不到 `autogen/custom_compile_options.ini` 的提示，未查明原因。

最终脚本改用 `cmake --fresh`（需 CMake 3.24 及以上）。将试跑目录移出后重新执行两份脚本，下面只用这轮落盘结果。两份配置日志都包含毕昇路径，未再看到上述提示。最后一轮从终端只查看每个脚本输出的末 12 行，脚本内的 `tee` 已分别保存各阶段完整的标准输出和错误输出。两层 Bash 都启用了 `pipefail`，外层顺序执行两份脚本并接 `tail -12`，命令组退出码为 0。未单独保存 `demo` 的 `${PIPESTATUS[0]}`。

### 1.1 模式开关落在了哪条命令上？

以下操作均在本地 `lab/hello_world/` 下进行。先对照配置缓存和实际调用，避免只看脚本传入的变量。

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

三次都是毕昇先用 `-c --asc-aicore-lang` 编译出 `build/CMakeFiles/demo.dir/hello_world.cpp.o`，再把它链接成 `build/demo`。下表摘出区分模式的参数，省略公共参数、依赖文件名和部分路径，完整命令见各自的 `build.log`。

| 模式与编译、链接行号 | 编译 `.cpp` | 链接 `demo` |
| --- | --- | --- |
| CPU 第 15、18 行 | 有 `--run-mode=cpu`、`-g`、`-D__NPU_ARCH__=2201` 和 `tikicpulib/lib/include` | 仍有 `--run-mode=cpu`，另有 `-lascendc_acl_stub -lpem_davinci` 和多个 `-lcpudebug*` |
| SIM 第 15、18 行 | 有 `--npu-arch=dav-2201`，未见 `--run-mode=sim` | 加入 `tools/simulator/dav_2201/lib` 的搜索路径和 RPATH，显式链接 `-lruntime_camodel -lnpu_drv_camodel` |
| NPU 第 12、15 行 | 与 SIM 可见的编译选项一致 | 毕昇命令只有目标架构、目标文件和 `-o demo`，未显式列出仿真库 |

CPU、SIM 在第 20 行，NPU 在第 17 行报告 `[100%] Built target demo`。本机 CANN 9.1.0 的 `$ASCEND_HOME_PATH/x86_64-linux/tikcpp/ascendc_kernel_cmake/asc_modules/CMakeASCInformation.cmake` 第 163–260 行可以解释这组差异。SIM 分支给链接规则添加仿真库，CPU 分支还改了编译选项。CPU 路径里的 `Ascend910B1` 来自该模块对 `dav-2201` 的映射，不能拿它补写云端设备型号。

### 1.2 三份运行日志首先能证明什么？

```bash
for mode in cpu sim npu; do
  log=results/$mode-build/run.log
  nl -ba "$log" | grep -E 'HOST|Hello World|SUCCESS|Model (Start|Stop)'
done
```

三份 `run.log` 各有 7 条 `[HOST][OK]`，从 `aclInit` 到 `aclFinalize`，包括 `aclrtSynchronizeStream`，返回值均为 0。按源码里的 `[Block (i/8)]: Hello World!!!` 统计，三次都恰好打印了 0 至 7 各一次。下表只列日志可见顺序，省略模型初始化和资源释放等输出。

| 模式 | 发射调用返回提示 | 同步成功提示 | Hello World 正文及编号顺序 |
| --- | --- | --- | --- |
| CPU | 第 21 行 | 第 22 行 | 第 5–19 行，1、6、3、2、0、4、5、7，中间穿插进程退出信息 |
| SIM | 第 48 行 | 第 49 行 | 第 51–58 行，0 至 7 |
| NPU | 第 4 行 | 第 5 行 | 第 7–14 行，0 至 7 |

SIM 第 49 行的 8 个 `[AIV Block i/8]` 前缀和同步成功提示挤在同一行，正文到第 51 行才出现。NPU 脚本日志里前缀和正文在一起，[云端手工运行](npu-build-hello-world-analysis.md#21-手工执行)还出现过另一种编号顺序。计数时只认正文。仅凭这些行，无法把打印到终端的时刻当成内核开始或结束的时刻。

## 2. 三份 `demo` 各自带了什么？

### 2.1 先看 Host 的动态依赖

脚本运行结束后，手工检查了 CPU、SIM 的构建产物。三种模式的手工分析结果均保存在各自的 `*-build-extra/`。NPU 复用前次分析的同名文件，另补做了反汇编。下文按移动后的位置写输出路径。最初从仓库根目录执行下面四条 `readelf` 命令，因此原有 `headers.log` 和 `sections.log` 中的 `File:` 行比下面的写法多一个 `lab/hello_world/` 前缀。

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

本地 GNU readelf 2.42 把三份外层 `.o` 都识别为 `REL`，三个 `demo` 都是 PIE。CPU、SIM 的外层机器类型是 x86-64，云端的是 AArch64。对照 `dynamic.log` 的 `NEEDED` 条目，选取与执行方式有关的库如下。

| 直接依赖 | CPU | SIM | NPU |
| --- | --- | --- | --- |
| `libruntime.so` | 有 | 有 | 有 |
| `libascendcl.so` | 未列出 | 有 | 有 |
| `libcpudebug_acl_stub.so`、`libcpudebug.so`、`libpem_davinci.so` | 有 | 未列出 | 未列出 |
| `libruntime_camodel.so`、`libnpu_drv_camodel.so` | 未列出 | 有 | 未列出 |

CPU 的 `run.log` 开头还有 `[ascendc_acl_stub.cpp][check_interface:325]`。结合链接命令和依赖表，可以解释为什么本机 CPU 模式也能走完源码中的 ACL 调用。只看到 `aclrtSetDevice` 成功或 `libruntime.so` 这一项，无法判断任务发往了哪里。这里查的是 ELF 声明的直接依赖，尚未追踪运行时每个符号由哪份共享库解析。

### 2.2 取出三份内嵌 ELF

```bash
grep -H '\.aicore_binary' results/{cpu,sim,npu}-build-extra/sections.log
```

每份日志先列 `.o`，再列 `demo`。下表取节表的 `Off` 和 `Size` 列，均为十六进制文件偏移和长度。Host 怎样利用指针和长度找到这段内容，见 [NPU 报告第 5–6 节](npu-build-hello-world-analysis.md#5-host-如何引用内嵌的-device-elf)。

| 模式 | `.o` 中的 Off | `demo` 中的 Off | 两者的 Size | 字节数 |
| --- | ---: | ---: | ---: | ---: |
| CPU | `0x4c8` | `0x31180` | `0x1f578` | 128376 |
| SIM | `0x660` | `0x3a888` | `0x1bf0` | 7152 |
| NPU | `0x700` | `0x32f00` | `0x1bf0` | 7152 |

CPU 那一节大得多。先从两份本地构建的文件中提取它，再检查里面的内容。`awk` 从本次 `readelf -WS` 的行尾倒数取列，换工具或格式时需先核对。首次提取用了 `dd bs=1`，在 WSL 挂载盘上逐字节读写较慢。下方采用复核时的 GNU dd 写法，仍按字节指定偏移和长度。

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

三种模式各自的 `obj.bin` 与 `demo.bin` 比较都通过，NPU 的两份文件沿用[上次提取结果](npu-build-hello-world-analysis.md#71-比较链接前后的字节)。跨模式的 `cmp` 也返回 0，SIM 和 NPU 的 7152 个字节全部相同。下面把六行摘要按内容归并。

```text
CPU       dbfef06b7f37472f4b5b5c51cae846caaed71ac9e07de6d29fab2179be7a6699
SIM、NPU  e0dd748b8847886b3cd13457b38753e32e2f5a6cb432520fa40dd8a34fa9a559
```

```bash
grep -EH 'Machine:|\] \.text |FUNC.*hello_world\(\)' results/{cpu,sim,npu}-build-extra/inner-*.log
```

三份内层 ELF 都是小端 `EXEC`，GNU readelf 对 `Machine` 都显示 `<unknown>: 0x1029`。目标架构来自构建命令。三份内层的 `hello_world()` 都从 `.text + 0` 开始，函数长度都等于所在代码节的长度。

| 模式 | 内层 `.text` 文件偏移 | `.text` 长度 | `hello_world()` 大小 |
| --- | ---: | ---: | ---: |
| CPU | `0xe8` | `0x884` | 2180 字节 |
| SIM、NPU | `0xe8` | `0x870` | 2160 字节 |

CPU 的内层 ELF 虽然多出 121224 字节，代码节只多 20 字节。`cpu-build-extra/inner-sections.log` 里还列出了 `.debug_info`、`.debug_line`、`.rela.debug_str_offsets` 等节，与编译时的 `-g` 相符。没有单独切换 `-g` 做对照，不能把全部差额都归给它。

到这里有两个问题。CPU 也携带 Device ELF，它打印时走的是哪一份 `hello_world`？SIM 和 NPU 所带的 Device ELF 完全相同，它们又在哪里分开？

## 3. 从 Host 的发射点追到执行代码

先用本地 CANN 的 LLVM 15.0.5 反汇编三份 Host 可执行文件，再用带重定位的目标文件定位 SIM、NPU 的调用名。CPU 补用 GNU objdump，便于直接查看本机函数名与 PLT 入口。以下日志都是这次分析新增的，云端程序没有在 WSL 上运行。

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

### 3.1 CPU 把哪个函数交给了子进程？

在 `results/cpu-build-extra/host-gnu.log` 中找到 `<main>:`。摘出发射处连续四行，压缩空白。

```text
27092: lea  -0x119(%rip),%rdi   # 26f80 <hello_world()>
27099: mov  %rbx,%rsi
2709c: mov  $0x8,%edx
270a1: call 27d90 <void AscendC::RunKernelFunctionOnCpu<void (*)()>(void (*)(), char const*, unsigned int)>
```

这里传入的函数地址是外层 x86-64 程序中的 `0x26f80`。同一份反汇编里，这个函数在 `0x26fb9` 调用 `get_block_num()@plt`，在 `0x26fd3` 跳到 `printf@plt`。再看 `RunKernelFunctionOnCpu` 内部，按用途摘出关键指令，省略初始化、分支和清理代码。

| 位置 | 指令或调用目标 | 用途 |
| --- | --- | --- |
| `0x27da9` | `mov %rdi,-0xe0(%rbp)` | 保存传入的函数指针 |
| `0x27f53`、`0x27f58` | `set_block_dim(int)@plt`、`fork@plt` | 设置 Block 信息，创建子进程 |
| `0x28856`、`0x28872`、`0x2888a` | `AscendCBlockBegin`、`call *-0xe0(%rbp)`、`AscendCBlockEnd` | 在 Block 开始和结束之间调用刚才保存的函数 |
| `0x28466` | `waitpid@plt` | 父进程等待子进程退出 |

如何区分父子分支？先从编译依赖文件确认本次用到的头文件，再读本机对应的实现。

```bash
grep -nE 'cpu_debug_launch|kern_fwk.h' results/cpu-build/build/CMakeFiles/demo.dir/hello_world.cpp.o.d
sed -n '78,171p' "$ASCEND_HOME_PATH/tools/tikicpulib/lib/include/kern_fwk.h"
```

依赖文件第 4、302 行分别指向 `cpu_debug_launch.h` 和 `kern_fwk.h`。后者的 `RunKernelFunctionOnCpu` 先取得 `processNum`，循环调用 `fork()`，在 `pid == 0` 分支执行 `kernelFunc(args...)`，父进程在循环后调用 `waitpid`。这与发射处传入函数指针、8 个不同 PID 的 `exit success!` 和发射返回提示前已可见全部正文相吻合。这里的进程数取自 `get_process_num()`，不从本例推断任意 Kernel 都恰好每个 Block 一个进程。

还要分清两个细节。

- **内嵌 ELF 仍有引用。** `host-gnu.log` 中 `cceModuleCtor` 跳到 `__cce_rtLinkedDevBinaryEagerLoad`，其中有读取 `fatbinDataPtr`、`fatbinDataLength` 并调用 `BishengDevBinaryEagerRegister` 的分支，后者引用 `aclrtBinaryLoadFromData@plt`。这说明二进制里有装载相关代码。上面追到的打印路径则是子进程调用本机函数。此次没有追踪 CPU 桩库内部如何处理内嵌 ELF。
- **调试检查有覆盖边界。** `grep -n unsupported results/cpu-build/npuchk/*.log` 在 8 份文件的第 4 行都找到 `[set_ffts_base_addr] unsupported`。同名调用见 `cceprint/` 中的 `.cce` 文件和 `kern_fwk.h` 第 139 行，位于 `kernelFunc` 之前。Hello World 输出符合预期，仍要保留这条检查提示，不能据此宣称 CPU 环境覆盖了所有设备行为。

### 3.2 SIM 和 NPU 怎样提交同一个 Kernel？

两份 Host 指令集不同。为找到发射处的共同点，在 `.o` 的反汇编里先定位 `main`，结合调用指令旁的重定位看目标符号。直接搜索 `hello_world` 会同时看到外层入口、它的地址引用和其他注册代码。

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

两份 `main` 都取了外层 `hello_world` 的地址，调用的目标却是 `__cce_rtKernelEagerLaunch`。沿其正常分支可以看到先从二进制查找函数、再发射的调用。两份 `object-disasm.log` 里还都能从 `cceModuleCtor` 追到 `__cce_rtLinkedDevBinaryEagerRegister`，并在 `BishengDevBinaryEagerRegister` 中找到对 `aclrtBinaryLoadFromData` 的引用。这里确认了生成代码的调用关系，未记录运行时进入每个函数的时间。

这解释了为什么仅看发射代码分不出 SIM 和 NPU。两份 Host 走相似的提交路径，内层 ELF 又完全相同。要区分最终由谁执行，需要把第 2.1 节的库依赖和运行时留下的记录接起来。

### 3.3 SIM 指令日志能和内层代码对上吗？

```bash
cd results/sim-build/runtime
cat profile_subtask_log0.toml
grep -E 'block_id|core_id' profile_aiv_log0.toml
find . -name '*.instr_log.dump' -size +0 -print
head -n 2 core0.veccore0.instr_log.dump
cd ../../..
od -Ax -tx4 -j 232 -N 16 results/sim-build-extra/obj.bin
```

`run.log` 记录了 `PEM MODEL` 的初始化和停止。`profile_subtask_log0.toml` 的 `network.stream2.task0.subtask0.thread0` 下有 `type = "AIV"` 和 `block_dim = 8`。`profile_aiv_log0.toml` 列出 8 个 Block，`block_id` 从 0 到 7。非空的 `*.instr_log.dump` 也有 8 份，分布在 `core0` 至 `core3` 的 `veccore0` 和 `veccore1`。这里只比较数量，不按文件名推测各 Block 的分配。

取第一份日志的前两条，只保留 PC、Binary 和指令名。下方是从内层 ELF 的 `.text` 起点 `0xe8`（十进制 232）读取的前四个小端 32 位字。

```text
PC: 0x1154a000   Binary: 0x073a7fc0   MOV_XD_IMM
PC: 0x1154a004   Binary: 0x077b0010   MOVK

0000e8 073a7fc0 077b0010 029e3880 003bd781
```

8 份日志的首条 PC 都是 `0x1154a000`。先假设这个地址对应 `.text + 0`，再用每条记录自己的 PC 定位机器码。不能按行号依次读代码，例如第一份日志的末尾先出现 `0x1154a86c`，后面还有 `0x1154a850`。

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

输出列依次是文件名、日志行数、相应位置机器码相同的行数。摘出首尾两份和汇总，完整结果在 `results/sim-build-extra/trace-check.log`。

```text
core0.veccore0.instr_log.dump 287 287
core3.veccore1.instr_log.dump 287 287
distinct offsets 287 of 540
```

8 份非空日志每份 287 条，合计 2296 条记录都能在上述地址映射下找到相同的机器码。去重后只涉及 287 个偏移，整段 `.text` 含 540 个四字节位置。这个结果把本次模型记录直接对应到内嵌程序，不能把日志条数当成完整的静态代码覆盖率，也不能拿模型的 `Total tick` 或 `Model RUN TIME` 推算真机耗时。

云端 NPU 的证据止于真实运行环境、Host 依赖、发射代码和八条 Block 回显。可以确认两次构建携带相同的 Device ELF，无法从这些材料复原真机的逐条指令或调度顺序。

## 4. 文件位置和复查入口

以下只列本次用到的文件。`results/` 由 Git 忽略。CPU、SIM 的脚本只负责构建和运行，`*-build-extra/` 中的分析文件需要用上文命令另行生成。NPU 按 `npu-build.tar.gz` 的文件清单归类，归档内的文件保留在 `npu-build/`，其余分析文件放在 `npu-build-extra/`。归类后已按新路径重新生成 `compare-three.log`，六份文件的摘要均未改变。

```text
lab/hello_world/results/
├── cpu-build/                         本地 CPU 脚本及运行库生成
│   ├── build/、configure.log、build.log、run.log
│   └── cceprint/、npuchk/、stub_reg.log
├── sim-build/                         本地 SIM 脚本及仿真器生成
│   ├── build/、configure.log、build.log、run.log
│   └── runtime/                       profile_*.toml、*.dump
├── npu-build.tar.gz                    云端归档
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

本例中，判断 CPU 执行路径的关键是跟到子进程调用的函数指针。区分 SIM 与 NPU 的关键是继续看提交之后的运行环境和模型记录。换一份构建产物复查时，先重取节偏移、代码长度和首条 PC，再做字节比较。下一步若要回答 CPU 为何仍保留 Device ELF，可以从 `cceModuleCtor` 和 `aclrtBinaryLoadFromData` 在 CPU 环境中的实际绑定和调用记录查起。
