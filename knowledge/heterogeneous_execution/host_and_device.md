# 一次异构运算中，Host 和 Device 各做什么？

普通 C++ 函数调用很简单：同一个 CPU 跳进函数体，算完再返回。但在 [hello_world.cpp](../../lab/hello_world/src/hello_world.cpp) 里，`main()` 和核函数 `hello_world()` 虽然只隔了几十行，真机运行时却跨了两套处理器、两种指令集。我们可以把这次协作看成“调度员 + 计算工”：

- **Host（主机 CPU）** 负责当调度员：初始化运行环境、管理内存与 Stream、向 Device 派发任务，并在需要结果时等待完成。
- **Device（NPU）** 负责当计算工：接收任务，按 Device 指令集并行执行核函数。

因为两边不是同一个执行体，一次 `hello_world<<<8, 0, stream>>>()` 背后实际上拆成了三件不同频率的事：

1. **程序（程序级，通常只需装载一次）**　Device 代码随 Host 程序交付，提前交给运行时（runtime）管理。同一份 Device 程序可以被反复发射多次。
2. **任务（调用级，每次 `<<<...>>>` 一次）**　指定这次要运行哪个核函数、启动多少个逻辑 Block、排到哪条 Stream 上，以及传入哪些参数。
3. **数据与完成条件（数据级，每轮计算一次）**　输入数据何时就绪、结果写到哪里、什么时候可以安全读取或释放缓冲区。

分清这三个层次，再看异步执行、Stream 同步和数据依赖，就很容易建立清晰的直觉。

## 一次异步调用的完整时序

以真机 NPU 路径为例。Host 执行 `main()` 时，先初始化 ACL、选定 Device 并创建一条 Stream，然后执行 `hello_world<<<8, 0, stream>>>()`，最后调用 `aclrtSynchronizeStream(stream)` 等待完成。

把“一次性的程序准备”和“单次调用的异步执行”放在同一张时序图里，Host、Ascend Runtime 和 Device 的配合方式如下：

```mermaid
sequenceDiagram
    participant H as Host CPU
    participant R as Ascend Runtime
    participant D as Device NPU

    Note over H,R: 程序准备（通常只需装载一次）
    H->>R: 提交 Device 二进制地址与长度
    R-->>H: 返回二进制句柄

    Note over H,D: 单次调用（每次发射执行一次）
    H->>R: 执行 hello_world<<<8, 0, stream>>>()
    R->>R: 查找核函数入口，打包 Block 数、Stream 与参数
    R->>D: 将任务投入 Stream 执行队列
    R-->>H: 发射调用立即返回

    par 异步并行
        H->>H: 继续执行后续 Host 代码
    and
        D->>D: 并行执行 8 个逻辑 Block
    end

    H->>R: 调用 aclrtSynchronizeStream(stream)
    D-->>R: 该 Stream 上已提交的任务完成
    R-->>H: 同步调用成功返回
```

图中箭头表示逻辑依赖关系。Host 进入 `aclrtSynchronizeStream(stream)` 时，如果 Device 上的任务已经提前算完，同步接口会直接返回，无需再等待。

### 发射语句背后，Host 实际做了哪两步？

写代码时，我们只写了一行 `hello_world<<<8, 0, stream>>>()`；但 Host 并不是直接“跳进” Device 代码，而是把这件事拆成了两步交由运行时完成：

1. **找到要执行的代码（查函数入口）**　程序启动阶段，Device 二进制已经随 Host 程序一并装载进了运行时（具体打包与注册机制见[构建、封装与装载](build_and_load.md)）。发射时，运行时先根据标识从已装载的二进制中拿到目标 Kernel 的函数句柄。
2. **打包本次任务并提交（异步入队）**　拿到函数句柄后，运行时再把本次调用的逻辑 Block 数（`8`）、目标 `stream` 以及核函数参数打包成一项任务，投入 Device 执行队列，随后立即返回给 Host。

从 CANN 公开接口（`include/acl/acl_rt.h`）的设计上也能清楚看到这两层分工：

- 装载接口（如 `aclrtBinaryLoadFromData`）只关心 Device 二进制的地址和长度，负责产出二进制句柄；
- 发射接口（如 `aclrtLaunchKernelWithHostArgs`）则接收函数句柄、Block 数、Stream 和调用参数，负责发起这一次具体执行。

 编译器针对 `<<<...>>>` 生成的内部包装调用，本质上也是在串起这两步（具体反汇编调用链见[三模式对比报告](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#43-sim-与-npu-的内核发射及注册调用)）。

## 一个任务与八个 Block：任务内分工与任务间次序

Hello World 里的发射语句没有显式输入输出参数，`8` 指定的是逻辑 Block 数。在单程序多数据（SPMD）模型下，执行一次 `hello_world<<<8, 0, stream>>>()`，只向 Device 提交 **1 个任务**（在 SIM 仿真记录中对应 1 个 AIV 子任务，`block_dim = 8`），但 Device 会用同一份核函数代码跑出 8 个逻辑 Block。每个 Block 通过 `GetBlockIdx()` 和 `GetBlockNum()` 获取自己的编号和总数，从而各自处理不同的工作范围。

理解这一层时，有两条工程边界最容易混淆，需要牢牢分开：

- **逻辑编号 ≠ 物理核 ≠ 执行顺序。** 输出里的 `[Block (4/8)]` 只代表这次逻辑划分中的第 4 份工作，不能据此认定它跑在 4 号物理核上，也不能说明它是第 4 个启动或完成的 Block。即使某次日志碰巧按 0 到 7 顺序打印，也不能用编号顺序来建立 Block 之间的数据依赖。
- **Stream 管“任务之间”，Block 管“任务之内”。** 同一条普通 Stream 上按顺序提交任务 A 和任务 B，运行时保证两者的先后关系；但同一个任务内部启动的 8 个 Block 之间，并没有固定的执行先后。

## 避坑：发射返回、同步完成与终端可见是三个不同时刻

在常规异步执行模式下，阅读代码和排查日志时，要把下面三个时刻严格区分开：

1. **发射调用返回**　只说明 Host 已经把任务成功投递进运行时的提交队列，不代表 Device 已经算完，甚至不代表 Device 已经开始执行。
2. **`aclrtSynchronizeStream(stream)` 成功返回**　这才真正保证此前提交到**这条指定 Stream** 上的任务已经全部执行完毕。其他 Stream 上的独立任务可能仍在运行。
3. **终端看到 Kernel 的打印输出**　Device 侧执行打印语句，和打印文本刷新回传到 Host 终端，是两个独立的异步事件。在[三份运行日志](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md#22-脚本运行结果)中，SIM 和 NPU 的 Hello World 正文都出现在同步成功提示之后——仅凭这两行的相对位置，并不能断定 Kernel 是在同步之后才执行的。

另外，本地 CPU 调试模式里，父进程会通过 `waitpid` 等待子进程退出，相当于把发射调用改成了同步等待。调试输出虽然方便核对逻辑，但不能拿它的返回时机和日志顺序去估计真机 NPU 的异步行为（详见[三种运行模式的执行路径](execution_modes.md)）。

## 推演到真实算子：加上输入输出与数据依赖

Hello World 不涉及张量输入输出。如果换成真实算子，比如向量加 `z[i] = x[i] + y[i]`，假设输入最初在 Host 内存，计算结果最终也要回传给 Host 校验，就需要把开篇第三件事（数据与完成条件）完整排进流程：

| 顺序 | 操作 | 需要满足的条件 |
| --- | --- | --- |
| 1 | Host 准备输入和 Device 缓冲区 | 输入值、元素总数和各缓冲区大小已确定 |
| 2 | 将输入从 Host 拷到 Device 侧 | 拷贝完成前，Host 须保持源数据有效 |
| 3 | 发射向量加 Kernel | 输入已就绪，各 Block 处理各自负责的索引范围 |
| 4 | 将输出从 Device 拷回 Host | 回拷必须在对应计算结果写完之后进行 |
| 5 | 等待回拷完成，检查并释放资源 | 校验前确保 Host 输出可读，最后一次使用后再释放缓冲区 |

第 3 步还需要约定每个 Block 的分工。例如把 1000 个元素分给 8 个 Block，每块最多处理 128 个元素，那么编号为 `b` 的 Block 负责半开区间 `[128b, min(128(b+1), 1000))`：前 7 块各算 128 个元素，最后一块只算 104 个。需要注意的是，发射语句里的 `8` 只指定启动多少个 Block；具体的起始下标和尾块边界检查，都由核函数内部根据元素总数和 `GetBlockIdx()` 计算得出。

在任务编排上，如果第 2 至第 4 步都是向同一条普通 Stream 依次提交的异步操作，流内顺序就能自动保证“先拷入、再计算、后拷回”，Host 只需在回拷之后调用一次流同步再读取结果。反之，如果把输入拷贝和核函数计算拆到了两条不同的 Stream，单靠 Host 端的调用顺序无法保证输入已经就绪，必须在两条流之间显式建立同步依赖。

到这里也就能清楚地呼应开篇的三层划分：**程序装载**解决的是“Device 代码和元数据怎么交付”，通常一份二进制只需装载一次，即可被多次复用；**张量拷贝**解决的是“本次任务的数据怎么到位”，每一轮新输入都有自己独立的准备、同步和生命周期。

## 参考资料与实验边界

- **官方资料**：昇腾 [Stream 说明](https://www.hiascend.com/doc_center/source/zh/canncommercial/900/programug/acldevg/runtime_doc_dev_0011.html)、[显式同步说明](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/910beta1/programug/acldevg/runtime_doc_dev_0014.html)，以及本地 CANN 9.1.0 的 `include/acl/acl_rt.h`。
- **实验依据**：[hello_world.cpp](../../lab/hello_world/src/hello_world.cpp)、[CPU、SIM 与 NPU 对比报告](../../lab/hello_world/report/cpu-sim-npu-hello-world-analysis.md)（运行日志与反汇编记录）。
- **适用范围与待验证**：本文基于 CANN 9.1.0（编译目标 `dav-2201`）的 Hello World 实验说明常规异构协作模型，未实测本次 Host 与 Device 的重叠执行时间；编译器内部生成的符号与调用细节以具体产物为准。向量加一节为基于该模型的数据依赖推演，尚未执行实际算子实验，实际采用的拷贝接口、内存类型和同步方式需结合目标 Device 与运行环境确定。

另见 [三种运行模式的执行路径](execution_modes.md) · [构建、封装与装载](build_and_load.md)
