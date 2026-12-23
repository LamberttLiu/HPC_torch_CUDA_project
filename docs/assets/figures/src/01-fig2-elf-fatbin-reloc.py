"""Compare the embedded Device ELF before and after the Host link."""
from theme import canvas, box, save, text, tint, SKY, RED, GRAY, INK, LINE, CHARCOAL
from matplotlib.patches import FancyArrowPatch, PathPatch, Polygon
from matplotlib.path import Path


# Selected contents from the NPU build report, §7.2. Widths are schematic.
WIDTH = 744
HEIGHT = 184
HOST_LEFT, HOST_RIGHT = 400, 1840
TEXT_WIDTH = 244
DATA_WIDTH = HOST_RIGHT - HOST_LEFT - TEXT_WIDTH - WIDTH


def device_elf(ax, start, y):
    """Both Host files contain exactly the same inner ELF."""
    box(ax, start, y, WIDTH, HEIGHT, SKY, SKY, radius=0, lw=0)
    text(ax, start + WIDTH / 2, y + 36, "Device ELF", 34, ha="center", va="center")
    light = tint(SKY, 0.78)
    parts = [
        (172, "文件头", "7f 45 4c 46", light),
        (220, "`.text` · `2160 B`", "hello_world()", CHARCOAL),
        (138, "只读数据", ".rodata", light),
        (186, "元数据", ".ascend.meta", light),
    ]
    x = start + 14
    for width, title, detail, fill in parts:
        color = "white" if fill == CHARCOAL else INK
        box(ax, x + 2, y + 70, width - 4, 100, fill, fill, radius=4, lw=0)
        text(ax, x + width / 2, y + 99, title, 26, color, ha="center", va="center")
        text(ax, x + width / 2, y + 142, detail, 23, color,
             ha="center", va="center", role="code")
        x += width


def host_text(ax, y):
    """64 B is the size of the Host function, not the size of its whole section."""
    cx = HOST_LEFT + TEXT_WIDTH / 2
    text(ax, cx, y + 36, "Host `.text`", 29, ha="center", va="center")
    box(ax, HOST_LEFT + 14, y + 70, TEXT_WIDTH - 28, 100, "white", LINE, radius=4)
    text(ax, cx, y + 99, "hello_world", 26, ha="center", va="center", role="code")
    text(ax, cx, y + 142, "64 B", 25, ha="center", va="center", role="code")


def host_data(ax, y, start, linked):
    """The pointer slot is zero on disk. Relocations identify the target."""
    x = start - DATA_WIDTH if linked else start + WIDTH
    cx = x + DATA_WIDTH / 2
    text(ax, cx, y + 36, "Host `.data`", 29, ha="center", va="center")
    box(ax, x + 14, y + 70, DATA_WIDTH - 28, 100, "white", LINE, radius=4)
    text(ax, cx, y + 99, "fatbinDataPtr = 0", 24, RED, ha="center", va="center", role="code")
    text(ax, cx, y + 142, "fatbinDataLength = 7152 B", 24, ha="center", va="center", role="code")

    # Route each relocation to the first byte, independently of the length bracket.
    if linked:
        px = start - 50
        bend, end = y - 46, y - 3
        label = "装载后指针（推导） `B + 0x62f00`"
        tx, ty = px - 250, bend - 12
    else:
        px = x + 32
        bend, end = y + HEIGHT + 46, y + HEIGHT + 3
        label = "重定位目标"
        tx, ty = cx, bend - 10
    origin = cx + 132 if linked else cx - 132
    ax.plot([origin, px, px, start], [y + 99, y + 99, bend, bend], color=RED, lw=1.8, ls="--")
    ax.add_patch(FancyArrowPatch((start, bend), (start, end), arrowstyle="-|>",
                                 mutation_scale=19, lw=1.8, color=RED, shrinkA=0, shrinkB=0))
    text(ax, tx, ty, label, 26, RED, ha="center", va="center")


def host_file(ax, y, start, name, stage, offset, *, linked):
    direction = 1 if linked else -1
    center = y + HEIGHT / 2
    text(ax, 206, center - 26, stage, 34, ha="center", va="center")
    text(ax, 206, center + 26, name, 29, GRAY, ha="center", va="center", role="code")
    box(ax, HOST_LEFT, y, HOST_RIGHT - HOST_LEFT, HEIGHT, "#EEF1F4", LINE, radius=8, lw=1.5)
    host_text(ax, y)
    device_elf(ax, start, y)
    host_data(ax, y, start, linked)

    # The point of the flag marks the file offset of the very first byte.
    edge = center + direction * HEIGHT / 2
    tip = edge + direction * 34
    ax.plot([start, start], [y, y + HEIGHT], c=RED, lw=3, solid_capstyle="butt")
    ax.add_patch(Polygon([(start, edge), (start - 16, tip), (start + 16, tip)],
                         facecolor=RED))
    label_y = tip + direction * 34
    box(ax, start - 141, label_y - 35, 282, 70, RED, RED, radius=7, lw=0)
    text(ax, start, label_y, f"偏移 `{offset}`", 32, "white", ha="center", va="center")

    # fatbinDataLength spans the Host section, including the inner ELF header.
    end = start + WIDTH
    guide = edge + direction * 22
    mid = start + WIDTH / 2
    ax.plot([end, end], [guide + direction * 9, edge + direction * 3], color=GRAY, lw=1.5)
    for a, b in [(mid - 60, start + 8), (mid + 60, end)]:
        ax.add_patch(FancyArrowPatch((a, guide), (b, guide), arrowstyle="-|>",
                                     color=GRAY, lw=1.5, mutation_scale=15, shrinkB=0))
    text(ax, mid, guide, "7152 B", 25, INK, role="code", ha="center", va="center")
    text(ax, mid, label_y, ".aicore_binary", 32,
         role="code", ha="center", va="center")


def main():
    fig, ax = canvas("链接后，Device ELF 换了位置，内容不变",
                     "Same Device ELF at a Different File Offset")
    left = HOST_LEFT + TEXT_WIDTH
    right = HOST_RIGHT - WIDTH
    top, bottom = 328, 718
    a, b = top + HEIGHT, bottom
    # Connect both edges of the same sequence of bytes through the link.
    path = Path([(left, a), (left, a + 86), (right, b - 86), (right, b),
                 (right + WIDTH, b), (right + WIDTH, b - 86),
                 (left + WIDTH, a + 86), (left + WIDTH, a)],
                [Path.MOVETO, *[Path.CURVE4] * 3, Path.LINETO, *[Path.CURVE4] * 3])
    ax.add_patch(PathPatch(path, facecolor=tint(SKY, 0.78), edgecolor="none"))
    host_file(ax, top, left, "hello_world.cpp.o", "链接前", "0x700", linked=False)
    host_file(ax, bottom, right, "demo", "链接后", "0x32f00", linked=True)
    ax.add_patch(FancyArrowPatch((206, a + 12), (206, b - 12),
                                 arrowstyle="simple,head_width=34,head_length=30,tail_width=7",
                                 color=INK, lw=0))
    text(ax, (left + right + WIDTH) / 2, (a + b) / 2, "内容逐字节一致",
         34, ha="center", va="center")
    save(fig, __file__)


if __name__ == "__main__":
    main()
