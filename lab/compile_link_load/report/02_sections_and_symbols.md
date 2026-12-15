---
creat_time: 2026-11-26
last_edit_time: 2026-12-13
description: 结合节表和符号表，定位 sections.o 中的变量初值与函数机器码。
---

# 第 2 部分：节表与符号表

[第 1 部分](01_obj_from_src_to_elf.md) 确认了 `.o` 是 `ET_REL` 可重定位目标文件。本篇用 `sections.o` 回答两个问题：变量 `bias` 的初值存在哪里？函数 `main` 的第一条指令从文件的哪个字节开始？

## 从节表到符号表

本篇使用仓库中的 `lab/compile_link_load/src/main.c`，内容如下：

```c
int bias = 7;
int scratch;

static void add_bias(void)
{
    scratch += bias;
}

int main(void)
{
    add_bias();
    return scratch == 7 ? 0 : 1;
}
```

与第 1 部分相比，这里新增了三个代表不同存放方式的元素：

- 已显式初始化的全局变量 `int bias = 7;`（非零初值）；
- 未显式初始化的全局变量 `int scratch;`；
- 仅在本文件内可见的 `static` 辅助函数 `add_bias`，由 `main` 调用并读写这两个变量。

从仓库根目录执行以下命令，新建实验目录，把 `main.c` 复制过去并进入该目录：

```bash
workdir="lab/compile_link_load/results/elf_test"
mkdir -p $workdir

cp lab/compile_link_load/src/main.c "$workdir/"
cd "$workdir"
```

### 1. 编译成目标文件

```bash
gcc -O0 -fno-pie -fno-common -c main.c -o sections.o
```

其中 `-O0 -fno-pie -c` 与第 1 部分保持一致；这里额外加上 `-fno-common`，让未显式初始化的全局变量 `scratch` 直接落入 `.bss` 节（而不是归入待合并的符号表 `COMMON` 块）。

接下来使用 `readelf` 检查 `sections.o` 的内部结构。本篇会用到以下参数：

> [!TIP]
> `readelf` 常用参数含义：
>
> - `-h`（`--file-header`）显示 ELF 文件头，可查看文件类型、字节序以及节表的起始偏移与条目数。
> - `-W`（`--wide`）使用宽格式输出，避免较长的表格行折行。
> - `-S`（`--section-headers`）显示节表（Section Header Table），可查看各节的编号、名称、类型、文件偏移和大小。
> - `-s`（`--symbols`）显示符号表（Symbol Table），可查看符号名称、绑定属性、节内偏移 `Value` 和所在节编号 `Ndx`。注意 `-S` 与 `-s` 的大小写。
> - `-x .data`（`--hex-dump=.data`）以十六进制打印 `.data` 节的原始字节。

先看 ELF 头信息，确定整份文件的类型、字节序和节表位置：

```bash
$ readelf -h sections.o 
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00 
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              REL (Relocatable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x0
  Start of program headers:          0 (bytes into file)
  Start of section headers:          760 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           0 (bytes)
  Number of program headers:         0
  Size of section headers:           64 (bytes)
  Number of section headers:         13
  Section header string table index: 12
```

从 ELF 头可以看到：

1. `Type` 仍是 `REL (Relocatable file)`，`Entry point address` 为 `0x0`，说明还未链接，没有程序入口；
2. `Data` 为 `little endian`（小端序），后面读取 `.data` 里的整数字节时要按小端序解读；
3. 节表从文件偏移 `760` 字节（`0x2f8`）开始，共 `13` 个节头（section header），每个 `64` 字节（`0x40`）。

### 2. 读取节表（Section Table）

```bash
readelf -W -S sections.o
```

回显如下，把上文中的 13 个节依次详细展开：

```bash
$ readelf -W -S sections.o
There are 13 section headers, starting at offset 0x2f8:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 00003d 00  AX  0   0  1
  [ 2] .rela.text        RELA            0000000000000000 0001f8 000060 18   I 10   1  8
  [ 3] .data             PROGBITS        0000000000000000 000080 000004 00  WA  0   0  4
  [ 4] .bss              NOBITS          0000000000000000 000084 000004 00  WA  0   0  4
  [ 5] .comment          PROGBITS        0000000000000000 000084 00002e 01  MS  0   0  1
  [ 6] .note.GNU-stack   PROGBITS        0000000000000000 0000b2 000000 00      0   0  1
  [ 7] .note.gnu.property NOTE           0000000000000000 0000b8 000020 00   A  0   0  8
  [ 8] .eh_frame         PROGBITS        0000000000000000 0000d8 000058 00   A  0   0  8
  [ 9] .rela.eh_frame    RELA            0000000000000000 000258 000030 18   I 10   8  8
  [10] .symtab           SYMTAB          0000000000000000 000130 0000a8 18     11   4  8
  [11] .strtab           STRTAB          0000000000000000 0001d8 00001e 00      0   0  1
  [12] .shstrtab         STRTAB          0000000000000000 000288 00006c 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
```

> [!TIP]
> **怎么读 `readelf -W -S` 的节表**
>
> 首行的 `13 section headers` 是节表条目数，包含编号为 `0` 的保留条目。`0x2f8` 是整张节表在文件中的起始偏移。表内的 `Off` 则逐行给出各节内容对应的文件偏移。
>
> | 字段 | 含义与本次回显示例 |
> | --- | --- |
> | `[Nr]` | 节表索引。符号表中数字形式的 `Ndx` 可以用它找到对应的节。例如 `Ndx=3` 指向 `.data`。 |
> | `Name` | 节名。`readelf` 从节名字符串表 `.shstrtab` 取得这些名字。 |
> | `Type` | 节的内容类型。`PROGBITS` 表示文件保存节内容，`NOBITS` 表示节可以有非零大小，但文件中没有对应的数据字节。`RELA` 是带显式加数的重定位表，`SYMTAB` 是符号表，`STRTAB` 是字符串表，`NOTE` 保存注记，`NULL` 用于保留条目。 |
> | `Address` | 节在进程映像中的起始虚拟地址。本次 `sections.o` 是可重定位目标文件，各节的 `Address` 都是 `0`，最终布局留到链接时确定。 |
> | `Off` | 节内容相对于文件开头的字节偏移，以十六进制显示。例如 `.data` 从 `0x80` 开始。对 `NOBITS`，该列只给出名义偏移。 |
> | `Size` | 节的大小，以十六进制字节数显示。`.data` 和 `.bss` 都是 `0x4` 字节，其中只有 `.data` 在文件中存放这 4 字节的内容。 |
> | `ES` | 每条记录占用的字节数（Entry Size，十六进制显示）。只有节由等长记录组成时才非零，用来配合 `Size` 算条目数。例如 `.symtab` 的 `18` 表示每条符号记录占 `0x18`（24）字节，`Size=0xa8` 除以 `0x18` 正好是 7 条；`.text`、`.data` 这类不是等长表项的节则显示 `00`。 |
> | `Flg` | 节属性。`W` 表示可写，`A` 表示在进程映像中分配空间，`X` 表示含可执行指令，`M` 表示链接时可以合并重复条目，`S` 表示含以空字符结尾的字符串，`I` 表示 `Inf` 是节表索引。其余标志见回显末尾的 `Key to Flags`。 |
> | `Lk` | 关联节的索引，具体关联由 `Type` 决定。例如 `.rela.text` 的 `10` 指向它使用的 `.symtab`，`.symtab` 的 `11` 指向保存符号名的 `.strtab`。 |
> | `Inf` | 随节类型变化的附加信息。`.rela.text` 的 `1` 指向重定位所作用的 `.text`。`.symtab` 的 `4` 则是第一条非局部符号的索引。 |
> | `Al` | 节的对齐要求，以十进制字节数显示。`.data` 的 `4` 表示要求 4 字节对齐，`0` 和 `1` 都表示无额外对齐限制。 |

节表里已经出现了存放指令的 `[1] .text`、存放已初始化数据的 `[3] .data` 和存放未显式初始化数据的 `[4] .bss`。读表时有两个关键点需要注意：

- **`Off` 才是文件里的位置**：因为 `sections.o` 尚未链接，各节还不知道将来会被加载到进程虚拟内存的什么地址，所以 `Address` 暂为 `0`；节内容在当前 `.o` 文件中的位置由 `Off` 给出。
- **`.bss` 不占文件空间**：`[4] .bss` 与 `[5] .comment` 的 `Off` 同为 `0x84`，但两者并没有重叠。`.bss` 的 `Type` 是 `NOBITS`，`Size=0x4` 只记录它将来在内存里需要预留 4 字节（默认清零），文件里不保存这 4 个零字节；从 `0x84` 开始的 `0x2e` 字节全部属于 `.comment`。
****
### 3. 读取符号表（Symbol Table）

```bash
readelf -W -s sections.o
```

回显：
```bash
$ readelf -W -s sections.o

Symbol table '.symtab' contains 7 entries:
   Num:    Value          Size Type    Bind   Vis      Ndx Name
     0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND 
     1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS main.c
     2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
     3: 0000000000000000    31 FUNC    LOCAL  DEFAULT    1 add_bias
     4: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    3 bias
     5: 0000000000000000     4 OBJECT  GLOBAL DEFAULT    4 scratch
     6: 000000000000001f    30 FUNC    GLOBAL DEFAULT    1 main
```

> [!TIP]
> **怎么读 `readelf -W -s` 的符号表**
>
> 首行说明当前显示的是 `.symtab`，共有 7 个条目，包括编号为 `0` 的保留条目。节表中 `.symtab` 的 `Size=0xa8`，每项 `ES=0x18` 字节，两者相除正好是 7。
>
> | 字段 | 含义与本次回显示例 |
> | --- | --- |
> | `Num` | 条目在当前符号表中的索引。例如 `main` 是第 `6` 号符号。 |
> | `Value` | 符号值，以十六进制显示。在本次 `ET_REL` 目标文件中，定义在普通节中的函数或变量，其 `Value` 表示**相对于所在节开头的字节偏移**。`main` 的 `Ndx=1`、`Value=0x1f`，表示它从 `.text` 内偏移 `0x1f` 处开始。 |
> | `Size` | 符号关联的实体大小，本次以十进制字节数显示。`add_bias` 的函数代码占 31 字节，`bias` 和 `scratch` 各占 4 字节。`0` 可表示没有大小信息，也可用于没有对应字节范围的条目。 |
> | `Type` | 符号所代表的实体类型。`FUNC` 表示函数，`OBJECT` 表示数据对象，`SECTION` 表示节，`FILE` 记录源文件名，`NOTYPE` 表示类型未指定。 |
> | `Bind` | 绑定属性，决定链接器处理符号时的作用范围。`LOCAL` 仅在定义它的目标文件内参与符号解析，例如声明为 `static` 的 `add_bias`。`GLOBAL` 可参与不同目标文件之间的符号解析，例如 `main`、`bias` 和 `scratch`。 |
> | `Vis` | ELF 可见性属性。`DEFAULT` 表示采用默认可见性规则，仍要结合 `Bind` 来读。例如 `add_bias` 虽然显示 `DEFAULT`，其 `LOCAL` 绑定依然将它限制在当前目标文件内。 |
> | `Ndx` | 定义该符号的节索引或特殊标记。数字对应节表的 `[Nr]`，例如 `3` 对应 `.data`，`4` 对应 `.bss`。`UND` 表示未定义，本次出现在第 `0` 号保留条目中。`ABS` 表示绝对标记，本次用于记录源文件名的 `FILE` 条目。 |
> | `Name` | 显示的符号名称，例如 `add_bias`、`bias`、`main`。`SECTION` 条目显示对应的节名，如 `.text`，`FILE` 条目显示源文件名 `main.c`。 |

四个符号正好各归其位：

1. **`add_bias`**（第 `3` 项）：
      - `Ndx=1` 指向 `.text`，`Value=0x0`、`Size=31`；
      - 由于加了 `static`，它的 `Bind` 是 `LOCAL`，只在本文件内参与符号解析。
2. **`main`**（第 `6` 项）：
      - `Ndx=1` 同样在 `.text`，`Bind=GLOBAL`，`Value=0x1f`（十进制 `31`）、`Size=30`。
      - 它正好紧接在 `add_bias` 之后，两者大小之和 `0x1f + 0x1e = 0x3d`，恰好等于节表中 `.text` 的 `Size=0x3d`。
3. **`bias`**（第 `4` 项）：
      - `Ndx=3` 指向 `.data`，`Bind=GLOBAL`，`Value=0x0`、`Size=4`。
4. **`scratch`**（第 `5` 项）：
      - `Ndx=4` 指向 `.bss`，`Bind=GLOBAL`，`Value=0x0`、`Size=4`。

到这里，定位一个符号所需的信息就齐了：节表给出了**节在文件中的起点 `Off`**，符号表给出了**符号在节内的偏移 `Value`**。只要把两者相加（`Off + Value`），就能算出符号在 `.o` 文件中的字节位置。

### 4. 读取 `bias` 的初始字节

可以用这套方法检查核对 `bias` 这个变量值：
- 符号表里 `bias` 的 `Ndx=3`、`Value=0`、`Size=4`，说明它占用 `.data` 节开头的 4 字节；
- 节表给出 `[3] .data` 的 `Off=0x80`，因此它的初始字节从文件偏移 `0x80 + 0 = 0x80` 开始。
- 下面直接导出 `.data` 节的内容来验证（而 `scratch` 所在的 `.bss` 是 `NOBITS` 节，文件中没有字节可导出）：

```bash
readelf -W -x .data sections.o
```

回显：
```bash
$ readelf -W -x .data sections.o

Hex dump of section '.data':
  0x00000000 07000000                            ....
```

> [!TIP]
> **怎么读 `readelf -W -x .data` 的十六进制回显**
>
> 首行 `Hex dump of section '.data'` 确认当前显示的是 `.data` 节的内容。
>
> | 回显 | 含义与本次回显示例 |
> | --- | --- |
> | `0x00000000` | 本行第一个字节的显示地址。本次 `.data` 的 `Address` 为 `0`，因此首行从 `0` 显示。要在 `sections.o` 文件中定位这 4 个字节，查节表的 `Off=0x80`。 |
> | `07000000` | 按文件中的顺序显示原始字节，每两个十六进制数字表示一个字节。拆开是 `07 00 00 00`，共 4 字节，与节表的 `Size=0x4` 一致。按 ELF 头标示的小端序将这 4 字节读成整数，得到 `bias` 的初值 `7`。 |
> | `....` | 同一组字节的字符预览。每个不可打印的字节显示为一个点。 |

上面我们靠 `readelf -S` 和 `readelf -s` 分别打印出节表与符号表，再手工算出 `bias` 的位置。但如果把 `sections.o` 看作一串连续的原始字节，工具本身（或链接器）**究竟是怎样从文件第 0 个字节出发，一步步找到某个符号（比如 `main`）对应字节的？**

下面先把 `sections.o` 的整份文件布局画出来，再顺着字段走一遍完整的查找路径。

## 重新审视目标文件的布局

把前面 `readelf -h` 和 `readelf -S` 读出的偏移按从低到高排成一条线，整份 `sections.o` 共有 1592 字节（`0x638`），可以分成 A～F 六个区块。其中 ELF 头（A）在最前，节头表（F）在最后，代码节、数据及其他节、符号表和字符串表（B～E）排在中间（框内每一行约代表 80 字节，分隔线旁标注实际文件偏移）：

> 整份文件的大小可以直接从 ELF 头推算：`Start of section headers = 760` 字节（`0x2f8`），共有 `13` 个节头，每个节头占 `64` 字节。由于节头表位于文件末尾，文件总大小即为 `760 + 64 × 13 = 1592` 字节（`0x638`），可以用 `wc -c < sections.o` 验证。

```text
0x000  +--------------------------------------------+
       | A: ELF header (64 B, 4.02%), e_entry=0x0   |
0x040  +--------------------------------------------+ <--------------------------+
       | B: .text + padding (64 B, 4.02%)           |                            |
       |    main bytes @ 0x5f (= 0x40 + 0x1f)       |                            |
0x080  +--------------------------------------------+ <--------------------+     |
       | C: .data, other sections                   |                      |     |
       |    and padding (176 B, 11.06%)             |                      |     |
       |    bias bytes @ 0x80 (= 0x80 + 0x0)        |                      |     |
0x130  +--------------------------------------------+ <--------------+     |     |
       | D: .symtab entries @ 0x130 (168 B, 10.55%) |                |     |     |
       |    main entry: Ndx=1, Value=0x1f           |                |     |     |
0x1d8  +--------------------------------------------+                |     |     |
       | E: String tables, relocations              |                |     |     |
       |    and padding (288 B, 18.09%)             |                |     |     |
       |                                            |                |     |     |
       |                                            |                |     |     |
0x2f8  +--------------------------------------------+                |     |     |
       | F: Section header table (832 B, 52.26%)    |                |     |     |
       |    13 section headers x 64 B               |                |     |     |
       |    [1] .text   @ 0x338                     | -- Off=0x40 ---|-----|-----+
       |    [3] .data   @ 0x3b8                     | -- Off=0x80 ---|-----+
       |                                            |                |
       |                                            |                |
       |                                            |                |
       |    [10] .symtab @ 0x578                    | -- Off=0x130 --+
       |                                            |
0x638  +--------------------------------------------+  EOF
```

| 区块  | 区块名       | 文件偏移范围（不含右端）      | 字节数 |   文件占比 | 内容与依据                                                                                                                        |
| --- | --------- | ----------------- | --: | -----: | ---------------------------------------------------------------------------------------------------------------------------- |
| A   | ELF 头     | `0x000` 至 `0x040` |  64 |  4.02% | ELF 文件头（含魔数、类型、节表偏移等），见 `Size of this header`                                                                                |
| B   | 代码节       | `0x040` 至 `0x080` |  64 |  4.02% | `.text`（61 字节）及末尾 3 字节对齐填充；见 `[1] .text`（`Off=0x40`、`Size=0x3d`）与 `.data` 4 字节对齐                                             |
| C   | 数据与其他节    | `0x080` 至 `0x130` | 176 | 11.06% | `.data`（4 字节）、`.comment`、`.note.gnu.property`、`.eh_frame` 及对齐填充；范围自 `[3] .data`（`Off=0x80`）至 `[8] .eh_frame`（`0x0d8 + 0x58`） |
| D   | 符号表       | `0x130` 至 `0x1d8` | 168 | 10.55% | `.symtab` 的 7 条符号记录（每条 24 字节）；见节表 `Off=0x130`、`Size=0xa8`                                                                    |
| E   | 字符串表与重定位表 | `0x1d8` 至 `0x2f8` | 288 | 18.09% | `.strtab`、`.rela.text`、`.rela.eh_frame`、`.shstrtab` 及两处对齐填充；由节表对应 `Off` 与 `Size` 推算                                          |
| F   | 节表        | `0x2f8` 至 `0x638` | 832 | 52.26% | 13 条节头记录（每条 64 字节）；见 `There are 13 section headers, starting at offset`                                                      |

## 沿字段查找字节

顺着前面布局图中的 `A（ELF 头）→ F（节表）→ D（符号表）→ F（节表）→ B（.text 节内容）` 路径，下面以`main`函数为例，分四步追踪机器码在 `sections.o` 中的实际字节位置。

### 步骤 1：从 ELF 头（A）定位节表（F）

```text
+-------------------------------------+       +----------------------------------------------+
| A: ELF Header (0x000, 64 B)         |       | F: Section Header Table (0x2f8, 13 x 0x40 B) |
+-------------------------------------+       +----------------------------------------------+
| Start of section headers: 0x2f8     |------>| [ 0] NULL       @ 0x2f8 (+ 0 * 0x40)         |
| Size of section headers : 64 B      |       | [ 1] .text      @ 0x338 (+ 1 * 0x40)         |
| Number of headers       : 13        |       | ...                                          |
|                                     |       | [10] .symtab    @ 0x578 (+10 * 0x40)         |
|                                     |       | [12] .shstrtab  @ 0x5f8 (+12 * 0x40)         |
+-------------------------------------+       +----------------------------------------------+
```

`readelf -h sections.o` 给出节表起点 `0x2f8`（760 字节）、单条节头大小 `0x40`（64 字节）和总条目数 `13`。由此可以直接按固定步长定位任意编号为 `[Nr]` 的节头：`0x2f8 + Nr × 0x40`。

### 步骤 2：在节表（F）找到符号表节头，跳入符号表（D）

```text
+------------------------------------+       +------------------------------------------+
| F: Section Header [10] @ 0x578     |       | D: .symtab (0x130, 7 x 0x18 B = 0xa8 B)  |
+------------------------------------+       +------------------------------------------+
| Name: .symtab   Type: SYMTAB       |       | Num  Offset  Name                        |
| Off = 0x130                        |------>|   0  0x130   (reserved)                  |
| Size = 0xa8 (168 B)                |       |   1  0x148   main.c                      |
| ES   = 0x18 (24 B / entry)         |       |   2  0x160   .text                       |
|                                    |       |   3  0x178   add_bias                    |
|                                    |       |   4  0x190   bias                        |
|                                    |       |   5  0x1a8   scratch                     |
|                                    |       |   6  0x1c0   main                        |
+------------------------------------+       +------------------------------------------+
```

节头编号 `[Nr]` 只表示节表里的顺序，与节数据在文件中的物理先后无关。`[10] .symtab` 的节头位于文件末尾的 `0x2f8 + 10 × 0x40 = 0x578`，读出 `Off = 0x130` 与 `ES = 0x18` 后，折返至文件前部的 `0x130`，按每条 24 字节顺序读取全部 7 条符号记录。

### 步骤 3：在符号表（D）读取 `main`，按 `Ndx` 回到节表（F）

```text
+--------------------------------------+       +--------------------------------------+
| D: .symtab Entry Num=6 @ 0x1c0       |       | F: Section Header [1] @ 0x338        |
+--------------------------------------+       +--------------------------------------+
| Name  = main (Bind: GLOBAL)          |       | Section header @ 0x2f8 + 1 * 0x40    |
| Ndx   = 1                            |------>| [ 1] .text (Type: PROGBITS)          |
| Value = 0x1f (in-section off)        |       | Off  = 0x040                         |
| Size  = 30 (0x1e B)                  |       | Size = 0x03d (61 B)                  |
+--------------------------------------+       +--------------------------------------+
```

`main` 在符号表中的索引 `Num = 6`，因此这条记录位于 `0x130 + 6 × 0x18 = 0x1c0`。符号记录本身不存机器指令，而是给出两条关键定位字段：用 `Ndx = 1` 回查节表里的 `[1] .text` 节头（`0x2f8 + 1 × 0x40 = 0x338`），并记下它在节内的偏移 `Value = 0x1f` 和大小 `30` 字节（`0x1e`）。

### 步骤 4：合并 `.text` 起点与 `Value`，定位 `main` 机器码（B）

```text
+--------------------------+
| F: [1] .text Off = 0x40  |--------------+
+--------------------------+              |   +---------------------+
                                          +->| 0x40 + 0x1f = 0x5f  |
+--------------------------+              |   +---------------------+
| D: main Value = 0x1f     |--------------+
+--------------------------+

B: .text in sections.o (Total Size: 0x3d = 61 B)

File Off:   0x40                             0x5f                           0x7d
Sec  Off:   +0x00                            +0x1f                          +0x3d
            +--------------------------------+------------------------------+
            | add_bias()                     | main()                       |
            | 31 B (0x1f)                    | 30 B (0x1e)                  |
            +--------------------------------+------------------------------+
                                             ^
                                             +--- main() machine code starts @ 0x5f
```

把 `[1] .text` 的文件起点 `Off = 0x40` 与 `main` 的节内偏移 `Value = 0x1f` 相加，得到 `main` 机器码在区块 `B` 中的起点为 `0x40 + 0x1f = 0x5f`，紧接在 `add_bias`（`0x40`～`0x5f`）之后，覆盖 `0x5f`～`0x7d`（不含右端）。注意区分两个位置：`0x1c0` 存的是 `main` 的符号表记录，`0x5f` 存的才是 `main` 的机器码。

## 小结

在这份尚未链接的 `ET_REL` 目标文件里，程序没有入口地址（`Entry point address = 0x0`），各节也没有分配运行时虚拟地址（`Address` 全为 `0`），定位任何函数或有初值的数据（`main`、`add_bias`、`bias`）都依赖上面这套 `Ndx` + `Off` + `Value` 的文件偏移算式；而未显式初始化的 `scratch` 落在 `NOBITS` 类型的 `.bss` 节，文件中不占字节，只需记录内存大小 `4` 字节。此外，节表中出现的 `[2] .rela.text`（`Type=RELA`，`Inf=1` 指向 `.text`）留待链接阶段使用——如何把跨文件引用的符号地址和重定位表补进最终指令与数据中，见[第 3 部分：链接与重定位](03_link_and_relocation.md)。

## 参考链接

- [ELF gABI 节表](https://gabi.xinuos.com/elf/03-sheader.html)
- [符号表](https://gabi.xinuos.com/elf/05-symtab.html)
