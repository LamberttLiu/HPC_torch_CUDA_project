---
series: AI Kernel 101：从 Hello World 到 FlashAttention
article_id: 01-hello-world
title: 一个 Hello World，究竟是怎样运行在昇腾 NPU 上的？？
aliases:
  - 从一句 Hello World 开始，拆解昇腾 NPU 的编译与执行过程
  - 没有昇腾 NPU，能跑通一个 Kernel 程序吗？
writing_status: 初稿完成，配图已完成，待发布审核
publication_status: 未发布
to_do_list:
  - 本篇只追踪 CANN 9.1.0、dav-2201 下 Hello World 的构建和功能执行。lab/hello_world/report/ 下的 NPU 构建报告与三模式对比报告已覆盖所需证据，无需新增实验。
  - 逐节对照实验报告，核对正文和图注中的技术结论、关键数据及适用范围。
  - 通读全文，统一术语，精简重复表述，检查段落衔接。
  - 核对外部链接、引用内容和资料版本，查证图 3 参考素材 cuda_streams.png 的作者、原始链接及许可。
  - 在手机上预览六张插图、公式和代码，检查缩放后的可读性。
  - 发布前检查目标平台的排版、图片显示和链接跳转，确认未泄露私密信息。
start_time: 2026-11-01
last_edit_time: 2026-12-23
description: 从无卡电脑和云端真机上相同的八行打印出发，在 AArch64 程序中找到 Device ELF，沿着 Host 的发射与同步调用，辨认 CPU、SIM 和 NPU 各自执行的代码。
---

> 没有昇腾 NPU 的电脑，也能打印出和真机一样的 Hello World。但相同的输出，意味着执行了相同的机器指令吗？本文从一个简单的 Ascend C 程序出发，拆解编译产物，追踪 Kernel 的提交与执行过程，比较 CPU 调试、SIM 仿真和 NPU 真机三种运行路径。


刚开始学习 Ascend C 时，和很多人一样，运行了官方提供的 Hello World 示例，看到终端打印出预期的结果以后，很自然地就进入了下一个算子的学习。直到后来，我尝试在一台没有昇腾硬件的个人电脑上重新运行这个程序，才开始认真思考一个问题——**没有昇腾 NPU，能跑通一个 Kernel 程序吗****？

答案是可以的。在一台没有昇腾 NPU 硬件的电脑上，在 WSL 的 Linux 环境里分别用 CPU 调试和 SIM 仿真两种模式，跑通了 Ascend C 的最小 Kernel: Hello World。两份运行日志里都有这样一行输出。

```text
[Block (0/8)]: Hello World!!!
```

把相同的程序放到 云端 NPU 真机运行，检查日志，也能找到这句输出。去掉调试工具加上的前缀，按编号排好，三份日志里的 Hello World 从 0 到 7，一行不差。

这反倒引出了第二个问题。**本地和真机打印出同一句话，背后运行的是同一段机器代码吗？**

要弄清楚这件事，先看云上昇腾真机上发生了什么。程序完成编译构建，输出的二进制文件  `demo` ，在 Linux 终端里的只是用 `file` 一查，它是给 ARM 处理器运行的。那么 NPU 执行的代码藏在哪里？又是谁怎样把这句打印交给了它？

# 一、一个最简单的程序，为什么需要两种处理器？

平常用 C 写 Hello World，在 `main()` 里调用一次 `printf` 就够了。Host CPU 执行到这里，按格式输出一行文字。如果只想看到这行字，当然用不着 NPU。

这次我们想让 **NPU 上的每个逻辑任务自己报出编号**。为此，[样例源码](../../lab/hello_world/src/hello_world.cpp)把打印放进了另一个函数，`main()` 负责启动它。把相隔几十行的两处代码放在一起看，差别就在函数名前面和后面的几个符号里。

```cpp
// 核函数定义
__global__ __vector__ void hello_world()
{
    printf("[Block (%ld/%ld)]: Hello World!!!\n",
           AscendC::GetBlockIdx(), AscendC::GetBlockNum());
}

// main() 中，创建 stream 之后
hello_world<<<8, 0, stream>>>();
```

在这次真机运行中，执行 `main()` 的主机 CPU 一侧称为 **Host**，接收任务的昇腾 NPU 一侧称为 **Device**。交给 Device 执行的函数叫作**核函数（Kernel）**。这里的 `__global__` 标出核函数入口，`__vector__` 指定由向量核执行这个 Kernel。

先看最后一行。如果 `hello_world` 是一个普通的 C++ 函数，CPU 可以直接转去执行函数体。现在要把任务交给另一种处理器，Host 还得说明这次要启动多少份工作，把它们排到哪里。读这个例子，先看 `<<< >>>` 里的第一项和最后一项。

- `8` 指定这次启动包含 8 个逻辑任务，称为 **Block**。每个 Block 都执行同一份核函数，`GetBlockIdx()` 给出自己的编号，`GetBlockNum()` 给出本次的总数。于是编号为 0 的 Block 打印出开头那行里的 `0/8`。
- `stream` 指定这次任务所在的**流（Stream）**。Host 可以把任务按顺序提交到同一条流里，稍后再等这条流里的工作完成。这里只有一次 Kernel 启动。

![Host 提交 Kernel 与一般算子的内存传输路径](../assets/figures/gen/01-fig1-cpu-npu-dataflow.png)

*图 1　虚线表示 Host 提交任务，内存之间的实线表示一般算子的张量传输。本例没有输入输出张量。图中以耦合架构为例，N 是最后一个 AI Core 的编号。代码中的 8 个逻辑 Block 仅为方便理解。*

现在有了一个具体的矛盾。两段代码写在同一个 `.cpp` 文件里，一段要让 CPU 看得懂，一段要让 NPU 看得懂。两种处理器用的指令集不同，为什么构建之后只要启动一个 `demo`？

# 二、一份源码，最终生成了什么？

这一节不展开 ELF 格式百科，只顺着构建产物追清两件事：**Device 代码藏在哪里，以及 Host 进程启动后怎样找到它。**

## 先看 Linux 启动的那个文件

编译一个普通 C 程序时，可以先用 `gcc -c` 把源文件编译成可重定位目标文件（object file）`.o`，再把目标文件和所需的库链接成可执行程序。沿着这个过程找 Ascend C 的构建产物，也能找到熟悉的两步。

[云端构建日志](../../lab/hello_world/report/npu-build-hello-world-analysis.md#12-编译与链接)里，毕昇编译器第一次把 `hello_world.cpp` 编译成 `hello_world.cpp.o`，第二次把这个目标文件链接成 `demo`。有个容易忽略的细节：[CMake 配置](../../lab/hello_world/src/CMakeLists.txt)把后缀为 `.cpp` 的源文件指定为 `LANGUAGE ASC`，实际编译命令里也有 `--asc-aicore-lang` 和 `--npu-arch=dav-2201`。工具链在处理这份源码时，已经知道 Device 侧要面向哪种架构。

可到了最后一步，检查 `demo` 的文件头，看到的仍然是 Host 的架构。下面摘出 [`readelf -h` 的两个字段](../../lab/hello_world/report/npu-build-hello-world-analysis.md#41-elf-文件类型)。

```text
Type:                              DYN (Position-Independent Executable file)
Machine:                           AArch64
```

ELF 是 Linux 中常用的目标文件和可执行文件格式。它的文件头说明这份文件的类型、面向的机器等信息。这里的 `AArch64` 对应云端 Host 的 64 位 ARM 指令集。再结合动态信息里的 `PIE` 标志，可以确认这是一个位置无关可执行文件（PIE），装入进程时可以有不同的起始地址。

文件头回答了 Linux 要启动什么程序。至于这个程序随身带了什么，还得往文件里面看。

## 在一个 ELF 里找到另一个 ELF

如果只检查最终的 `demo`，就算找到了 Device 代码，仍然不知道它是什么时候放进去的。于是我们往前退一步，先查**还没交给 Host 链接器的 `hello_world.cpp.o`**。

ELF 里不同用途的内容分放在不同的节（Section）中。`.text` 通常存放指令，`.data` 存放已初始化的可写数据。想知道还有哪些节，可以用 `readelf -W -S` 查看节表。下面这条记录值得注意：

```text
[Nr] Name              Type       Address          Off    Size
[ 3] .aicore_binary    PROGBITS   0000000000000000 000700 001bf0
```

节名里的 `aicore` 提供了线索，真正能帮我们取出这段内容的是后两列。`Off` 表示从文件开头数到哪里，`Size` 表示从这里开始取多少字节。这两个数以十六进制显示，所以从 `0x700` 开始，取出 `0x1bf0`，也就是 7152 字节。

取出来的头四个字节是 `7f 45 4c 46`，恰好是 ELF 文件开头的魔数（magic number）。把这段内容单独存成文件，再交给 `readelf`，它居然又能读出一套文件头、节表和符号表。里面有自己的 `.text`，还有一项与核函数对应的元数据 `.ascend.meta._Z11hello_worldv`。

这时再去查函数名，就会碰到两个看起来很像的结果。符号表把函数名和它所在的节、位置、大小联系起来。把[外层目标文件](../../lab/hello_world/report/npu-build-hello-world-analysis.md#52-目标文件中的符号位置)和[提取出的内层文件](../../lab/hello_world/report/npu-build-hello-world-analysis.md#72-内层-elf-与两侧的-hello_world-符号)并排看，区别就清楚了。

| 在哪份 ELF 里查 | 函数符号 | 所在位置 | 函数大小 |
| --- | --- | --- | ---: |
| 外层 AArch64 目标文件 | `hello_world` | 外层 `.text + 0x37c` | 64 字节 |
| 从 `.aicore_binary` 提取的 Device ELF | `hello_world()` | 内层 `.text + 0` | 2160 字节 |

如果查到第一个同名函数就停下，会把 Host 侧的 64 字节当作 NPU 要执行的代码。内层函数从它自己的代码节起点开始，恰好占满这段 2160 字节的 `.text`。余下的空间还装着文件头、只读数据、元数据和其他内容——这也解释了为什么提取出的 Device 程序比核函数本身大得多。

这里还有一个小插曲：实验使用的 GNU readelf 2.42 把内层的机器类型显示为 `<unknown>: 0x1029`。前面说的 `dav-2201` 来自编译命令，它是本次的编译目标。

## 链接之后，哪一部分变了？

用同样的方法检查最终的 `demo`，也能找到 `.aicore_binary`。这一次，它在文件中的位置变了。

| 外层文件 | 节的文件偏移 | 提取长度 |
| --- | ---: | ---: |
| `hello_world.cpp.o` | `0x700` | 7152 字节 |
| `demo` | `0x32f00` | 7152 字节 |

长度相等还可能只是巧合。把两次提取的结果交给 `cmp` [逐字节比较](../../lab/hello_world/report/npu-build-hello-world-analysis.md#71-比较链接前后的字节)，返回值为 0。**Device 程序在 Host 链接前就已经放进了目标文件；这次链接改变了它在外层文件中的位置，7152 字节的内容原样保留。**

这就是本例中 **Fatbin** 封装解决的问题：工具链把 Device 程序打包，让它随 Host 程序一起交付。Linux 可以按 AArch64 程序启动 `demo`，而 Device 程序作为一段数据，保留着自己完整的 ELF 结构。

## Device 程序换了位置，Host 怎样找到它？

假如现在要写一个函数，把内存中的这份 Device 程序交给运行时（runtime），最直接的写法是传入一个指针，再告诉它从这里读多少字节。

在外层目标文件的 `.data` 里，正好能找到这样的两个变量。`fatbinDataLength` 的值已经是 7152，`fatbinDataPtr` 对应的 8 个字节却全是零。难道 Host 拿到的是一个空指针？

答案在[重定位（relocation）记录](../../lab/hello_world/report/npu-build-hello-world-analysis.md#53-data-内容与重定位记录)里。编译目标文件时，最终地址还没确定，工具链可以先记下“这里应当填入 `.aicore_binary` 的起始地址”。等到 `demo` 装入进程，再根据这次的装载位置把地址补齐。

这也解释了为什么不能把文件偏移 `0x32f00` 直接填进指针。我们从磁盘文件里取数据，要从文件开头数；Host 程序运行时读内存，要用进程里的虚拟地址。

在 `demo` 的节表中，同一个节的 `Off` 一栏是 `0x32f00`，`Address` 一栏则是 `0x62f00`。后者是链接时给这个节安排的虚拟地址。设本次装载偏移为 `B`，按 [`demo` 的动态重定位记录](../../lab/hello_world/report/npu-build-hello-world-analysis.md#62-demo-中的指针与长度)推算，指针的值应为 `B + 0x62f00`。这是 Host 进程中 Device ELF 的起点，不是 NPU 执行时的指令地址。

![Host ELF 中的 hello_world 占 64 字节，内嵌的 hello_world() 占 2160 字节。Host 的 .data 通过重定位和长度定位整份 Device ELF](../assets/figures/gen/01-fig2-elf-fatbin-reloc.png)

*图 2　Host 发射任务时取的是外层 `hello_world`（64 字节）的地址，Device 执行的是内层 `hello_world()`（2160 字节）。两份文件中的 `fatbinDataPtr` 都是零。红色虚线指向重定位目标，灰色双向箭头标出 `fatbinDataLength` 覆盖的整份 Device ELF（7152 字节）。图中仅选取部分内容，未按比例绘制。*

到这里，开头那个看起来矛盾的现象就解释通了：我们只启动了一个 Host 程序，它里面已经带着另一种处理器要用的代码。可文件放在那里，一行 Hello World 也不会自己打印出来。接下来回到 `main()`，看这份程序怎样被用起来。

# 三、得到可执行文件之后，Kernel 是怎样运行的？

## 先找到程序，再提交一次任务

Linux 启动 `demo`，把程序中需要装载的部分映射到 Host 进程。进入 `main()` 后，样例依次调用昇腾提供的 ACL 接口：用 `aclInit` 初始化运行环境，用 `aclrtSetDevice(0)` 选择 Device，再用 `aclrtCreateStream` 创建一条流。接下来就是我们一直在看的那一行：

```cpp
hello_world<<<8, 0, stream>>>();
```

这里有个缺口。刚才花了不少工夫才找到 Device 程序的地址和长度，可是从头到尾读一遍 `main()`，里面既没有 `fatbinDataPtr`，也没有 `fatbinDataLength`。谁去读了这两个变量？

答案藏在编译生成的启动流程里。用 `llvm-objdump` 把机器指令翻译成汇编，对照符号和重定位记录可以看到：编译器在幕后生成了一个模块初始化函数（`cceModuleCtor`），并把它挂进了 ELF 的 `.init_array` 节。Linux 进程在进入 `main()` 之前，会自动执行 `.init_array` 里的函数，顺着注册分支读出 `fatbinDataPtr` 和 `fatbinDataLength`，提前把整份 Device 程序交给运行时装载。

把**启动前的注册装载**和 **`main()` 里的单次发射**并排看，两者的分工就很清楚了：

| 要解决的问题 | 在这份 Host 代码里找到了什么 |
| --- | --- |
| 运行时怎样拿到整份 Device 程序？ | `.init_array` 触发的初始化函数进入注册分支，读出 `fatbinDataPtr` 和 `fatbinDataLength`，经注册函数传给 `aclrtBinaryLoadFromData`。 |
| 这次启动要执行哪个函数？ | `main` 取得外层 `hello_world` 的地址，设置 Block 数 8，调用 `__cce_rtKernelEagerLaunch`。沿正常分支能找到查找函数和发射任务的调用。 |

[构建、封装与装载](../../knowledge/heterogeneous_execution/build_and_load.md)把前面找到的 7152 字节和装载流程完整串了起来。[发射点的反汇编](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#43-sim-与-npu-的内核发射及注册调用)也解开了另一个疑问：外层那个同名函数的地址确实在发射点出现了，接下来 Host 调用的是运行时的发射函数，CPU 不需要跳进内层的 2160 字节去执行 NPU 指令。

把“装载程序”和“提交任务”分开，还有一个好处。假设接着再发射一次同样的 Kernel，把 Block 数改成 4，变的是这次任务的分工；核函数里读取编号和打印的逻辑完全可以沿用。程序描述要做什么，每次发射再给出这一轮的参数、Block 数和 Stream。

## 启动调用返回，Host 就可以收尾了吗？

回到真机日志。有两行提示几乎挨在一起，第一行是样例自己打印的，第二行来自对同步接口返回值的检查。

```text
[HOST] Kernel launch call returned; waiting for Stream completion.
[HOST][OK] aclrtSynchronizeStream: ret=0
```

第一行只能说明 Host 已经执行到了启动语句的下一行。按通常的异步提交方式，Host 此时可以继续执行自己的代码，Device 上的任务可能还在运行。样例接下来就调用了 `aclrtSynchronizeStream(stream)`：如果任务还没完成，Host 会在这里等；如果任务已经完成，就不必再等这项工作。

第二行里的 `ret=0` 表示[流同步](../../knowledge/heterogeneous_execution/host_and_device.md)成功返回。到这个位置，Host 才能据此确认之前提交到**这条流**的任务已经完成。若程序还有其他独立的流，这次同步并没有替它们作保证。样例随后销毁流、重置 Device 并结束 ACL 环境。

![Host 启动调用返回后等待流同步，Device 完成核函数执行，随后流同步成功返回](../assets/figures/gen/01-fig3-host-kernel.png)

*图 3　启动调用返回（①）时，Kernel 可能仍在执行。图中，Device 在 Host 等待期间完成了这次 Kernel（②）。流同步成功返回（③，`ret=0`）后，Host 才能据此确认这条流上此前提交的任务已完成。条长不代表实测耗时，8 个逻辑 Block 的排列不表示执行顺序或物理核映射。*

## 为什么流都销毁了，才看见 Hello World？

把刚才那两行日志再往下读几行，会看到一个有些反直觉的顺序。下面是[云端手动运行](../../lab/hello_world/report/npu-build-hello-world-analysis.md#21-手动执行)中连续的四行。

```text
[HOST][OK] aclrtSynchronizeStream: ret=0
[HOST][OK] aclrtDestroyStream: ret=0
[AIV Block 4/8] [Block (4/8)]: Hello World!!!
[AIV Block 5/8] [Block (5/8)]: Hello World!!!
```

如果把每行文字出现的时刻当成那条语句执行的时刻，似乎流销毁之后，Block 4 才开始打印。可 Device 侧执行到 `printf` 和 Host 终端看到文字是两件事，流同步保证的是前面提交的任务已经完成。这里只有终端收到的文本，没有 Device 执行打印指令的时间戳。

换一次运行，顺序还会变。手动运行先看到 4 至 7，再看到 0 至 3；脚本运行先看到 0，最后看到 7。两次都能数齐八个编号。要检查任务有没有完成，可以查同步结果；要检查每个 Block 有没有走到打印处，可以数编号；至于哪个物理核最先开始工作，这两份日志都回答不了。

# 四、没有 NPU，为什么也能看到 Hello World？

## 先看一次没有打印的运行

既然 Device 程序已经装进了 `demo`，在没有 NPU 的电脑上也按真机模式构建，直接运行会怎样？

在[先前的无卡对照测试](https://github.com/LamberttLiu/ai-kernel-101/blob/091c84ab9137454d8704c84e41a246925e4be130/lab/hello_world/reports/wsl-report.md#lab01-neg)中（同样使用 CANN 9.1.0），在 WSL2 里选择 `npu` 模式，构建成功，生成了适合本地 Host 的 `demo`。一运行，程序就停在了初始化这一步。

```text
[HOST][ERROR] aclInit: ret=500000
process_exit=1
```

`500000` 是这次 `aclInit` 的返回码，`1` 来自 `main()` 里初始化失败时执行的 `return 1`。程序连选择 Device 那一步都没走到，自然看不到 Kernel 打印。

开头本地能打印的两次运行，分别选了 `cpu` 和 `sim` 重新构建。它们和云端的程序都叫 `demo`。现在把[三次构建与运行记录](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md)放在一起，顺着相同的启动语句各走一遍。

![同一份源码分别构建三个 demo。CPU 调用本机函数，SIM 由 Host 上的仿真模型执行 Device 指令，NPU 由物理芯片执行 Device 指令](../assets/figures/gen/01-fig4-run-paths.png)

*图 4　从三个 `demo` 中的蓝色区域沿箭头往下看，就能看出谁执行了打印逻辑。CPU 模式调用 Host 本机函数。SIM 和 NPU 模式带着相同的 Device ELF，分别由 Host 上的仿真模型和物理 NPU 执行其中的指令。图中的架构和字节数来自本次实验（CANN 9.1.0，`dav-2201`）。底部列出各模式的用途，本篇只检查了功能和执行路径。*

## CPU 调试也带着一份 Device 程序

读完第二节，很容易想到一个区分模式的办法：去找 `.aicore_binary`，有这个节的就是 Device 版本，没有的就是 CPU 版本。

实际一查，[三份程序都有这个节](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#32-内嵌二进制的提取和比较)。从 CPU 版里还能提取出一份完整的 Device ELF，足有 128376 字节，比真机版里的 7152 字节大得多。怎么判断这次打印究竟用到了哪份代码？

还是看 `main()` 执行到启动语句时，把函数地址交给了谁。

CPU 版本在编译和链接时都使用了 `--run-mode=cpu`，链接了 CPU 调试库。在[这份程序的发射点](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#41-cpu-模式的本机函数调用)，`main` 把一个函数指针（function pointer）和数字 8 交给了 `RunKernelFunctionOnCpu`。顺着指针找到的 `hello_world()` 就在外层 x86-64 程序里，它会读取 Block 信息，最后跳到本机的 `printf`。

调试库的实现也能和日志对上：父进程创建子进程，子进程通过刚才那个指针调用函数，父进程等待它们退出。本次日志里有 8 个子进程的退出记录，全部八行 Hello World 都出现在 Host 提示启动调用返回之前。拿这次 CPU 调试的先后顺序去推测真机上的异步执行，就会得出错误的判断。

那 `main()` 里的 Device 选择、流同步为什么也能成功？这份 CPU 程序还链接了 `libcpudebug_acl_stub.so`。调试环境用桩函数（stub）替代部分 ACL 操作，让 Host 代码在没有物理 NPU 时也能往下走。因此，即便日志里出现了 `aclrtSetDevice: ret=0`，也不能据此认定程序访问了真机。

现在可以确认，打印用到了 Host 上的函数。而且[八份调试检查日志](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#42-cpu-模式的二进制引用与调试日志)都报告 `set_ffts_base_addr` 不受支持。可见，即使打印完全符合预期，也要留意调试环境覆盖了哪些操作。

## SIM 仿真能把运行记录对回文件里的指令

SIM 也运行在这台电脑上。换成 SIM 之后，还能找到刚才那个调用本机函数的过程吗？

在 SIM 和 NPU 两份目标文件中，发射点都调用了第三节见过的 `__cce_rtKernelEagerLaunch`。更有意思的是，把它们各自带着的 Device ELF 取出来，用 `cmp` 再比较一次，**两份 7152 字节的 Device 程序逐字节一致**。这次比较跨越了两台机器，外层程序一个面向 x86-64，一个面向 AArch64。

两条路径的分歧在链接时就能看出来。SIM 的[动态依赖](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#31-外层-elf-类型与直接依赖)里多了 `libruntime_camodel.so` 和 `libnpu_drv_camodel.so`。运行时，Host 上的仿真模型启动，记录了一项包含 8 个 Block 的 AIV 向量任务，最终正常停止。云端则由物理 NPU 执行任务。

模型还留下了指令日志。前面我们只能说 Device ELF 藏在文件里，现在终于可以反过来问一句：**模型记录下来的指令，能在那份 ELF 里找到吗？**

不必先学会读汇编。拿[前两条记录](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#52-指令地址与内层代码的对应关系)来说，先看程序计数器（PC）和该地址上读到的机器码 `Binary` 就够了。

```text
PC: 0x1154a000   Binary: 0x073a7fc0   MOV_XD_IMM
PC: 0x1154a004   Binary: 0x077b0010   MOVK
```

八份非空日志的首条地址都是 `0x1154a000`。先假设这个地址对应 Device ELF 的代码节起点。第二条地址比它大 4，去文件里也应该往后找 4 个字节。内层节表说 `.text` 从 `0xe8` 开始，所以要找的位置是 `0xe8 + 4 = 0xec`。

从这里读出四个字节 `10 00 7b 07`。这份 ELF 采用小端序，地址最低处的 `10` 是这个数的最低字节。把四个字节读成一个 32 位数，得到 `0x077b0010`，和日志第二行对上了。

![SIM 日志中 PC 为 0x1154a004 的 MOVK 指令对应 Device ELF 文件偏移 0xec，四个字节 10 00 7b 07 按小端序读为 0x077b0010](../assets/figures/gen/01-fig5-sim-pc-elf-mapping.png)

*图 5　假设首条 PC 对应 `obj.bin` 的 `.text` 起点。第二条指令的 PC 增加了 4 字节，文件偏移也从 `0xe8` 增至 `0xec`。沿红色色带看，最低地址处的 `10` 落在读数的最右侧。按小端序读出的 `0x077b0010` 与底部 SIM 日志中 `MOVK` 的 `Binary` 一致。云端未采集真机指令轨迹。*

接着对每条记录都按地址差去找。这样即使程序发生跳转，也能找到它应当对应的位置。八份日志各有 287 条，合计 **2296 条记录全部匹配**。注意，多个 Block 会经过相同的代码位置；把重复地址去掉，2160 字节的代码节里共有 540 个四字节位置，这次实际对上了其中的 287 个。

至此可以回答开头的问题了：CPU 路径直接执行本机函数，SIM 路径由模型模拟执行 Device 指令。这次 SIM 和 NPU 携带的 Device 程序相同，执行它的环境不同。

# 五、打印出 Hello World，究竟证明了什么？

如果只看到一张八行 Hello World 的截图，还不足以判断一次真机验证是否通过——我们还需要对照构建记录（确认模式与运行机器）、上下几行的发射与同步返回值，以及每个编号的出现次数。把这套检查用到[三份脚本日志](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#22-脚本运行结果)上，情况是这样的：

| 模式 | 谁执行了打印逻辑 | 日志中 Block 正文出现的顺序 | Stream 同步返回值 |
| --- | --- | --- | --- |
| CPU | Host 上的调试子进程 | 1、6、3、2、0、4、5、7 | 0 |
| SIM | Host 上的目标仿真模型 | 0、1、2、3、4、5、6、7 | 0 |
| NPU | 云端物理 NPU | 0、1、2、3、4、5、6、7 | 0 |

构建成功，说明相应的程序已经生成；八个编号各出现一次，说明这八个逻辑任务都走到了打印位置；七项 ACL 检查均返回 0，结合各自的环境，可以判断本例在三条路径上都完成了预期的功能检查。

但下面三个问题，仅靠 Hello World 依然答不上来：

- **八个物理核同时工作了吗？** 八个编号来自启动配置。哪怕八行文字紧挨在一起，也没有给出各个物理核执行任务的起止时间。
- **算对了吗？** 我们事先知道应该出现哪些编号，所以能检查打印结果。这里没有输入张量，也没有可与参考值比较的输出张量，还谈不上验证数值计算。
- **跑得快吗？** 这次没有在目标 Device 上为 Kernel 单独计时。仿真模型走过的周期、Host 跑完仿真花的时间，都不能直接当作真机耗时。

以后再遇到一个能跑通的样例，值得先问清楚两件事：**手里的证据能说明这次执行了哪份代码吗？这份代码做的事情，足够检验我们关心的问题吗？**

# 六、当 Hello World 变成一次向量加法

沿用刚才的 8 个 Block，把打印换成一个再简单不过的计算：

$$
z_i = x_i + y_i, \qquad 0 \le i < 1000
$$

刚才第 7 号 Block 只要知道自己输出 `[Block (7/8)]`，就能完成全部工作。现在只知道自己排在最后，够不够？

假设每个 Block 最多处理连续的 128 个元素。前七个处理完 $7 \times 128 = 896$ 个，第 7 号就要从下标 896 开始，到 999 结束，只剩 104 个元素。如果仍然照搬前面的长度，就会多处理 24 个。发射语句里的 `8` 没有替我们解决这个问题。

![1000 个元素分给 8 个逻辑 Block。Block 7 将下标 896 到 999 的 104 对输入逐项相加并写回结果，红线右侧的 24 个位置越界](../assets/figures/gen/01-fig6-vector-add-tail.png)

*图 6　上方标出 8 个逻辑 Block 各自负责的下标范围。下方沿同一列往下看，Block 7 搬入 `x` 和 `y` 中下标相同的两个元素，相加后把结果写回 `z` 的同一位置。红线左侧有 104 对有效输入，右侧的 24 个位置已越界，不能读写。图中只示意数据切分与搬运，未执行向量加实验。*

即使分好了工，这 104 对输入又在哪里？假设数据最初在 Host 内存里，结果最后也要交给 Host 检查。Host 需要准备 Device 缓冲区，安排输入传输；轮到第 7 号 Block 时，它要怎样把自己负责的那段数据送到计算单元，又怎样写回结果？等到 Host 要逐项核对答案时，还得确认结果已经拷回。

前面找到的 7152 字节装着 Hello World 的 Device 程序。换成向量加，除了要装载新的核函数，每次启动还得准备这次要算的两组输入。**把程序交给 Device 之后，怎样把数据送到计算单元？**

向量加里，算完一个位置就可以接着算下一个位置；换成矩阵乘法，同一行输入会参与多个输出的计算。要是每算一个结果就把这行数据重新搬一遍，代价有多大？硬件又能怎样帮我们把已经搬进来的数据多用几次？

[第 02 篇](hardware-dataflow.md)先打开 NPU 内部，看看 Vector、Cube、存储和搬运资源各自做什么。[第 03 篇](vector-add.md)再回到向量加，沿着输入搬入、局部计算、结果写回和参考值校验，走完一次真正的计算。

---

## 实验环境与边界说明

- **环境与样本范围**：本文构建与运行记录均使用 CANN 9.1.0，编译目标为 `dav-2201`。本地 CPU 和 SIM 模式运行在 x86-64 的 WSL2 环境下，云端 NPU 运行在 AArch64 Host 上，实际 NPU 型号未记录。文中的节名、编译器生成符号和字节布局仅代表本次样例，不同 CANN 版本或构建配置可能采用不同的 Fatbin 组织方式。
- **静态分析与未验证范围**：文中装载后的 Host 指针值（`B + 0x62f00`）由重定位记录推导得出，未读取运行中进程的内存；注册分支的实际触发时刻、Device 最终装载地址以及 CPU 桩库对内嵌 Device ELF 的具体处理过程均未动态跟踪；云端未采集真机指令轨迹，也未进行 Kernel 单独计时。无卡 `npu` 模式失败测试中，单凭返回码 `500000` 也不能把原因唯一归结为缺少物理硬件。
- **复核与扩展阅读**：动手复核可从 [Hello World 源码](../../lab/hello_world/src/hello_world.cpp)和 [CPU](../../lab/hello_world/cpu-build.sh)、[SIM](../../lab/hello_world/sim-build.sh)、[NPU](../../lab/hello_world/npu-build.sh) 三份构建脚本开始。[NPU 实验报告](../../lab/hello_world/report/npu-build-hello-world-analysis.md)第 3 至 7 节保留了从节表提取 Device ELF、追踪指针和比对字节的过程；[三模式实验报告](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md)第 2 至 5 节可以核对运行日志、发射调用与仿真指令。按问题查阅机制说明，见[异构程序的构建与执行](../../knowledge/heterogeneous_execution/README.md)。
