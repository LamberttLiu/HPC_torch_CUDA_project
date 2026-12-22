# 异构程序的构建、封装与装载

用 `file` 检查云端构建的 `demo`，看到的是 AArch64 程序。运行它时，NPU 上的 Kernel 却能打印出 Block 编号。**外层 ELF 的架构说明 Host 代码由谁执行。要找 NPU 执行的代码，还得看这个文件里装了什么。**

## Fatbin 在构建过程中解决什么问题？

在 [hello_world.cpp](../../lab/hello_world/src/hello_world.cpp) 中，Host 从 `main()` 开始，初始化 ACL、选择设备并创建 Stream。执行到 `hello_world<<<8, 0, stream>>>()` 时，Host 发起一次包含 8 个逻辑 Block 的任务，随后调用 `aclrtSynchronizeStream` 等待完成。读取 Block 编号和打印的代码写在由 `__global__ __vector__` 标记的核函数中。

编译工具链有两个目标。Host 控制逻辑要能在主机上运行，Kernel 要面向指定的设备架构生成代码。Host 还需要一种方式找到这份设备程序，并把它交给运行时。

**Fatbin 将设备代码打包，使其可以随 Host 程序一起交付。** [Ascend C 编译说明](https://asc.gitcode.com/guide/programming_guide/compilation_and_execution/operator_compilation/ai_core_operator_compilation.html)描述了 AI Core 二进制先链接成 Fatbin，再与 Host 二进制合并的流程。在本例中，Host 链接器处理的是外层目标文件。设备机器码作为内嵌数据保留下来，仍有自己的代码节、数据节和入口符号。

这里需要区分三个对象。外层 ELF 是主机的程序文件，`.aicore_binary` 是外层文件中的一个节，本次从这个节提取的全部字节恰好构成一份完整的 Device ELF。Fatbin 描述的封装过程可以通过这些产物来核对。仅凭最终文件不能还原编译器内部生成了哪些临时文件，也不能认定所有 Fatbin 都采用这种布局。

[本次构建](../../lab/hello_world/report/npu-build-hello-world-analysis.md) 使用 CANN 9.1.0，主机是 AArch64。[CMake 配置](../../lab/hello_world/src/CMakeLists.txt) 将这个源文件按 ASC 语言处理，实际编译命令用 `--npu-arch=dav-2201` 指定设备目标。这个参数说明编译面向的架构，实验没有记录真机的具体型号。

## 编译到哪一步，两侧代码已经放在一起？

从最终的 `demo` 往前查一层。毕昇第一次调用生成 `hello_world.cpp.o`，第二次调用将它链接成 `demo`。检查第一步的输出，就能在同一个目标文件里找到两份代码。

| 在哪里查找 | 观察到什么 | 能判断什么 |
| --- | --- | --- |
| 外层目标文件的 `.text` | `main` 和 64 字节的 `hello_world` | Host 侧也有同名函数 |
| 从 `.aicore_binary` 提取的内层 ELF | 独立的 `.text`、Kernel 元数据和 2160 字节的 `hello_world()` | 可以把内层代码与源码中的 Kernel 对应起来 |

因此，判断一个符号属于哪一侧时，要先确认正在查看哪份 ELF。只在外层找到同名函数，还不能认定那段指令就是设备执行的核函数。

辨认内层 ELF 时，节名只提供查找线索。这次在节起点观察到 ELF 魔数 `7f 45 4c 46`，按节表的文件偏移和长度提取后，`readelf` 还能解析独立的文件头、节表和符号表。内层的 `.ascend.meta._Z11hello_worldv` 和 `hello_world()` 把它与本次 Kernel 联系起来。GNU readelf 2.42 对内层机器类型只显示 `<unknown>: 0x1029`，`dav-2201` 来自编译命令。

Host 侧的 `fatbinDataPtr` 指向这份 ELF 的起点，`fatbinDataLength` 记录它的总长度。下面只列出与本次分析有关的部分，内外层偏移分别从各自的 ELF 文件头算起。

```text
hello_world.cpp.o                         外层 AArch64 ELF
├── .text                                 Host 指令，包括 main 和 hello_world
├── .data                                 fatbinDataPtr、fatbinDataLength
└── .aicore_binary                        外层偏移 0x700，长度 7152 字节
    └── 设备 ELF
        ├── .text                         内层偏移 0xe8，长度 2160 字节
        ├── .rodata
        ├── .ascend.meta._Z11hello_worldv
        └── .symtab
```

因此，在这份 `.o` 中直接读取设备代码节的开头，要定位到 `0x700 + 0xe8 = 0x7e8`。Host 交给装载接口的范围从 `0x700` 对应的 ELF 头开始，覆盖整份设备程序。后续[比对 SIM 指令](execution_modes.md#怎样确认模型记录的是这份内嵌代码)时，用的则是提取后内层 `.text` 的起点。

这次观察能确定设备程序在最终链接前就已嵌入目标文件。其他工具链或构建配置采用什么节名、包含多少设备映像，仍要检查各自的产物。

## 设备程序换了位置，Host 怎样找到它？

从 `.o` 和 `demo` 分别提取 `.aicore_binary`，两份内容逐字节一致，文件偏移却从 `0x700` 变成了 `0x32f00`。要理解链接改变了什么，可以沿着 Host 侧的 `fatbinDataPtr` 一直追到装载时。

| 阶段 | 指针如何指向设备程序 |
| --- | --- |
| 可重定位目标文件 `.o` | 指针所在的 8 字节为零。`.rela.data` 中的 `R_AARCH64_ABS64` 指定要引用 `.aicore_binary` 的起点。 |
| 链接后的 `demo` | 外层成为位置无关可执行文件（PIE）。设备程序的链接虚拟地址是 `0x62f00`，指针位置是 `0x62e48`。动态重定位记录把两者关联起来。 |
| Host 进程装载时 | 设装载偏移为 `B`。按 `R_AARCH64_RELATIVE` 的规则推导，动态链接器应在 `B + 0x62e48` 写入 `B + 0x62f00`。本次没有读取进程内存。 |

这两个地址可以通过 ELF 的程序头联系起来。`.aicore_binary` 和保存指针的 `.data` 都落在同一个可读写的 `PT_LOAD` 段内。装载器按段把文件内容映射到 Host 进程的虚拟地址空间，动态链接器再按重定位记录填入指针。提取设备 ELF 时用文件偏移 `0x32f00`，进程访问它时用虚拟地址 `B + 0x62f00`。

## 谁把这段字节交给运行时？

上表的 `B + 0x62f00` 是 **Host 进程中这段数据的地址**。它能让主机代码读到 ELF 字节，不能直接当作 NPU 上的指令地址。运行时如何获得这段数据，可以从生成的注册代码中核对。

对照 [NPU 目标文件的符号和重定位](../../lab/hello_world/report/npu-build-hello-world-analysis.md#52-目标文件中的符号位置)与[三模式实验的 Host 反汇编](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#43-sim-与-npu-的内核发射及注册调用)，可以把文件中的引用和读取它们的指令对应起来。下表使用 AArch64 **目标文件**的节内偏移，完整反汇编见该实验生成的 `npu-build-extra/object-disasm.log`。

| 静态证据 | 对应关系 |
| --- | --- |
| `.init_array` 的重定位目标是 `.text + 0x668` | 此处是 `cceModuleCtor`，它跳转到 `__cce_rtLinkedDevBinaryEagerRegister` |
| 注册分支中，`0x170` 处的 `ldr x0` 引用 `.data + 0x8`，`0x178` 处的 `ldr x1` 引用 `.data + 0x10` | 这两个位置分别是符号表中的 `fatbinDataPtr` 和 `fatbinDataLength` |
| `0x184` 处调用 `BishengDevBinaryEagerRegister` | 该函数保留这两个参数，并在 `0x78` 处调用 `aclrtBinaryLoadFromData` |

本地 CANN 9.1.0 的 `include/acl/acl_rt.h` 将这个接口的前两个参数声明为二进制数据指针和字节长度，输出参数为二进制句柄。至此，节表、符号表、重定位和调用点都指向同一段数据。静态分析能定位装载接口及其输入，尚未观测注册分支实际何时执行、设备侧何时收到程序，或设备最终把代码放在哪里。

发射一次任务是另一项操作。Host 侧要找到要调用的函数，再指定此次任务的 Block 数、参数和 Stream。两组调用的区别见 [Host 与 Device 的分工](host_and_device.md)。[CPU 模式](execution_modes.md)也保留了设备映像和装载相关代码，但本例打印时执行的是本机函数。

## 与 CUDA fatbinary 可以类比到哪里？

两套工具链都能把面向设备的代码随 Host 程序交付，由运行时取得可用的设备程序。下表的 Ascend C 一列来自本次实验，CUDA 一列依据 NVIDIA 文档，未在本项目中构建或运行 CUDA 对照程序。

| 比较项 | Ascend C Hello World | CUDA |
| --- | --- | --- |
| Host 产物 | 编译生成的 `.o` 已包含设备 ELF，最终链接保留其字节 | `nvcc` 将 fatbinary 嵌入 Host 目标文件 |
| 设备代码形式 | 从 `.aicore_binary` 提取出一份面向本次目标的 ELF | fatbinary 可包含面向具体 GPU 架构的 cubin，也可以包含 PTX 等中间代码 |
| 运行时处理 | 在 Host 注册路径中找到二进制地址、长度和装载接口 | 运行时取得适合当前 GPU 的映像，必要时驱动可将兼容的 PTX 即时编译成目标代码 |
| 检查方式 | 从外层节表定位字节范围，提取后用 `readelf` 检查内层 ELF | `cuobjdump -lelf` 列出 cubin，`-lptx` 列出 PTX，`-xelf all` 提取 cubin |

CUDA 的多架构映像与即时编译见 [NVCC 编译流程及 Fatbinaries](https://docs.nvidia.com/cuda/cuda-compiler-driver-nvcc/index.html)，工具选项见 [CUDA Binary Utilities](https://docs.nvidia.com/cuda/cuda-binary-utilities/index.html)。类比限于设备代码的封装与交付。没有证据表明两者二进制格式兼容，也不能由本次 Ascend C 文件中的另一个节 `__aicore_rel_binary` 推断存在第二种架构的映像或类似 PTX 的回退机制。

## 换一份产物时怎样复核？

1. **定位。** 用 `readelf -h -SW` 核对外层架构、候选节的文件偏移与长度。提取时用 `Off`，不要把链接虚拟地址当作文件偏移。
2. **辨认。** 按实际格式检查提取结果。能解析为 ELF 时，核对独立的节表、内核元数据、函数名和代码范围。只有节名或文件头魔数时，证据还不够。
3. **比较。** 对目标文件和可执行文件分别提取，用 `cmp` 验证内容是否改变。长度相等只能说明大小相同。
4. **追踪引用。** 用 `readelf -WsC`、`readelf -Wr` 和 `llvm-objdump -drC` 确认指针、长度和读取它们的调用点。要证明某次任务使用了哪份程序，还需结合运行环境、任务记录或指令轨迹。

完整取证见 [NPU 构建与产物分析](../../lab/hello_world/report/npu-build-hello-world-analysis.md) 第 3 至 7 节。ELF、重定位与进程装载的基础实验见[编译、链接与装载](../../lab/compile_link_load/README.md)。
