# 异构程序的构建、封装与装载

用 `file` 检查云端构建的 `demo`，看到的是 AArch64 程序。运行它时，NPU 上的 Kernel 却能打印出 Block 编号。**外层 ELF 的架构说明 Host 代码由谁执行。要找 NPU 执行的代码，还得看这个文件里装了什么。**

## 一份源码里的两个执行入口

在 [hello_world.cpp](../../lab/hello_world/src/hello_world.cpp) 中，Host 从 `main()` 开始，初始化 ACL、选择设备并创建 Stream。执行到 `hello_world<<<8, 0, stream>>>()` 时，Host 发起一次包含 8 个逻辑 Block 的任务，随后调用 `aclrtSynchronizeStream` 等待完成。读取 Block 编号和打印的代码写在由 `__global__ __vector__` 标记的核函数中。

对编译工具链来说，这里有两个目标。Host 控制逻辑要能在主机上运行，Kernel 要面向指定的设备架构生成代码。两者还要建立联系，让 Host 在提交任务时有办法找到设备程序。

[本次构建](../../lab/hello_world/report/npu-build-hello-world-analysis.md) 使用 CANN 9.1.0，主机是 AArch64。[CMake 配置](../../lab/hello_world/src/CMakeLists.txt) 将这个源文件按 ASC 语言处理，实际编译命令用 `--npu-arch=dav-2201` 指定设备目标。这个参数说明编译面向的架构，实验没有记录真机的具体型号。

## 编译到哪一步，两侧代码已经放在一起？

从最终的 `demo` 往前查一层。毕昇第一次调用生成 `hello_world.cpp.o`，第二次调用将它链接成 `demo`。检查第一步的输出，就能在同一个目标文件里找到两份代码。

| 在哪里查找 | 观察到什么 | 能判断什么 |
| --- | --- | --- |
| 外层目标文件的 `.text` | `main` 和 64 字节的 `hello_world` | Host 侧也有同名函数 |
| 从 `.aicore_binary` 提取的内层 ELF | 独立的 `.text`、Kernel 元数据和 2160 字节的 `hello_world()` | 可以把内层代码与源码中的 Kernel 对应起来 |

因此，判断一个符号属于哪一侧时，要先确认正在查看哪份 ELF。只在外层找到同名函数，还不能认定那段指令就是设备执行的核函数。

**Fatbin 解决的是设备代码如何随 Host 程序一起交付的问题。** [Ascend C 的编译说明](https://asc.gitcode.com/guide/programming_guide/compilation_and_execution/operator_compilation/ai_core_operator_compilation.html) 描述了将设备二进制封装后与 Host 部分合成的过程。具体到这个样例，从 `.aicore_binary` 中可以直接提取出一份完整的设备 ELF。

Host 侧的 `fatbinDataPtr` 指向这份 ELF 的起点，`fatbinDataLength` 记录它的总长度。为什么长度是 7152 字节，核函数却只有 2160 字节？因为 Host 引用的范围还包含 ELF 头、数据、Kernel 元数据等内容。

这次观察能确定设备程序在最终链接前就已嵌入目标文件。其他工具链或构建配置采用什么节名、包含多少设备映像，仍要检查各自的产物。

## 设备程序换了位置，Host 怎样找到它？

从 `.o` 和 `demo` 分别提取 `.aicore_binary`，两份内容逐字节一致，文件偏移却从 `0x700` 变成了 `0x32f00`。要理解链接改变了什么，可以沿着 Host 侧的 `fatbinDataPtr` 一直追到装载时。

| 阶段 | 指针如何指向设备程序 |
| --- | --- |
| 可重定位目标文件 `.o` | 指针所在的 8 字节为零。`.rela.data` 中的 `R_AARCH64_ABS64` 指定要引用 `.aicore_binary` 的起点。 |
| 链接后的 `demo` | 外层成为位置无关可执行文件（PIE）。设备程序的链接虚拟地址是 `0x62f00`，指针位置是 `0x62e48`。动态重定位记录把两者关联起来。 |
| Host 进程装载时 | 设装载偏移为 `B`。按 `R_AARCH64_RELATIVE` 的规则推导，动态链接器应在 `B + 0x62e48` 写入 `B + 0x62f00`。本次没有读取进程内存。 |

这两个地址可以通过 ELF 的程序头联系起来。`.aicore_binary` 和保存指针的 `.data` 都落在同一个可读写的 `PT_LOAD` 段内。装载器按段把文件内容映射到 Host 进程的虚拟地址空间，动态链接器再按重定位记录填入指针。提取设备 ELF 时用文件偏移 `0x32f00`，进程访问它时用虚拟地址 `B + 0x62f00`。

## 能定位设备程序之后，还能推断到哪一步？

以上推导解释了 Host 进程怎样获得内嵌 ELF 的地址。至于哪段代码读取了这个指针和长度、Runtime 在何时注册并向设备加载程序，静态重定位记录没有给出答案。真机记录中 8 个 Block 各打印一次，Stream 同步成功，能确认本次任务执行到了打印位置，无法据此还原内部加载时序。

换一个 Kernel 分析时，可以沿用同样的顺序。先从实际构建命令确认目标，比较链接前后的产物，再用内层符号和元数据辨认设备代码，最后沿 Host 的引用追踪地址如何形成。需要追问设备端的加载时机时，再查调用点和运行时记录。

完整取证见 [NPU 构建与产物分析](../../lab/hello_world/report/npu-build-hello-world-analysis.md) 第 3 至 7 节。ELF、重定位与进程装载的基础实验见[编译、链接与装载](../../lab/compile_link_load/README.md)。
