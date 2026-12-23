"""Follow one SIM instruction from increasing file offsets to a 32-bit word."""
from theme import canvas, box, save, text, tint, SKY, RED, GRAY, INK, CHARCOAL, LINE
from matplotlib.path import Path
from matplotlib.patches import PathPatch, FancyArrowPatch


PC_BASE, PC = 0x1154a000, 0x1154a004
TEXT_START = 0xe8
OFFSET = TEXT_START + PC - PC_BASE
DATA = bytes.fromhex("10 00 7b 07")
BINARY = 0x077b0010


def address_step(ax, x, label, start, end):
    text(ax, x, 292, label, 30, GRAY, va="center")
    text(ax, x + 338, 292, hex(start), 32, role="code", ha="right", va="center")
    ax.add_patch(FancyArrowPatch((x + 360, 292), (x + 532, 292),
                                 color=INK, arrowstyle="-|>", mutation_scale=19, lw=2))
    text(ax, x + 446, 256, f"+{end - start} B", 27, role="code", ha="center", va="center")
    text(ax, x + 554, 292, hex(end), 32, RED, role="code", va="center")


def byte_lane(ax, i, byte, color):
    # Least significant byte at the lowest address, rightmost in hex notation.
    pitch, width = 302, 272
    x = 960 + (i - 1.5) * pitch
    dest = 1920 - x
    top, bottom = 552, 794
    a, b = x - width / 2, dest - width / 2
    path = Path([(a, top), (a, top + 95), (b, bottom - 95), (b, bottom),
                 (b + width, bottom), (b + width, bottom - 95),
                 (a + width, top + 95), (a + width, top), (a, top)],
                [Path.MOVETO, *[Path.CURVE4] * 3, Path.LINETO,
                 *[Path.CURVE4] * 3, Path.CLOSEPOLY])
    ax.add_patch(PathPatch(path, facecolor=tint(color, 0.50),
                           edgecolor="white", lw=4, zorder=1 + (3 - i) / 10))
    text(ax, x, 392, hex(OFFSET + i), 30, RED if i == 0 else GRAY, role="code", ha="center")
    for cx, y in [(x, top - 114), (dest, bottom)]:
        tile = box(ax, cx - width / 2, y, width, 114, color, color, radius=5, lw=0)
        tile.set_zorder(2)
        text(ax, cx, y + 57, f"{byte:02x}", 38, INK if color in (SKY, LINE) else "white",
             ha="center", va="center", role="code")


def main():
    assert int.from_bytes(DATA, "little") == BINARY
    fig, ax = canvas("四个字节怎样对应 SIM 日志中的机器码？",
                     "Reading a Little-Endian Instruction from the Device ELF")
    address_step(ax, 144, "SIM PC", PC_BASE, PC)
    address_step(ax, 1064, "文件偏移", TEXT_START, OFFSET)
    ax.plot([104, 1816], [352, 352], c=LINE, lw=1)
    text(ax, 306, 495, "Device ELF", 32, ha="right", va="center")
    text(ax, 306, 851, "SIM Binary", 32, ha="right", va="center")
    for i, (byte, color) in enumerate(zip(DATA, [RED, SKY, CHARCOAL, LINE])):
        byte_lane(ax, i, byte, color)
    text(ax, 1640, 495, "地址递增", 28, GRAY, va="center")
    ax.add_patch(FancyArrowPatch((1638, 532), (1780, 532), color=GRAY,
                                 arrowstyle="-|>", mutation_scale=17, lw=2))
    text(ax, 1640, 851, "最低字节", 28, RED, va="center")
    text(ax, 960, 958, f"小端序读数  `0x{BINARY:08x}`", 34, ha="center")
    save(fig, __file__)


if __name__ == "__main__":
    main()
