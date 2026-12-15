---
creat_time: 2026-12-12
last_edit_time: 2026-12-12
description: 把 01–05 在普通 Linux C 产物上验证过的 ELF 分析方法，回放到 Ascend C Hello World 的 NPU 构建产物。
---
# 第 6 部分：回到 Ascend C Hello World

前五部分从 C 源码生成目标文件（[01](01_obj_from_src_to_elf.md)），再依次分析节表与符号表（[02](02_sections_and_symbols.md)）、静态链接与重定位（[03](03_link_and_relocation.md)）、PIE 与共享库（[04](04_pie_and_shared_libs.md)）以及动态加载与运行时绑定（[05](05_from_link_to_load.md)）。这一部分把同一套方法放回 Ascend C Hello World 的构建产物上复盘。

先用已有的 [NPU 构建报告](../../hello_world/report/npu-build-hello-world-analysis.md) 核对自己的判断。复查原始产物时，从云端仓库根目录执行以下命令。原始产物不可用时，可以引用该报告中的命令与回显，并标明证据来自那次实验。

## 从构建动作找到外层 ELF

```bash
build=lab/hello_world/results/npu-build/build
obj="$build/CMakeFiles/demo.dir/hello_world.cpp.o"
demo="$build/demo"

cat "$build/CMakeFiles/demo.dir/link.txt"
readelf -h "$obj" "$demo"
readelf -W -l "$demo"
readelf -W -d "$demo"
```

先从构建日志分别找出生成 `.o` 和生成 `demo` 的两次毕昇调用，用 `link.txt` 核对链接输入。再给每个产物记录外层 ELF 的 `Type` 与 `Machine`。对 `demo`，像 [04](04_pie_and_shared_libs.md) 判断 `app-pie` 一样，核对 `FLAGS_1` 的 `PIE`，再记录 `INTERP` 和直接 `NEEDED` 依赖。

## 沿指针初始化的重定位定位内嵌节

```bash
readelf -W -S "$obj" "$demo"
readelf -W -s -C "$obj"
readelf -W -r "$obj"
readelf -W -x .aicore_binary "$obj" | head -n 8
readelf -W -x .aicore_binary "$demo" | head -n 8
```

1. 在 `.o` 的符号表找到 `fatbinDataPtr` 和 `fatbinDataLength`。像 [02](02_sections_and_symbols.md) 定位 `bias` 一样，用 `Ndx` 找所在节，再用 `Value` 找节内位置。
2. 像 [03](03_link_and_relocation.md) 追 `bias_ptr` 一样，用节表里的 `Inf` 和重定位的 `Offset` 定位对 `fatbinDataPtr` 指针槽的修补记录，并查看它引用的符号或节。
3. 对照 `.o` 与 `demo` 中 `.aicore_binary` 的 `Off`、`Size` 和起始字节。要断定两份产物的整节内容是否一致，使用已有报告中的整节摘要，或另行提取后比较。外层的 `Machine` 描述外层 ELF，内嵌节的起始 magic 可作为进一步解析内层格式的线索。

最后用一页记录串起构建命令、外层 ELF 类型、Host 的共享库依赖及 Device 数据在文件中的位置。把静态读取的证据与已有的 NPU 运行回显分别标注，便于回查每个结论来自哪条命令。

- [ELF gABI 程序头与加载段](https://gabi.xinuos.com/elf/08-pheader.html)
- [GNU readelf 手册](https://sourceware.org/binutils/docs/binutils/readelf.html)
