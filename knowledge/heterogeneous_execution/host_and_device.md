# 一次异构运算中，Host 和 Device 各做什么？

[Hello World 源码](../../lab/hello_world/src/hello_world.cpp)里，`main()` 和 `hello_world()` 只隔了几十行。真机运行时，主机 CPU 执行 `main()`，NPU 执行核函数，两者使用不同的指令集。执行到 `hello_world<<<8, 0, stream>>>()` 时，CPU 调用运行时提交任务，NPU 从设备程序的入口执行。理解这次跨处理器的调用，需要分清三件事。

- **程序**　设备要执行哪段代码，Host 怎样找到它？
- **任务**　这次执行使用哪些参数，启动多少个逻辑 Block，任务排在哪个 Stream 上？
- **数据与完成条件**　输入何时可用，结果写到哪里，谁可以在什么时候读取或释放它？

程序可以随 Host 可执行文件一起交付。同一份程序可以被发射多次，每次使用不同的参数和数据。把设备映像放进文件，只解决了第一件事的一部分。

## 从一行发射语句到一项设备任务

以 NPU 路径为例。Host 执行 `main()`，初始化 ACL，选择设备并创建 Stream。发射语句中的 `8` 给出逻辑 Block 数，`stream` 指定任务所在的流。这个 Kernel 没有显式的输入输出参数，Block 编号和总数通过 `GetBlockIdx()`、`GetBlockNum()` 取得。

```mermaid
flowchart TD
    A["Host 进程中的设备 ELF 地址和长度"] --> B["运行时装载接口与二进制句柄"]
    B --> C["查找本次要调用的 Kernel"]
    D["Host 发射语句"] --> C
    C --> E["提交任务 · 入口、参数、Block 数、Stream"]
    E --> F["设备执行各逻辑 Block"]
    E --> G["Host 可继续执行后续代码"]
    G --> H["Host 调用流同步接口"]
    F --> I["该流已提交的任务完成"]
    I --> J["同步成功返回"]
    H --> J
```

图中箭头表示依赖关系。任务完成和 Host 进入同步调用没有固定的先后关系。如果调用同步接口时任务已经完成，就无需再等该任务。该图描述常规异步提交过程，未测量本次 Host 和设备的重叠时间。

### 程序入口与调用参数

[二进制分析](build_and_load.md)定位了内嵌 ELF 的地址和长度。[三模式报告中的反汇编](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#43-sim-与-npu-的内核发射及注册调用)则显示，SIM 与 NPU 的 Host 发射点都引用外层 `hello_world`，并调用 `__cce_rtKernelEagerLaunch`。在它的正常分支上能看到 `AscendGetFuncFromBinary` 和 `AscendLaunchKernelWithHostArgs` 两个调用目标。

这两步对应不同的需求。运行时先要能定位设备程序中的函数，再用本次的 Block 数、Stream 和参数发起执行。CANN 9.1.0 的 `include/acl/acl_rt.h` 中，`aclrtBinaryLoadFromData` 接受二进制地址和长度、输出二进制句柄，`aclrtLaunchKernelWithHostArgs` 接受函数句柄、Block 数、Stream 和参数等信息。这里用公开接口说明各类信息的用途。编译器生成的内部符号和具体调用关系以本次产物为准。

### 一个任务与八个 Block

本例的发射语句执行一次，SIM 的任务记录中有一个 AIV 子任务，`block_dim = 8`。同一份核函数对不同 Block 读取到不同编号，因此可以用同一段代码处理不同范围的数据。运行结果里的 `[Block (4/8)]` 表示这次逻辑划分中的编号 4，不能据此识别物理核或判断它是第几个开始执行的 Block。

Stream 约束的是任务之间的次序，Block 编号用于划分一次内核任务内部的工作。即使某次日志恰好按 0 到 7 打印，也不能用编号顺序建立 Block 间的数据依赖。

## 发射返回、同步完成与输出可见

在常规异步执行下，Host 从发射调用返回后可以继续运行。`aclrtSynchronizeStream(stream)` 成功返回，表示此前提交到指定流的任务已经完成。其他流上的独立任务可能仍在运行。接口语义见昇腾的 [Stream 说明](https://www.hiascend.com/doc_center/source/zh/canncommercial/900/programug/acldevg/runtime_doc_dev_0011.html)和[显式同步说明](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/910beta1/programug/acldevg/runtime_doc_dev_0014.html)。本地 CANN 9.1.0 的 `acl_rt.h` 也注明了流同步的等待范围。

[三份运行日志](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#22-脚本运行结果)恰好展示了把打印当成时间线的风险。SIM 和 NPU 的 Hello World 正文出现在同步成功提示之后。仅凭这两行的相对位置，无法断定 Kernel 在同步之后才执行。内核执行打印语句和 Host 终端收到文本是不同事件。CPU 调试模式中，父进程等待子进程的路径又改变了发射调用的返回行为，不能拿它估计 NPU 的异步程度。

## 有输入输出时，数据依赖怎样改变执行顺序？

Hello World 没有显式的张量参数。下面用 `z[i] = x[i] + y[i]` 推演一个单流、显式拷贝的例子。假设输入起初在 Host，输出最终也由 Host 读取。这里描述依赖关系，未执行向量加实验。

| 顺序  | 操作                   | 需要满足的条件                         |
| --- | -------------------- | ------------------------------- |
| 1   | Host 准备输入和设备缓冲区      | 输入值、元素数和各缓冲区大小已确定               |
| 2   | 将输入从 Host 拷到Device 侧 | 拷贝完成前，Host 保持源数据有效              |
| 3   | 发射向量加 Kernel         | 设备读取已就绪的输入，各 Block 处理各自的索引范围    |
| 4   | 将输出从设备拷回 Host        | 回拷必须在对应结果写完后进行                  |
| 5   | Host 等待回拷完成，检查结果     | 校验前确保 Host 输出可读，最后一次使用完成后再释放缓冲区 |

第 3 步还需要约定如何分工。例如，将 1000 个元素分给 8 个 Block，每块最多处理 128 个元素。编号为 `b` 的 Block 负责半开区间 `[128b, min(128(b+1), 1000))`。前 7 块各处理 128 个元素，最后一块处理 104 个。这个边界由核函数根据元素数和 Block 编号计算，发射语句里的 `8` 只指定 Block 数。

若第 2 至 4 步使用同一普通 Stream 上依次提交的异步操作，流内顺序可以表达这几项依赖。Host 在回拷之后等待该流完成，再读取结果。若把输入拷贝和计算分到两个流，单靠 Host 的调用顺序不能保证输入已就绪，需要在两者之间建立同步依赖。实际采用哪些拷贝接口、内存类型和同步方式，还取决于设备和运行环境。

这也区分了两种常被混在一起的传输。装载设备程序处理的是 Kernel 代码及元数据，向量加的输入拷贝处理的是本次任务的数据。即使设备程序已经可用，新一轮输入仍有自己的准备和完成条件。

另见 [三种运行模式的执行路径](execution_modes.md) · [构建、封装与装载](build_and_load.md)
