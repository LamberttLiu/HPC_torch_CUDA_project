"""Nested Device ELF inside Host object file and linked PIE executable."""
from theme import (canvas, bilingual, bilingual_in_box, box, arrow, save, text,
                   RED, SKY, INK, GRAY, LINE, BLUE_LIGHT, RED_LIGHT)


def draw_container(ax, x, title_zh, title_en, text_zh, text_en,
                   data_zh, data_en, sec_header, inner_zh, reloc_side="left"):
    w = 716
    box(ax, x, 224, w, 684, "white", LINE, radius=16, lw=1.6)
    bilingual(ax, x + w / 2, 240, title_zh, title_en, INK, size=24)

    box(ax, x + 38, 332, w - 76, 106, "#FAFAFA", LINE, radius=8, lw=1.4)
    bilingual_in_box(ax, x + 38, 332, w - 76, 106, text_zh, text_en, INK, size=20)

    box(ax, x + 38, 462, w - 76, 126, RED_LIGHT, RED, radius=8, lw=1.5)
    bilingual_in_box(ax, x + 38, 462, w - 76, 126, data_zh, data_en, RED, size=19)

    box(ax, x + 38, 628, w - 76, 246, BLUE_LIGHT, SKY, radius=10, lw=1.8)
    text(ax, x + w / 2, 646, sec_header, 20, INK, ha="center")

    box(ax, x + 68, 696, w - 136, 154, "white", SKY, radius=8, lw=1.5)
    bilingual_in_box(ax, x + 68, 696, w - 136, 154,
                     inner_zh, ".text: 2160 B hello_world() · .ascend.meta.*", INK, size=19)

    if reloc_side == "left":
        arrow(ax, [(x + 38, 525), (x + 16, 525), (x + 16, 658), (x + 38, 658)], RED)
    else:
        arrow(ax, [(x + w - 38, 525), (x + w - 16, 525),
                   (x + w - 16, 658), (x + w - 38, 658)], RED)


def main():
    fig, ax = canvas("外层 Host ELF 嵌套 Device ELF 与链接前后对照",
                     "Nested Device ELF Inside Host Object and PIE Executable")

    draw_container(
        ax, 76,
        "目标文件 hello_world.cpp.o", "Relocatable object · AArch64",
        "Host 代码（含 main 与 64 B hello_world 桩）", ".text: Host code (64 B stub)",
        "fatbinDataLength = 7152 B · Ptr = 0", ".data + .rela.data: static reloc to section",
        ".aicore_binary · Off = 0x700 · Size = 7152 B",
        "内层 Device ELF（魔数 7f 45 4c 46）",
        reloc_side="left",
    )

    draw_container(
        ax, 1128,
        "可执行文件 demo", "PIE executable · AArch64",
        "Host 代码（含链接后的运行库封装）", ".text: Host code + linked wrappers",
        "动态重定位 R_AARCH64_RELATIVE（PT_LOAD RW）", "Loaded at base B -> ptr = B + 0x62f00",
        ".aicore_binary · Off = 0x32f00 · VA = 0x62f00",
        "内层 Device ELF（内容未变，7152 B）",
        reloc_side="right",
    )

    # Center bridge between object and executable
    bilingual(ax, 960, 294, "Host 链接", "Host link", INK, size=22)
    arrow(ax, [(808, 385), (1112, 385)], INK)

    bilingual(ax, 960, 660, "7152 字节逐字节一致", "cmp: identical (7152 B)", SKY, size=20)
    arrow(ax, [(960, 751), (808, 751)], SKY, dashed=True)
    arrow(ax, [(960, 751), (1112, 751)], SKY, dashed=True)

    bilingual(ax, 960, 956,
              "离线提取按文件偏移（Off）；进程访问按加载后虚拟地址（B + 0x62f00，由重定位推导，未读进程内存）",
              "Extract by file offset (Off); runtime address B + 0x62f00 inferred from relocation",
              GRAY, size=19)
    save(fig, __file__)


if __name__ == "__main__":
    main()
