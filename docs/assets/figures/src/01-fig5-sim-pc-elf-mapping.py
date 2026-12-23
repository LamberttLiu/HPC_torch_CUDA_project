"""Mapping simulator PC trace back to little-endian bytes in Device ELF .text."""
from theme import (canvas, bilingual, bilingual_in_box, box, arrow, save, text,
                   RED, SKY, INK, GRAY, LINE, BLUE_LIGHT, RED_LIGHT)


def main():
    fig, ax = canvas("SIM 指令日志与 Device ELF 字节映射校验",
                     "Mapping Simulator PC Trace Back to Embedded Device ELF (.text)")

    # Left panel: simulator trace
    box(ax, 76, 224, 580, 486, "white", LINE, radius=16, lw=1.6)
    bilingual(ax, 366, 242, "SIM 指令日志（core0.veccore0）",
              "Simulator trace (.instr_log.dump)", INK, size=22)

    box(ax, 108, 338, 516, 122, "#FAFAFA", LINE, radius=8, lw=1.4)
    bilingual_in_box(ax, 108, 338, 516, 122,
                     "PC: 0x1154a000（首条指令）", "Binary: 0x073a7fc0  MOV_XD_IMM", INK, size=20)

    box(ax, 108, 488, 516, 122, BLUE_LIGHT, SKY, radius=8, lw=2.0)
    bilingual_in_box(ax, 108, 488, 516, 122,
                     "PC: 0x1154a004（偏移 +4）", "Binary: 0x077b0010  MOVK", INK, size=20)

    bilingual(ax, 366, 636, "8 份非空日志 · 每份 287 条记录",
              "8 non-empty logs · 287 records each", GRAY, size=18)

    # Center panel: offset formula
    box(ax, 714, 354, 452, 256, RED_LIGHT, RED, radius=12, lw=1.6)
    bilingual(ax, 940, 384, "按 PC 计算文件偏移", "File offset from PC", INK, size=22)
    text(ax, 940, 476, "Off = 0xe8 + (PC - 0x1154a000)", 21, INK, ha="center")
    text(ax, 940, 532, "0x1154a004 -> Off = 0xec", 23, RED, ha="center")

    arrow(ax, [(624, 549), (714, 549)], SKY)
    arrow(ax, [(1166, 549), (1266, 549)], RED)

    # Right panel: extracted Device ELF bytes
    box(ax, 1224, 224, 620, 486, "white", LINE, radius=16, lw=1.6)
    bilingual(ax, 1534, 242, "内嵌 Device ELF（obj.bin · .text）",
              "Extracted Device ELF (.text from 0xe8)", INK, size=22)

    xs = [1268 + i * 138 for i in range(4)]
    for x, off, byte in zip(xs, ["0xe8", "0xe9", "0xea", "0xeb"], ["c0", "7f", "3a", "07"]):
        text(ax, x + 59, 336, off, 18, GRAY, ha="center")
        box(ax, x, 366, 118, 72, "#FAFAFA", LINE, radius=6, lw=1.3)
        text(ax, x + 59, 402, byte, 26, INK, ha="center", va="center")

    row2_labels = ["0xec (低)", "0xed", "0xee", "0xef (高)"]
    row2_bytes = ["10", "00", "7b", "07"]
    for x, off, byte in zip(xs, row2_labels, row2_bytes):
        text(ax, x + 59, 464, off, 18, SKY, ha="center")
        box(ax, x, 496, 118, 92, BLUE_LIGHT, SKY, radius=6, lw=2.0)
        text(ax, x + 59, 542, byte, 30, INK, ha="center", va="center")

    # Right-to-left arrow showing little-endian decoding
    arrow(ax, [(1760, 614), (1308, 614)], RED)
    bilingual(ax, 1534, 632, "小端序反读 → 0x077b0010（匹配）",
              "Little-endian 32-bit word: 0x077b0010", RED, size=19)

    # Bottom summary strip
    box(ax, 76, 752, 1768, 132, "#FAFAFA", LINE, radius=12, lw=1.4)
    ax.plot([960, 960], [774, 862], color=LINE, lw=1.5)
    bilingual_in_box(ax, 76, 752, 884, 132,
                     "全量比对：8 × 287 = 2296 条记录全部匹配",
                     "All 2,296 trace records match .text", INK, size=23)
    bilingual_in_box(ax, 960, 752, 884, 132,
                     "覆盖范围：去重涉及 287 / 540 个四字节位置",
                     "287 of 540 distinct 4-byte slots · no NPU trace", GRAY, size=21)

    bilingual(ax, 960, 956,
              "按 PC 计算偏移可避免分支跳转与日志乱序引起的整体错位",
              "PC-based indexing stays aligned across branches and trace reordering",
              GRAY, size=19)
    save(fig, __file__)


if __name__ == "__main__":
    main()
