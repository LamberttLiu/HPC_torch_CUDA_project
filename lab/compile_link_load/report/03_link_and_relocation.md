---
creat_time: 2026-11-29
last_edit_time: 2026-12-14
description: 用两个目标文件追踪跨文件符号引用，观察链接器如何修补指令和数据。
---
# 第 3 部分：链接与重定位

在 [第 2 部分](02_sections_and_symbols.md)，我们已经能在一个 `.o` 里找到变量和函数的位置。这一部分把程序拆成两个 `.o`，看看链接器怎样让一个文件用到另一个文件里的变量和函数。

## 知识前置

开始拆两个 `.o` 之前，先把读懂本部分重定位所需的 2 个基础概念对齐；反汇编里的 `%rax`、`%rip`、`mov` 等汇编指令与 `%rip` 相对寻址规则，可随时对照 [附录：x86-64 汇编与执行模型速查](appendix_x86_64_asm.md)。

### 1. 分清三个“位置坐标”

| 坐标名称 | 在工具里的字段 | 从哪里开始数 | 各阶段特征 |
| --- | --- | --- | --- |
| **节内偏移** | `Value`（`.o` 符号表）、`Offset`（重定位表） | 某一个节自己的第 `0` 字节 | 标识符号或待修补空位落在目标节内部的哪个位置。 |
| **文件偏移** | `Off`（节表） | **某一份**文件自己的第 `0` 字节 | 按第 1、2 部分 `readelf -h` 已确认的 ELF64 固定头大小（64 字节，`0x40`），两份独立 `.o` 的首节往往都从 `Off = 0x40` 起算，彼此独立。 |
| **虚拟地址** | `Address`（节表）、`Value`（可执行文件符号表） | 进程虚拟内存空间 | `.o` 阶段各节 `Address` 全为 `0`；链接成可执行文件后，各文件同类节合并并统一排定虚拟地址。 |

> [!NOTE]
`.o` 目标文件阶段只有前两套坐标、还没有第 3 套坐标（虚拟地址全为 `0`）。因此无论是引用外部文件的符号，还是跨节访问同一文件内的其他节，只要编译时算不出最终内存地址或相对距离，就只能先留出空位并登记重定位记录。

### 2. 代码节与数据节分开：`.text` 与 `.data` 的属性分工

代码和数据在 ELF 节表的 `Flg`（节属性）上就已分开；链接成可执行文件并在 Linux 下装载时，还会进一步映射到不同权限的进程虚拟内存段中（程序头与 `PT_LOAD` 加载段将在 [第 5 部分](05_from_link_to_load.md) 用 `readelf -l` 实测验证）：

```mermaid
flowchart LR
    subgraph ELF["ELF 文件（本篇节表 Flg 实测）"]
        direction TB
        T[".text 节（属性 AX）"]
        D[".data 节（属性 WA）"]
    end

    subgraph MEM["进程虚拟内存（加载阶段预告，详见第 5 部分）"]
        direction TB
        TE["PT_LOAD（R E）：函数机器指令"]
        DW["PT_LOAD（RW）：已初始化全局/静态变量"]
    end

    T -->|"映射为只读可执行"| TE
    D -->|"映射为可读可写"| DW
```

- **`.text`（节属性 `AX`）**：带可执行标志 `X`，存放函数的机器指令；因此 `objdump -d` 默认只反汇编含 `X` 标志的代码节。
- **`.data`（节属性 `WA`）**：带可写标志 `W`、没有 `X`，存放已初始化全局与静态变量（如整数、指针的原始字节），不会被当作指令解码，需用 `readelf -x .data` 查看原始字节。

## 准备两个源文件

`provider.c` 代码如下：

```c
int bias = 7;
int scratch;

static void update_scratch(void)
{
    scratch += bias;
}

int add_bias(void)
{
    update_scratch();
    return scratch;
}
```

`link_main.c` 代码如下：

```c
extern int bias;
extern int add_bias(void);

int *bias_ptr = &bias;

int main(void)
{
    return add_bias() == *bias_ptr ? 0 : 1;
}
```

`link_main.c` 里有两个 `extern` 外部符号声明（外部变量 `bias` 与外部函数 `add_bias`），定义都在另一个源文件 `provider.c` 中：

- `int *bias_ptr = &bias;`。这行代码要把 `bias` 的地址存进 `bias_ptr`。单独编译 `link_main.c` 时，编译器知道要给指针留出空间，也知道里面应该存 `bias` 的地址。`bias` 定义在 `provider.c`，两个 `.o` 在链接时链接器才能确定 `bias` 的地址并把它填进去。
- `add_bias()` 是同样的问题。`link_main.c` 里有一个调用，函数实现在 `provider.c`。链接器要把这条调用指令指向 `add_bias`。

从仓库根目录按顺序执行本节命令。先把源码复制到构建目录，再在该目录中编译和分析产物。

```bash
workdir="lab/compile_link_load/results/link_test"
mkdir -p "$workdir"
cp lab/compile_link_load/src/link_main.c lab/compile_link_load/src/provider.c "$workdir/"
cd "$workdir"
```

## 先看定义和引用

先分别把两个源文件编译成目标文件，再按“**符号表 → 节表**”的顺序，依次查清 `main.o`（引用方）留了哪些空位与待补内容、`provider.o`（定义方）把实体放在哪里：

```bash
gcc -O0 -fno-pie -fno-common -c link_main.c -o main.o
gcc -O0 -fno-pie -fno-common -c provider.c -o provider.o
```

### 1. `main.o`：从符号表到节表

先用 `readelf -W -s main.o` 看符号表，确认本文件定义了什么、缺少什么：

```bash
$ readelf -W -s main.o

Symbol table '.symtab' contains 7 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS link_main.c
     2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
     3: 0000000000000000     8 OBJECT  GLOBAL DEFAULT    3 bias_ptr     <=== 注：【bias_ptr】 对应这里
     4: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND bias         <=== 注：这里没有定义
     5: 0000000000000000    34 FUNC    GLOBAL DEFAULT    1 main         <=== 注：【main】 对应这里
     6: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND add_bias     <=== 注：这里没有定义
```

- `bias`（第 4 项）和 `add_bias`（第 6 项）都是 `UND`，说明它们在 `main.o` 里只有引用、没有定义，需要链接时去别处找。
- 已定义的符号只有 `bias_ptr`（`Ndx = 3`、`Size = 8`）和 `main`（`Ndx = 1`、`Size = 34`）。

再展开 `main.o` 的节表，把符号表里的 `Ndx`、`Value` 对到具体的节和文件偏移：

```bash
$ readelf -W -S main.o
There are 14 section headers, starting at offset 0x2a0:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 000022 00  AX  0   0  1   <=== 注：【main】 对应这里
  [ 2] .rela.text        RELA            0000000000000000 0001c8 000030 18   I 11   1  8   <=== 注：包含修补 【add_bias】 
  [ 3] .data             PROGBITS        0000000000000000 000068 000008 00  WA  0   0  8   <=== 注：【bias_ptr】 对应这里
  [ 4] .rela.data        RELA            0000000000000000 0001f8 000018 18   I 11   3  8   <=== 注：修补 【bias_ptr】
  [ 5] .bss              NOBITS          0000000000000000 000070 000000 00  WA  0   0  1
  [ 6] .comment          PROGBITS        0000000000000000 000070 00002e 01  MS  0   0  1
  [ 7] .note.GNU-stack   PROGBITS        0000000000000000 00009e 000000 00      0   0  1
  [ 8] .note.gnu.property NOTE           0000000000000000 0000a0 000020 00   A  0   0  8
  [ 9] .eh_frame         PROGBITS        0000000000000000 0000c0 000038 00   A  0   0  8
  [10] .rela.eh_frame    RELA            0000000000000000 000210 000018 18   I 11   9  8
  [11] .symtab           SYMTAB          0000000000000000 0000f8 0000a8 18     12   3  8
  [12] .strtab           STRTAB          0000000000000000 0001a0 000024 00      0   0  1
  [13] .shstrtab         STRTAB          0000000000000000 000228 000071 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
```

> [!NOTE]
> `.rela.data` 和 `.rela.text` 本身是**节**而不是符号，因此不用 `Ndx + Value` 定位，而是看节表的三项字段：
> - **`Inf`**：指出这张重定位表负责修补哪个节（`Inf = 3` → `.data`，`Inf = 1` → `.text`）。
> - **`Lk`**：指出重定位条目里的符号索引要去哪张符号表查询（`Lk = 11` → `.symtab`）。
> - **`Size / ES`**：算出共有多少条修补记录。节表中的 `Size` 和 `ES`（Entry Size，单条记录字节数）均为省略 `0x` 前缀的十六进制数，每条 `RELA` 记录占 `0x18`（24）字节，因此 `.rela.data` 为 `0x18 / 0x18 = 1` 条，`.rela.text` 为 `0x30 / 0x18 = 2` 条。

把符号表和节表合起来，可以把 `main.o` 中的对应关系（数据空位、函数代码与两张重定位表）整理如下：

| 观察对象                  | 符号表（`.symtab`）依据                                             | 节表（Section Headers）依据                                                  | 文件位置与规模              | 分析结论                                                                            |
| --------------------- | ------------------------------------------------------------ | ---------------------------------------------------------------------- | -------------------- | ------------------------------------------------------------------------------- |
| **`bias_ptr` 的空位**    | 第 `3` 项 `bias_ptr`<br>`Ndx = 3`，`Value = 0x0`，`Size = 8`     | 第 `3` 项 `[3] .data`：<br>`Off = 0x68`，`Size = 0x08`                     | 偏移 `0x68`，占 8 字节     | 整个 `.data` 节被 `bias_ptr` 占满， 8 字节的指针变量，等着链接时填入 `bias` 的地址。                      |
| **`main` 的代码**        | 第 `5` 项 `main`：`Ndx = 1`，`Value = 0x0`，`Size = 34`（即 `0x22`） | 第 `1` 项 `[1] .text`：<br>`Off = 0x40`，`Size = 0x22`                     | 偏移 `0x40`，占 34 字节    | 整个 `.text` 节被 `main` 占满，34 字节；`main.o` 里没有 `add_bias` 函数体，只在 `main` 内部留了调用它的空位。 |
| **重定位表 `.rela.data`** | 本身是节（非符号），通过 `Lk = 11` 关联 `.symtab`                          | `[4] .rela.data`：<br>`Off = 0x1f8`，`Size = 0x18`，`ES = 0x18`，`Inf = 3` | 偏移 `0x1f8`，共 `1` 条记录 | `Inf = 3` 指向 `[3] .data`，对应修补 `bias_ptr`。                                       |
| **重定位表 `.rela.text`** | 本身是节（非符号），通过 `Lk = 11` 关联 `.symtab`                          | `[2] .rela.text`：<br>`Off = 0x1c8`，`Size = 0x30`，`ES = 0x18`，`Inf = 1` | 偏移 `0x1c8`，共 `2` 条记录 | `Inf = 1` 指向 `[1] .text`，包含修补 `add_bias` 调用指令的那条记录，具体有哪两条得继续看下文分析。              |

把 `main.o` 从 `0x000` 到 `0x620` 的空间排布与上表中的指向关系画在一起：

```text
   Index links              main.o file layout (1568 B = 0x620)             Section header Off
  (Ndx / Inf / Lk)                                                           (physical offset)

                0x000  +--------------------------------------------+
                       | A: ELF header (64 B), e_shoff=0x2a0        |
                0x040  +--------------------------------------------+ <-----------------------+
+--------------------> | B: [1] .text (34 B) + 6 B align pad        |                         |
|                      |    main() code @ 0x040..0x062 (34 B)       |                         |
|               0x068  +--------------------------------------------+ <------------------+    |
|    +---------------> | C: [3] .data (8 B)                         |                    |    |
|    |                 |    bias_ptr slot @ 0x068..0x070 (8 B)      |                    |    |
|    |          0x070  +--------------------------------------------+                    |    |
|    |                 |    [5]..[9] .bss/.comment/.note*/.eh_frame |                    |    |
|    |          0x0f8  +--------------------------------------------+ <-------------+    |    |
|    |    +----------> | D: [11] .symtab (168 B = 7 x 24 B)         |               |    |    |
|    +----|-- Ndx=3 -- |    #3 bias_ptr : Value=0x0, Size=8         |               |    |    |
+----|----|-- Ndx=1 -- |    #5 main     : Value=0x0, Size=34        |               |    |    |
|    |    |            |    #4 bias (UND), #6 add_bias (UND)        |               |    |    |
|    |    |     0x1a0  +--------------------------------------------+               |    |    |
|    |    |            |    [12] .strtab (36 B) + 4 B align pad     |               |    |    |
|    |    |     0x1c8  +--------------------------------------------+ <--------+    |    |    |
+----|----|-- Inf=1 -- | E: [2] .rela.text (48 B = 2 x 24 B)        |          |    |    |    |
     |    +-- Lk=11 -- |    2 entries -> patch [1] .text            |          |    |    |    |
     |    |     0x1f8  +--------------------------------------------+ <---+    |    |    |    |
     +----|-- Inf=3 -- |    [4] .rela.data (24 B = 1 x 24 B)        |     |    |    |    |    |
          +-- Lk=11 -- |    1 entry   -> patch [3] .data            |     |    |    |    |    |
                0x210  +--------------------------------------------+     |    |    |    |    |
                       |    [10] .rela.eh_frame, [13] .shstrtab     |     |    |    |    |    |
                0x2a0  +--------------------------------------------+     |    |    |    |    |
                       | F: Section header table (896 B, 14 x 64 B) |     |    |    |    |    |
                       |    [ 1] .text      @ 0x2e0 (Off=0x040)     | ----|----|----|----|----+
                       |    [ 2] .rela.text @ 0x320 (Off=0x1c8)     | ----|----+    |    |
                       |    [ 3] .data      @ 0x360 (Off=0x068)     | ----|---------|----+
                       |    [ 4] .rela.data @ 0x3a0 (Off=0x1f8)     | ----+         |
                       |    [ 5]..[10] other headers                |               |
                       |    [11] .symtab    @ 0x560 (Off=0x0f8)     | --------------+
                       |    [12]..[13] .strtab / .shstrtab          |
                0x620  +--------------------------------------------+  EOF
```

- **右侧 `Off` 指向（物理位置）**：文件末尾的节头表（F）通过 `Off` 折返指向各节内容在文件中的真实起始偏移。注意节头编号 `[1]`、`[2]`、`[3]`、`[4]`、`[11]` 与文件中的物理先后顺序并不一致——物理上 `[3] .data`（`0x068`）和 `[11] .symtab`（`0x0f8`）都排在两张重定位表（`0x1c8`、`0x1f8`）前面。
- **左侧 `Ndx` / `Inf` / `Lk` 指向（逻辑关联）**：`.symtab`（D）中的 `main`（`Ndx=1`）和 `bias_ptr`（`Ndx=3`）分别归属 `.text` 和 `.data`；两张重定位表（E）则按各自节头记录的 `Lk=11` 关联 `.symtab` 查符号、按 `Inf=1` 和 `Inf=3` 分别指向要修补的 `.text` 与 `.data`。

### 2. `provider.o`：从符号表到节表

接着用同样的方法查 `provider.o`，先看它的符号表：

```bash
$ readelf -W -s provider.o

Symbol table '.symtab' contains 7 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS provider.c
     2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
     3: 0000000000000000    31 FUNC    LOCAL  DEFAULT    1 update_scratch
     4: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    3 bias             <=== 注：main.o 缺失的定义
     5: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    4 scratch
     6: 000000000000001f    21 FUNC    GLOBAL DEFAULT    1 add_bias         <=== 注：main.o 缺失的定义
```

`main.o` 缺少的两个全局定义都在这里：`bias`（第 4 项）和 `add_bias`（第 6 项）。

> 注意两张符号表的 `Num` 是各自独立编号的。

再查 `provider.o` 的节表，把它们定位到文件中的具体字节：

```bash
$ readelf -W -S provider.o
There are 13 section headers, starting at offset 0x2f0:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 000034 00  AX  0   0  1  <=== 注：add_bias 对应这里
  [ 2] .rela.text        RELA            0000000000000000 0001f0 000060 18   I 10   1  8
  [ 3] .data             PROGBITS        0000000000000000 000074 000004 00  WA  0   0  4  <=== 注：bias 对应这里
  [ 4] .bss              NOBITS          0000000000000000 000078 000004 00  WA  0   0  4
  [ 5] .comment          PROGBITS        0000000000000000 000078 00002e 01  MS  0   0  1
  [ 6] .note.GNU-stack   PROGBITS        0000000000000000 0000a6 000000 00      0   0  1
  [ 7] .note.gnu.property NOTE           0000000000000000 0000a8 000020 00   A  0   0  8
  [ 8] .eh_frame         PROGBITS        0000000000000000 0000c8 000058 00   A  0   0  8
  [ 9] .rela.eh_frame    RELA            0000000000000000 000250 000030 18   I 10   8  8
  [10] .symtab           SYMTAB          0000000000000000 000120 0000a8 18     11   4  8
  [11] .strtab           STRTAB          0000000000000000 0001c8 000024 00      0   0  1
  [12] .shstrtab         STRTAB          0000000000000000 000280 00006c 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
```

对照 `provider.o` 的符号表和节表，按照 [第 2 部分](02_sections_and_symbols.md) 的相同方法直接定位对应的变量和函数位置：

1. **定位变量 `bias`**：第 4 项给出 `Ndx = 3`、`Value = 0x0`、`Size = 4`，对应 `[3] .data`（`Off = 0x74`），所以 `bias`（源码 `int bias = 7;`，按 [第 2 部分](02_sections_and_symbols.md) 同名定义实测的小端序字节为 `07 00 00 00`）占满文件偏移 `0x74` 起的 4 字节。
2. **定位函数 `add_bias`**：第 6 项给出 `Ndx = 1`、`Value = 0x1f`、`Size = 21`，对应 `[1] .text`（`Off = 0x40`）。因为前面排了占 31 字节的 `update_scratch`，`add_bias` 的机器指令从文件偏移 `0x40 + 0x1f = 0x5f` 开始、共占 21 字节（`31 + 21 = 52 = 0x34`，正好占满 `.text`）。

```text
.text (Total Size: 0x34 = 52 bytes, Address: 0x0 before link)

File Off:   0x40                             0x5f                   0x74
Sec  Off:   +0x00                            +0x1f                  +0x34
            +--------------------------------+----------------------+
            | update_scratch()               | add_bias()           | -> .data (0x74)
            | 31 bytes (0x1f)                | 21 bytes (0x15)      |
            +--------------------------------+----------------------+
```

此外，节表中 `provider.o` 自己的 `[2] .rela.text` 也有 `0x60 / 0x18 = 4` 条重定位记录（用于 `update_scratch` 和 `add_bias` 在文件内访问 `bias`、`scratch` 及内部调用），链接时同样由链接器一并修补；本篇聚焦跨文件引用，下面重点拆解 `main.o` 的重定位表。

### 3. 两边的位置对照

现在“引用方”和“定义方”的对应位置已经全部找齐：

- **数据引用（`bias_ptr = &bias`）**：`main.o` 的 `.data`（偏移 `0x68`）留了 8 字节空位，`provider.o` 的 `.data`（偏移 `0x74`）存着 `bias = 7`。
- **函数调用（`add_bias()`）**：`main.o` 的 `.text`（偏移 `0x40`）由 `main` 占满并在内部留了调用空位（`.rela.text` 共有 2 条记录，另一处待修补空位紧接着在下节揭晓），`provider.o` 的 `.text`（偏移 `0x5f`）存放着 `add_bias` 的指令。

```text
           main.o (引用方)                             provider.o (定义方)

+------------------------------------+
| .rela.data (Off 0x1f8, 1 entry)    |
+------------------------------------+
                  | Inf=3
                  v
+------------------------------------+       +------------------------------------+
| .data (Off 0x68, Size 0x08 / 8B)   |       | .data (Off 0x74, Size 0x04 / 4B)   |
|   bias_ptr = [ ???????? ]  ........|......>|   bias = 7           (0x74, 4B)    |
+------------------------------------+       +------------------------------------+

+------------------------------------+       +------------------------------------+
| .text (Off 0x40, Size 0x22 / 34B)  |       | .text (Off 0x40, Size 0x34 / 52B)  |
|   main()  (0x40, 34B)              |       |   update_scratch()   (0x40, 31B)   |
|   ├── call [ ???? ]  ..............|......>|   add_bias()         (0x5f, 21B)   |
|   └── (another hole, see next sec) |       +------------------------------------+
+------------------------------------+
                  ^ Inf=1
                  |
+------------------------------------+
| .rela.text (Off 0x1c8, 2 entries)  |
+------------------------------------+
```

## 查看重定位表与代码空位

接下来用两条命令，把 `main.o` 里的**重定位记录**和**反汇编出来的指令空位**对照起来：

```bash
readelf -W -r main.o
objdump -d -r main.o
```

- `readelf -W -r`：列出**重定位表**，看清每个节有哪些偏移需要回填、各引用了哪个符号。
- `objdump -d -r`：反汇编 `.text`，把代码节的重定位记录直接贴到**对应的机器指令下面**，看清要改写哪几个字节。

### 1. 查看重定位表

```bash
$ readelf -W -r main.o

Relocation section '.rela.text' at offset 0x1c8 contains 2 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000009  0000000600000004 R_X86_64_PLT32         0000000000000000 add_bias - 4
0000000000000012  0000000300000002 R_X86_64_PC32          0000000000000000 bias_ptr - 4

Relocation section '.rela.data' at offset 0x1f8 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000000  0000000400000001 R_X86_64_64            0000000000000000 bias + 0

Relocation section '.rela.eh_frame' at offset 0x210 contains 1 entry:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000000020  0000000200000002 R_X86_64_PC32          0000000000000000 .text + 0
```

> [!TIP]
> **怎么读 `readelf -W -r` 的字段**
>
> | 字段                       | 含义与读取方法                                                                                                                                                                            |
> | -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
> | `Offset`                 | 要修补的字节在目标节内的偏移（目标节由该重定位节的 `Inf` 指定）。加上目标节的 `Off`，就是文件偏移。                                                                                   |
> | `Info`                   | 把“符号索引”和“重定位类型”打包在一个 64 位数里：高 32 位是 `.symtab` 索引（如 `00000006` → 第 6 项 `add_bias`），低 32 位是类型编号（如 `00000004` → `R_X86_64_PLT32`）。 |
> | `Type`                   | 怎么算、写几字节。这里 `R_X86_64_64` 写入 8 字节绝对地址；`R_X86_64_PLT32` / `R_X86_64_PC32` 写入 4 字节相对位移。                                                                  |
> | `Symbol's Value`         | 被引用符号在**本文件** `.symtab` 里的 `Value`。`add_bias`、`bias` 是 `UND` 显示 `0`；`bias_ptr` 定义在 `.data` 开头，节内偏移也是 `0`。                           |
> | `Symbol's Name + Addend` | 目标符号名 + 显式加数（`RELA` 条目自带的修正值）。                                                                                                                                      |

把重定位表里的记录逐条对回源码：

1. **`.rela.data`（1 条，`Inf = 3` 修补 `.data`）**：
   - `Offset = 0x0`（文件偏移 `0x68 + 0x0 = 0x68`），类型 `R_X86_64_64`，引用 `bias + 0`。
   - 对应 `int *bias_ptr = &bias;`：链接器要把 `bias` 的 8 字节地址填进 `.data` 开头（即 `bias_ptr` 占用的 8 字节）。
2. **`.rela.text`（2 条，`Inf = 1` 修补 `.text`）**：
   - `Offset = 0x9`（文件偏移 `0x40 + 0x9 = 0x49`），类型 `R_X86_64_PLT32`，引用 `add_bias - 4`，对应调用 `add_bias()`。
   - `Offset = 0x12`（文件偏移 `0x40 + 0x12 = 0x52`），类型 `R_X86_64_PC32`，引用 `bias_ptr - 4`，对应读取指针 `bias_ptr`。
3. **`.rela.eh_frame`（1 条）**：用于关联栈展开信息与 `.text`，不涉及源码里的业务引用，先忽略即可。

上方 `readelf -W -r` 回显中的 `- 4`（即 `Addend = -4`）用来抵消“4 字节空位起点”与“CPU 取指后下一条指令起点（`%rip`）”之间的 4 字节差值，具体可对照[附录](appendix_x86_64_asm.md)查看详细解释。

> [!NOTE]
> **为什么 `main` 只有一个函数（34 字节），`.rela.text` 却有 2 条重定位记录？**
>
> - **重定位按“待填字节空位”计数，而不是按函数个数**：`main` 占满 `main.o` 的 `.text`（`0x0`～`0x21`，共 34 字节），但函数体内部同时用到了 `add_bias` 和 `bias_ptr` 的地址，在节内偏移 `+0x9` 与 `+0x12` 处各自留了 4 字节空位。即便 `bias_ptr` 定义在 `main.o` 自己的 `.data` 中，链接前 `.text` 与 `.data` 的最终虚拟地址尚未排定，编译器算不出两节之间的相对距离，所以同样要留一条重定位记录。
> - **注意区分两个文件的 `0x40`**：此处 `0x40 + 0x9 = 0x49` 中的 `0x40` 是 **`main.o`** 的 `.text` 文件起点（待修补的空位在 `main.o` 内）。

汇总上面 3 处业务重定位在 `main.o` 里的指向关系（`.rela.eh_frame` 略）：

```text
  待修补空位 (main.o)              RELA 记录 [Offset | Type | Addend]      目标符号 (Info -> .symtab)
+----------------------------+
| .text (Off=0x40)           |
|  +0x09 (4B): add_bias()    |<--Inf=1-- [ 0x09 | PLT32 | -4 ] --sym[6]-->  add_bias (UND -> provider.o)
|  +0x12 (4B): read bias_ptr |<--Inf=1-- [ 0x12 | PC32  | -4 ] --sym[3]-->  bias_ptr (main.o: .data+0x00)
+----------------------------+                                                  |
               +----------------------------------------------------------------+
               v
+----------------------------+
| .data (Off=0x68)           |
|  +0x00 (8B): bias_ptr slot |<--Inf=3-- [ 0x00 | 64    | +0 ] --sym[4]-->  bias     (UND -> provider.o)
+----------------------------+
```

### 2. 对照具体机器指令

再执行 `objdump -d -r main.o`，把上面的两条 `.rela.text` 记录对应到真实的机器码字节上：

```bash
$ objdump -d -r main.o

main.o:     file format elf64-x86-64


Disassembly of section .text:

0000000000000000 <main>:
   0:   f3 0f 1e fa             endbr64
   4:   55                      push   %rbp
   5:   48 89 e5                mov    %rsp,%rbp
   8:   e8 00 00 00 00          call   d <main+0xd>
                        9: R_X86_64_PLT32       add_bias-0x4
   d:   89 c2                   mov    %eax,%edx
   f:   48 8b 05 00 00 00 00    mov    0x0(%rip),%rax        # 16 <main+0x16>
                        12: R_X86_64_PC32       bias_ptr-0x4
  16:   8b 00                   mov    (%rax),%eax
  18:   39 c2                   cmp    %eax,%edx
  1a:   0f 95 c0                setne  %al
  1d:   0f b6 c0                movzbl %al,%eax
  20:   5d                      pop    %rbp
  21:   c3                      ret
```

> [!TIP]
> **怎么读反汇编 `.text`: `objdump -d -r` 的排版？**
>
> - 每条指令最左边的数字（如 `8:`、`f:`）是指令在 `.text` 内的起始偏移，中间是机器码字节，右边是汇编。加上 `-r` 后，需要重定位的指令下方会紧跟一行缩进的重定位记录（如 `9:`、`12:`），正好指明“从哪一字节开始填”。
>
> **为什么占位字节写成 `00 00 00 00`、`call` 却显示 `call d`？**
>
> - 因为此时位移还未填写（值为 `0`），反汇编器按“下一条指令地址 `0xd` + 位移 `0`”算出目标就是 `0xd`。

根据上面的反汇编回显，把 `main()` 这 34 字节按偏移一字排开，就能直观看到两处 `00 00 00 00` 空位落在机器码的什么位置：

```text
main.o: .text (Total Size: 0x22 = 34 bytes, 只有 main() 一个函数)

File Off:  0x40        0x49       0x4d      0x52       0x56              0x62
Sec  Off:  +0x00       +0x09      +0x0d     +0x12      +0x16             +0x22
           +-----------+----------+---------+----------+-----------------+
           | prologue  | hole #1  | mov+opc | hole #2  | cmp / setne ... |
           | ... + e8  | 00000000 | 89c2... | 00000000 | 8b00 ... + c3   |
           +-----------+----------+---------+----------+-----------------+
                            ^                    ^
                            |                    +--- .rela.text [1]: Offset=0x12
                            |                         (R_X86_64_PC32: bias_ptr - 4)
                            +--- .rela.text [0]: Offset=0x9
                                 (R_X86_64_PLT32: add_bias - 4)
```

> [!NOTE]
> **`bias_ptr` 明明是 `.data` 部分的，为什么这里算到 `.rela.text` 里面？**
>
> - **重定位记录归入哪张 `.rela.<节名>` 表，取决于“要被改写的空位字节在哪个节”（即节头的 `Inf`），而不取决于“被引用的目标符号定义在哪个节”**。
> - `bias_ptr` 本身确实存放在 `.data` 节，但它在 `link_main.c` 中先后扮演了两个不同的角色：
>
> | 源码位置 | 谁的字节需要被改写（待修补空位） | 用来算地址的目标符号 | 归入哪张重定位表 |
> | --- | --- | --- | --- |
> | `int *bias_ptr = &bias;` | **`.data + 0x0`**（`bias_ptr` 自己的 8 字节槽位） | `bias` | **`.rela.data`**（改的是 `.data` 里的字节） |
> | `main()` 里的 `*bias_ptr` | **`.text + 0x12`**（`mov` 指令里的 4 字节位移空位） | `bias_ptr` | **`.rela.text`**（改的是 `.text` 里的机器指令） |
>
> ```text
> f:   48 8b 05 [00 00 00 00]    mov  0x0(%rip), %rax
>               ^-- .text + 0x12：这 4 个 00 在 .text 的机器码里！
> ```
>
> `main()` 的机器指令在 `.text` 中，它要跨节去 `.data` 读取 `bias_ptr`，必须在指令自身的 `.text + 0x12` 处填入“`%rip` 到 `bias_ptr` 的相对距离”。**链接器这次动刀改写的是 `.text` 节里的这 4 个指令字节，并没有改 `.data`**，`bias_ptr` 只是拿来算距离的“目标路标”，所以这条记录自然归在负责修补 `.text` 的 `.rela.text` 里。
>
> **为什么空位是 4 字节而不是 8 字节？** `bias_ptr` 本身占 8 字节（读入 `%rax` 的也是 8 字节指针值），但指令里填的不是 64 位绝对地址，而是 **32 位有符号相对位移**（`R_X86_64_PC32`，±2 GB 足以覆盖同程序内 `.text` 到 `.data` 的距离），运行时由 CPU 按 `8 字节 %rip + 4 字节位移` 算出 64 位目标地址。

结合反汇编，源码 `return add_bias() == *bias_ptr ? 0 : 1;` 在指令层面上为什么留空位、又怎样配合取值，就能逐条对上：

首先，**调用 `add_bias()`（`0x8` 处的 `call` 指令）**：

- `add_bias` 定义在 `provider.o`（本文件符号表里是 `UND`），编译 `link_main.c` 时不知道它的目标地址。
- 这条 5 字节指令第 1 字节 `e8` 是 `call` 操作码，后面从 `.text + 0x9` 起的 4 字节先填 `00 00 00 00` 占位，由 `9: R_X86_64_PLT32 add_bias-0x4` 指示链接器改写为跳向 `add_bias` 的相对位移。

其次，**读取 `*bias_ptr`（`0xf` 和 `0x16` 两条 `mov` 指令）**。因为指针解引用跨了 `main.o (.text)`、`main.o (.data)` 和 `provider.o (.data)` 三处，先看链接前、链接后到运行时的“两级配合”关系：

```text
1. 链接前（main.o + provider.o）：一共有 2 个空位等着填

   main.o (.text)                    main.o (.data)                provider.o (.data)
  +------------------------------+  +--------------------------+  +--------------------+
  | 0x0f: mov [????](%rip), %rax |  | bias_ptr = [ ???????? ]  |  | bias = 7           |
  | 0x16: mov (%rax), %eax       |  +--------------------------+  | (07 00 00 00)      |
  +------------------------------+               ^                +--------------------+
               ^                                 |
               | (.rela.text: Offset=0x12)       | (.rela.data: Offset=0x0)
               | 缺: 到 bias_ptr 的相对位移       | 缺: bias 的地址 (&bias)

2. 链接后（生成 app-exec）：两个空位都填上了，整条指针链就接通了

  +------------------------------+     +--------------------------+     +--------------------+
  | 0x0f: mov [disp](%rip), %rax |---->| bias_ptr = [ &bias ]     |---->| bias = 7           |
  | 0x16: mov (%rax), %eax       |     +--------------------------+     +--------------------+
  +------------------------------+
        (第 1 级重定位: 找准 bias_ptr)       (第 2 级重定位: 指向 bias)

3. 运行时：CPU 顺着接通的链条分两步取值

  第 1 步 (0x0f: mov disp(%rip), %rax) : 找到 bias_ptr，把里面存的 &bias 读进 %rax
  第 2 步 (0x16: mov (%rax), %eax)     : 按 %rax 里的地址读内存，取出 7 放进 %eax（无需重定位）
```

对照上图看这两条 `mov` 指令在字节层面的分工：

- **第 1 步：找到 `bias_ptr` 并读出它存的地址（`0xf` 处 `mov 0x0(%rip), %rax`）**——前 3 字节 `48 8b 05` 是指令编码，`.text + 0x12` 起的 4 个 `00` 由 `12: R_X86_64_PC32 bias_ptr-0x4` 在链接时填入相对位移，运行时把 `bias_ptr` 槽位中的 8 字节地址 `&bias` 读进 `%rax`。
- **第 2 步：顺着 `%rax` 解引用取出 `bias` 的值（`0x16` 处 `mov (%rax), %eax`）**——这条 2 字节指令 `8b 00` 只按寄存器 `%rax` 里的地址间接读内存，指令本身不含符号偏移占位，因此**不需要重定位**。

因此，源码里实际对应 3 处业务重定位——`add_bias()` 占 1 处（`.text + 0x9`），`*bias_ptr` 需要两级配合（`.text + 0x12` 找到 `bias_ptr`，`.data + 0x0` 让 `bias_ptr` 指向 `bias`）。其中 `bias_ptr` 已经定义在 `main.o` 里，而 `add_bias` 和 `bias` 还是 `UND`。所以下一步如果不传 `provider.o` 直接链接，也只会卡在缺失 `add_bias` 和 `bias` 的这两处上。

## 对照链接失败与成功

先只用 `main.o` 链接，再加上 `provider.o` 重试。两次都用 `-no-pie`，这样可以直接对照少了定义时会发生什么。

```bash
gcc -no-pie main.o -o app-missing
printf 'incomplete link exit status: %s\n' "$?"

gcc -no-pie main.o provider.o -o app-exec
./app-exec
printf 'program exit status: %s\n' "$?"
```

```bash
$ gcc -no-pie main.o -o app-missing
/usr/bin/ld: main.o: in function `main':
link_main.c:(.text+0x9): undefined reference to `add_bias'
/usr/bin/ld: main.o:(.data+0x0): undefined reference to `bias'
collect2: error: ld returned 1 exit status

$ printf 'incomplete link exit status: %s\n' "$?"
incomplete link exit status: 1
```

只给 `main.o`，链接器在两个地方找不到目标。报错里的 `.text + 0x9` 正是上一节 `call` 中等着填入位移的位置，缺的是 `add_bias`。`.data + 0x0` 是给 `bias_ptr` 留的 8 字节，缺的是要取地址的变量 `bias`。`bias_ptr` 自己已经定义在 `main.o` 里，所以指向 `bias_ptr` 的那条重定位没有报未定义。退出码 `1` 是这次链接命令的退出状态。

```bash
$ gcc -no-pie main.o provider.o -o app-exec
$ ./app-exec
$ printf 'program exit status: %s\n' "$?"
program exit status: 0
```

加上 `provider.o` 后，链接器找到了 `add_bias` 和 `bias` 的定义，生成了 `app-exec`。程序运行后返回 `0`，对应源码里 `add_bias()` 和 `*bias_ptr` 相等的分支。接下来看生成的文件，确认这几处引用在链接后都指向哪里。

```bash
objdump -d --disassemble=main app-exec
readelf -W -s app-exec
readelf -W -x .data app-exec
readelf -W -r app-exec
```

> [!TIP]
> **`objdump -d --disassemble=main app-exec` 的含义**
>
> - `-d`（即 `--disassemble`）用于反汇编包含机器指令的节；加上 `--disassemble=main` 后，则把反汇编范围限定为从符号 `main` 开始、到该函数结束为止。
> - 链接后的 `app-exec` 还会带入 CRT 启动代码以及 `update_scratch`、`add_bias` 等函数，加上 `--disassemble=main` 可以跳过其他代码，只看 `main`。
> - `-d` 与 `--disassemble` 是同一选项的短/长写法，单独执行 `objdump --disassemble=main app-exec` 效果相同；下方回显中 `.init`、`.fini` 仅留空标题，`.text` 中只展开 `<main>`。

```bash
$ objdump -d --disassemble=main app-exec

app-exec:     file format elf64-x86-64


Disassembly of section .init:

Disassembly of section .text:

0000000000401106 <main>:
  401106:       f3 0f 1e fa             endbr64
  40110a:       55                      push   %rbp
  40110b:       48 89 e5                mov    %rsp,%rbp
  40110e:       e8 34 00 00 00          call   401147 <add_bias>
  401113:       89 c2                   mov    %eax,%edx
  401115:       48 8b 05 f4 2e 00 00    mov    0x2ef4(%rip),%rax        # 404010 <bias_ptr>
  40111c:       8b 00                   mov    (%rax),%eax
  40111e:       39 c2                   cmp    %eax,%edx
  401120:       0f 95 c0                setne  %al
  401123:       0f b6 c0                movzbl %al,%eax
  401126:       5d                      pop    %rbp
  401127:       c3                      ret

Disassembly of section .fini:
```

上一节 `main.o` 里的两条指令用 `00 00 00 00` 给位移留了位置。现在 `call` 的位移填成了 `0x34`，从下一条指令的地址 `0x401113` 加上这个位移，就到 `0x401147 <add_bias>`。读取 `bias_ptr` 的 `mov` 也一样，从下一条指令的地址 `0x40111c` 加上 `0x2ef4`，就到 `0x404010 <bias_ptr>`。后面那条 `mov (%rax),%eax` 再沿着指针读出 `bias`。

```bash
$ readelf -W -s app-exec

Symbol table '.dynsym' contains 3 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34 (2)
     2: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__

Symbol table '.symtab' contains 39 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crt1.o
     2: 000000000040038c    32 OBJECT  LOCAL  DEFAULT    4 __abi_tag
     3: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
     4: 0000000000401060     0 FUNC    LOCAL  DEFAULT   12 deregister_tm_clones
     5: 0000000000401090     0 FUNC    LOCAL  DEFAULT   12 register_tm_clones
     6: 00000000004010d0     0 FUNC    LOCAL  DEFAULT   12 __do_global_dtors_aux
     7: 000000000040401c     1 OBJECT  LOCAL  DEFAULT   23 completed.0
     8: 0000000000403e40     0 OBJECT  LOCAL  DEFAULT   18 __do_global_dtors_aux_fini_array_entry
     9: 0000000000401100     0 FUNC    LOCAL  DEFAULT   12 frame_dummy
    10: 0000000000403e38     0 OBJECT  LOCAL  DEFAULT   17 __frame_dummy_init_array_entry
    11: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS link_main.c
    12: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS provider.c
    13: 0000000000401128    31 FUNC    LOCAL  DEFAULT   12 update_scratch
    14: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS crtstuff.c
    15: 00000000004020d8     0 OBJECT  LOCAL  DEFAULT   16 __FRAME_END__
    16: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS 
    17: 0000000000403e48     0 OBJECT  LOCAL  DEFAULT   19 _DYNAMIC
    18: 0000000000402004     0 NOTYPE  LOCAL  DEFAULT   15 __GNU_EH_FRAME_HDR
    19: 0000000000403fe8     0 OBJECT  LOCAL  DEFAULT   21 _GLOBAL_OFFSET_TABLE_
    20: 0000000000404010     8 OBJECT  GLOBAL DEFAULT   22 bias_ptr
    21: 0000000000000000     0 FUNC    GLOBAL DEFAULT  UND __libc_start_main@GLIBC_2.34
    22: 0000000000404000     0 NOTYPE  WEAK   DEFAULT   22 data_start
    23: 000000000040401c     0 NOTYPE  GLOBAL DEFAULT   22 _edata
    24: 000000000040115c     0 FUNC    GLOBAL HIDDEN    13 _fini
    25: 0000000000404000     0 NOTYPE  GLOBAL DEFAULT   22 __data_start
    26: 0000000000000000     0 NOTYPE  WEAK   DEFAULT  UND __gmon_start__
    27: 0000000000401147    21 FUNC    GLOBAL DEFAULT   12 add_bias
    28: 0000000000404008     0 OBJECT  GLOBAL HIDDEN    22 __dso_handle
    29: 0000000000402000     4 OBJECT  GLOBAL DEFAULT   14 _IO_stdin_used
    30: 0000000000404028     0 NOTYPE  GLOBAL DEFAULT   23 _end
    31: 0000000000401050     5 FUNC    GLOBAL HIDDEN    12 _dl_relocate_static_pie
    32: 0000000000401020    38 FUNC    GLOBAL DEFAULT   12 _start
    33: 0000000000404018     4 OBJECT  GLOBAL DEFAULT   22 bias
    34: 000000000040401c     0 NOTYPE  GLOBAL DEFAULT   23 __bss_start
    35: 0000000000401106    34 FUNC    GLOBAL DEFAULT   12 main
    36: 0000000000404020     4 OBJECT  GLOBAL DEFAULT   23 scratch
    37: 0000000000404020     0 OBJECT  GLOBAL HIDDEN    22 __TMC_END__
    38: 0000000000401000     0 FUNC    GLOBAL HIDDEN    11 _init
```

符号表给出的地址与上面的反汇编完全对应：`add_bias` 在 `0x401147`，`bias_ptr` 在 `0x404010`（8 字节），`bias` 在 `0x404018`（4 字节）；后两者与第 22、25 项 `data_start` / `__data_start`（`0x404000`）同属第 `[22]` 号节。继续导出 `.data` 节的十六进制内容，既能确认第 `[22]` 号节正是从 `0x404000` 开始的 `.data`，也能核对链接器实际写入的字节：

```bash
$ readelf -W -x .data app-exec

Hex dump of section '.data':
  0x00404000 00000000 00000000 00000000 00000000 ................
  0x00404010 18404000 00000000 07000000          .@@.........
```

把 `.data` 节这 28 个字节（`0x404000`～`0x40401b`）按地址拆开，再和上文 `main` 反汇编里的两条 `mov` 指令合起来，就能把 `bias_ptr` 涉及的“**4 字节位移、8 字节指针、4 字节解引用取值**”完整串通：

| 虚拟地址范围 | 原始字节（十六进制） | 对应符号与小端序解读 |
| --- | --- | --- |
| `0x404000`～`0x40400f`（16 B） | `00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00` | CRT 启动代码带入的 `data_start` / `__data_start`（`0x404000`）与 `__dso_handle`（`0x404008`），见上方 `.symtab` 第 1、3、22、25、28 项 |
| `0x404010`～`0x404017`（8 B） | `18 40 40 00 00 00 00 00` | **`bias_ptr`**：小端序读为 64 位地址 `0x0000000000404018`（即 `&bias`） |
| `0x404018`～`0x40401b`（4 B） | `07 00 00 00` | **`bias`**：小端序读为 `int` 初值 `7` |

- **第 1 步（符号引用 `bias_ptr`，`.rela.text` 填 4 字节相对位移）**：`401115: mov 0x2ef4(%rip), %rax` 指令里填入的是 **4 字节相对位移** `f4 2e 00 00`（`0x2ef4`），CPU 按 `0x40111c + 0x2ef4` 找到 `0x404010`，把 `bias_ptr` 槽位里由 `.rela.data`（`R_X86_64_64`）填好的 **8 字节指针值** `0x404018`（`18 40 40 00 00 00 00 00`）读进 64 位的 `%rax`。
- **第 2 步（指针解引用 `*bias_ptr`，纯寄存器寻址无需重定位）**：紧接着 `40111c: mov (%rax), %eax` 顺着 `%rax` 里的 `0x404018`，从紧邻其后的 **4 字节** `07 00 00 00` 读出 `bias` 的初值 `7` 放进 32 位的 `%eax`。这就把 `bias_ptr = &bias` 到 `*bias_ptr == 7` 的整条证据链全部对上了。

```bash
$ readelf -W -r app-exec

Relocation section '.rela.dyn' at offset 0x478 contains 2 entries:
    Offset             Info             Type               Symbol's Value  Symbol's Name + Addend
0000000000403fd8  0000000100000006 R_X86_64_GLOB_DAT      0000000000000000 __libc_start_main@GLIBC_2.34 + 0
0000000000403fe0  0000000200000006 R_X86_64_GLOB_DAT      0000000000000000 __gmon_start__ + 0
```

可以看到，原先两份 `.o` 中的静态重定位表（`.rela.text`、`.rela.data`）在链接生成 `app-exec` 后已经全部消费并消失；`app-exec` 中仅剩 `.rela.dyn` 里的两条动态重定位，分别指向 C 运行库的 `__libc_start_main` 和 `__gmon_start__`（留给运行时动态链接器处理，见 [第 5 部分](05_from_link_to_load.md)）。这进一步印证本篇追踪的业务重定位（`main.o` 的 3 处及 `provider.o` 内部的重定位）已在静态链接阶段全部处理完毕：两条指令的相对位移已填好，`bias_ptr` 也已写入 `bias` 的 64 位地址。

## 参考链接

重定位字段和反汇编选项可对照 [ELF gABI 重定位](https://gabi.xinuos.com/elf/06-reloc.html)和 [GNU objdump](https://sourceware.org/binutils/docs/binutils/objdump.html)。

[第 4 部分](04_pie_and_shared_libs.md)继续使用这组源码和 `app-exec`，对比普通可执行文件、PIE 和共享库。
