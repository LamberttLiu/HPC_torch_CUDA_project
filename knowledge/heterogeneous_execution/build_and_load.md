# 异构程序的构建、封装与装载

在 [hello_world.cpp](../../lab/hello_world/src/hello_world.cpp) 里，Host 端的 `main()` 和带 `__global__ __vector__` 标记的核函数写在同一个源文件中。但编译完成后，我们交付运行的只是一个 Host 可执行文件（例如云端构建出的 AArch64 程序 `demo`），它却能在 NPU 上跑起核函数。

要让同一份源码跨过两套指令集顺利运行，工具链和运行时（runtime）需要依次跨过四道关：

```mermaid
flowchart LR
    A["1. 双端编译与封装"] --> B["2. 链接与加载重定位"]
    B --> C["3. main 前自动注册"]
    C --> D["4. 运行时查找与发射"]
```

1. **双端编译与封装**：把源码分别编成 Host 机器码和 Device 机器码，再把 Device 程序打包进 Host 产物一起交付。
2. **链接与加载重定位**：链接和进程加载都会改变数据位置，必须通过重定位接力，确保 Host 始终拿得到 Device 程序的准确地址。
3. **`main` 前自动注册**：用户源码里没有手写“加载 Device 程序”，编译器通过全局初始化钩子，在进入 `main()` 之前把这份字节交给运行时。
4. **运行时查找与发射**：执行到 `<<<...>>>` 时，运行时从已注册的二进制中查找 Kernel 入口并提交任务（详见[Host 与 Device 的分工](host_and_device.md)）。

## 第一关：双端编译与 Fatbin 封装

普通 C++ 编译器只面向一种 CPU 架构生成指令，而 Ascend C 编译器必须同时完成两件事：把控制逻辑编成 Host 可执行指令，把核函数编成面向目标架构（本例为 `--npu-arch=dav-2201`）的 Device 代码。与此同时，还得有一种打包机制，让 Host 在运行时能随手找到这份 Device 程序。

这就是 **Fatbin** 解决的问题：把 Device 代码封装起来，随 Host 程序一起交付。按 [Ascend C 编译说明](https://asc.gitcode.com/guide/programming_guide/compilation_and_execution/operator_compilation/ai_core_operator_compilation.html)描述的流程，AI Core 二进制会先链接成 Fatbin，再与 Host 二进制合并。在我们的云端 NPU 构建中，从最终 `demo` 往前追一层就会发现，毕昇第一次调用生成目标文件（object file）`hello_world.cpp.o` 时，两侧代码就已经装在同一个文件里了。

理解这个文件结构时，我们可以把三个对象清晰分开：外层 ELF 是 Host 程序文件，`.aicore_binary` 是外层文件里的一个自定义节，而从该节提取出的全部字节本身就是一份完整的内层 Device ELF：

```text
hello_world.cpp.o / demo                  外层 Host ELF（本例为 AArch64）
├── .text                                 Host 指令（含 main 与外层 hello_world）
├── .data                                 fatbinDataPtr、fatbinDataLength
└── .aicore_binary                        内嵌的原始字节（本例共 7152 字节）
    └── 内层 Device ELF                   完整的独立 ELF 文件
        ├── .text                         Device 核函数指令（hello_world()）
        ├── .rodata                       只读数据
        ├── .ascend.meta.*                Kernel 元数据
        └── .symtab                       Device 侧符号表
```

拆解这种嵌套产物时，有两个最容易看花眼的地方：

- **同名符号分属两侧。** 本例的外层 `.text` 里有一个 64 字节的 `hello_world`（Host 侧的包装壳），内层 Device ELF 的 `.text` 里也有一个 2160 字节的 `hello_world()`（真正的 Device 核函数）。判断一个符号属于哪一侧，必须先确认自己看的是外层还是内层 ELF。
- **节名只是线索，格式和元数据才是证据。** `.aicore_binary` 开头出现 ELF 魔数（magic number）`7f 45 4c 46`，按节表偏移和长度提取后，工具还能解析出独立的文件头、节表、`hello_world()` 符号和 `.ascend.meta._Z11hello_worldv` 元数据节。注意 GNU readelf 2.42 对内层机器类型只显示 `<unknown>: 0x1029`，具体目标架构 `dav-2201` 来自编译参数。

## 第二关：链接与加载都在搬动位置，Host 怎么找到这段字节？

虽然 `.aicore_binary` 在编译生成 `.o` 时就已经嵌入，但它的位置并不是一成不变的：

1. 静态链接把多个节重新排布成可执行文件 `demo` 时，`.aicore_binary` 的文件偏移从 `0x700` 挪到了 `0x32f00`（内容逐字节完全一致）。
2. `demo` 被编成了位置无关可执行文件（PIE），每次启动时操作系统还会把整个进程映射到随机的加载基址 `B` 上。

既然位置会变，编译器就不能把地址写死。它靠的是**重定位（relocation）**的三步接力，把“Device ELF 在哪”和“它有多长”一路传递到运行时：

| 阶段 | Host 侧怎么记录 Device 二进制的位置？ |
| --- | --- |
| 编译期（`.o`） | 二进制总长度已经确定，直接写入 `.data` 里的 `fatbinDataLength`。指针 `fatbinDataPtr` 所在位置先填零占位，同时在 `.rela.data` 中留下一条静态重定位记录，指向 `.aicore_binary` 的起点。 |
| 链接期（`demo`） | 链接器把保存指针的 `.data` 和存放 Device ELF 的 `.aicore_binary` 放进同一个可读写的 `PT_LOAD` 加载段，并把静态重定位改写成一条给动态链接器看的相对重定位记录（`R_AARCH64_RELATIVE`）。 |
| 进程加载期 | 操作系统把各段映射到内存（设基址为 `B`），动态链接器（dynamic linker）按相对重定位规则，在 `fatbinDataPtr` 对应的内存位置填入 `B + .aicore_binary 的链接虚拟地址`。 |

这里也要分清“离线分析文件”和“进程访问内存”两套坐标：从 `demo` 文件里提取 Device ELF 时使用的是文件偏移（`Off`），而程序跑起来以后，Host 代码读到的是映射到虚拟地址空间后的地址。具体节偏移、段映射和重定位条目计算见 [NPU 构建报告第 5–6 节](../../lab/hello_world/report/npu-build-hello-world-analysis.md#5-目标文件中的-device-elf-与-host-引用)。

## 第三关：源码没写装载语句，运行时怎么拿到这段字节？

到这里为止，`fatbinDataPtr` 拿到的只是 **Host 进程内存里一段字节的起始地址**，覆盖整份 Device ELF（包括文件头、代码、数据和 Kernel 元数据）。Host CPU 不能直接跳转到这段字节里执行，必须把它交给昇腾运行时。

可翻看 `hello_world.cpp`，开发者在 `main()` 里只写了 `aclInit()` 和 `hello_world<<<8, 0, stream>>>()`，并没有手写任何“装载 Device 二进制”的调用。这件事其实是编译器帮我们藏在启动阶段自动完成的：

1. **挂进启动钩子。** 编译器生成一个模块初始化函数（本例中名为 `cceModuleCtor`），并把它登记到 ELF 标准的 `.init_array` 节里。Linux 进程启动时，会在进入 `main()` 之前自动执行 `.init_array` 中的函数。
2. **读取指针与长度。** `cceModuleCtor` 跳转到注册路径（`__cce_rtLinkedDevBinaryEagerRegister`），注册分支从 `.data` 取出已经由动态链接器修正好的 `fatbinDataPtr` 和 `fatbinDataLength`。
3. **交给运行时装载。** 注册路径经 `BishengDevBinaryEagerRegister` 调用运行时装载接口（如 CANN 9.1.0 `include/acl/acl_rt.h` 中的 `aclrtBinaryLoadFromData`），把整份 Device ELF 的地址和长度交给运行时，由运行时登记成内部的二进制句柄。

完成这一步后，等程序真正执行到 `main()` 里的 `<<<...>>>` 时，运行时就已经持有了 Device 二进制句柄，只需查到目标核函数入口并提交本次任务即可（注册与发射的分工见[Host 与 Device 的分工](host_and_device.md)）。顺带一提，CPU 模式产物里同样保留了 `.aicore_binary` 和装载相关代码，但本例打印时实际执行的是本机函数（见[三种运行模式的执行路径](execution_modes.md)）。

这一条自动注册调用链的符号表、重定位与反汇编核对记录，见 [NPU 构建报告第 5.2 节](../../lab/hello_world/report/npu-build-hello-world-analysis.md#52-目标文件中的符号位置)与[三模式对比报告第 4.3 节](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#43-sim-与-npu-的内核发射及注册调用)。

## 横向对比：与 CUDA fatbinary 可以类比到哪里？

两套异构工具链都面对同一个工程问题：把面向 Device 编译的代码随 Host 程序一起交付，再由运行时取得可执行的程序映像。

| 比较项 | Ascend C Hello World | CUDA |
| --- | --- | --- |
| Host 产物 | 编译生成的 `.o` 已包含 Device ELF，最终链接保留其字节 | `nvcc` 将 fatbinary 嵌入 Host 目标文件 |
| Device 代码形式 | 从 `.aicore_binary` 提取出一份面向本次目标的 ELF | fatbinary 可包含面向具体 GPU 架构的 `cubin`，也可包含 PTX 等中间代码 |
| 运行时处理 | 在 Host 注册路径中把二进制地址和长度交给装载接口 | 运行时选取适合当前 GPU 的映像，必要时驱动可将兼容的 PTX 即时编译（JIT）成目标代码 |
| 常用检查方式 | 从外层节表定位字节范围，提取后用 `readelf` 检查内层 ELF | `cuobjdump -lelf` 列出 `cubin`，`-lptx` 列出 PTX，`-xelf all` 提取 `cubin` |

这里的类比仅限于“Device 代码如何随 Host 程序封装和交付”。两者的二进制格式并不兼容，我们也不能因为 Ascend C 目标文件里存在另一个节 `__aicore_rel_binary`，就推断它里面一定包含第二种架构的映像或类似 PTX 的回退机制。

## 换一份产物时，通用复核四步法

面对一个新的算子二进制产物，可以沿用下面四步快速核对它的封装与引用关系：

1. **定位。** 用 `readelf -h -SW` 核对外层架构、候选节的文件偏移和长度。提取字节时务必用文件偏移 `Off`，不要误把链接虚拟地址当成文件偏移。
2. **辨认。** 按实际格式解析提取结果。如果能解析为独立 ELF，核对节表、Kernel 元数据、函数符号和代码节范围；仅凭节名或开头魔数还不够充分。
3. **比对。** 对目标文件和最终可执行文件分别提取并运行 `cmp`，确认内容有没有在链接阶段被改动。仅看长度相等不能证明逐字节一致。
4. **追踪引用与执行。** 用 `readelf -WsC`、`readelf -Wr` 和 `llvm-objdump -drC` 确认指针、长度和读取它们的注册调用点。要证明某次运行真正使用了这份代码，还需结合运行环境、任务记录或指令轨迹（参见[比对 SIM 指令](execution_modes.md#怎样确认模型记录的是这份内嵌代码)）。

## 参考资料与实验边界

- **实验依据**：[NPU 构建与产物分析](../../lab/hello_world/report/npu-build-hello-world-analysis.md)（CANN 9.1.0，AArch64 Host，编译目标 `dav-2201`，真机具体型号未记录）、[CMakeLists.txt](../../lab/hello_world/src/CMakeLists.txt)、[CPU、SIM 与 NPU 对比报告](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md)；ELF、重定位与进程装载的基础实验见[编译、链接与装载](../../lab/compile_link_load/README.md)。
- **官方资料**：[Ascend C 编译说明](https://asc.gitcode.com/guide/programming_guide/compilation_and_execution/operator_compilation/ai_core_operator_compilation.html)、[NVCC 编译流程及 Fatbinaries](https://docs.nvidia.com/cuda/cuda-compiler-driver-nvcc/index.html)、[CUDA Binary Utilities](https://docs.nvidia.com/cuda/cuda-binary-utilities/index.html)。
- **适用范围与待验证**：
  - 仅凭最终产物无法还原毕昇内部生成的临时文件，也不能认定所有构建配置或工具链版本都采用相同的节名与单份 ELF 布局。
  - 加载期的 `fatbinDataPtr` 运行时地址由动态重定位规则推导得出，本次实验未读取运行中进程的内存。
  - 静态分析已定位注册路径和装载接口调用，但尚未观测注册分支实际触发的时刻、Device 侧何时收到程序，以及 Device 最终将代码放在何处。
  - CUDA 对比列依据 NVIDIA 官方文档整理，本项目未构建或运行 CUDA 对照程序。

另见 [Host 与 Device 的分工](host_and_device.md) · [三种运行模式的执行路径](execution_modes.md)
