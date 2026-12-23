"""Map a SIM trace record to the corresponding bytes in obj.bin."""
from theme import (canvas, box, save, text, tint, SKY, RED, INK, CHARCOAL, LINE,
                   GRAY, bilingual_in_box)
from matplotlib.path import Path
from matplotlib.patches import PathPatch, FancyArrowPatch, Polygon

PC_BASE, PC = 0x1154a000, 0x1154a004
TEXT_START = 0xe8
OFFSET = TEXT_START + PC - PC_BASE
DATA = bytes.fromhex("10 00 7b 07")
BINARY = 0x077b0010
LEFT, RIGHT = 370, 1550
PITCH, WIDTH = 300, 280
TOP, BOTTOM = 615, 778
HEIGHT = 85


def label(ax, x, y, value, size=28, color=INK, *, code=False, ha="center"):
    return text(ax, x, y, value, size, color, ha=ha, va="center",
                role="code" if code else "body")


def advance(ax, x1, x2, y):
    mid = 900
    ax.plot([x1, mid - 53], [y, y], color=CHARCOAL, lw=1.7)
    label(ax, mid, y, f"+{PC-PC_BASE} B", 27, CHARCOAL, code=True)
    ax.add_patch(FancyArrowPatch((mid+53,y), (x2,y), arrowstyle="-|>",
                                 mutation_scale=17, lw=1.7, color=CHARCOAL))


def mapping(ax):
    for x in (635, 1165):
        ax.plot([x,x], [263,291], color="#93A1AB", lw=1.4, ls=(0,(3,3)))
    for y, title, start, end, pad in [
            (238, "SIM PC", PC_BASE, PC, 123),
            (316, "文件偏移", TEXT_START, OFFSET, 69)]:
        label(ax, 193, y, title, 30)
        label(ax, 635, y, hex(start), 33, code=True)
        label(ax, 1165, y, hex(end), 33, RED, code=True)
        advance(ax, 635+pad, 1165-pad, y)
    label(ax, 568, 316, "`.text` 起点", 25, GRAY, ha="right")
    label(ax, 193, 388, "obj.bin · .text", 28, code=True)
    for left, width, bg, caption in [(LEFT, 528, "#E4E9ED", "第一条指令"),
                                      (902, 526, SKY, "第二条指令"),
                                      (1432, 118, "#E4E9ED", "···")]:
        box(ax, left, 356, width, 64, bg, bg, radius=4, lw=0)
        label(ax, left+width/2, 388, caption, 28)
    for src, dest in [(902,LEFT),(1428,RIGHT)]:
        ax.plot([src, dest], [423, 472], color=GRAY, lw=1.25)
    ax.add_patch(Polygon([(902,420),(1428,420),(RIGHT,472),(LEFT,472)],
                         facecolor=tint(SKY,0.91), edgecolor="none", zorder=0))


def ribbon(ax, x, dest, color, i):
    half = 96
    x1, x2 = x-half, dest-half
    w = 2*half
    y1, y2 = TOP, BOTTOM
    # Draw the least significant byte above the other three ribbons.
    path = Path([(x1,y1), (x1,y1+57), (x2,y2-57), (x2,y2),
                 (x2+w,y2), (x2+w,y2-57), (x1+w,y1+57), (x1+w,y1), (x1,y1)],
                [Path.MOVETO, *[Path.CURVE4]*3, Path.LINETO, *[Path.CURVE4]*3, Path.CLOSEPOLY])
    ax.add_patch(PathPatch(path, facecolor=tint(color, [0.32,0.39,0.48,0.25][i]),
                           edgecolor="white", lw=3, zorder=1.5-i/10))


def byte_rows(ax):
    for i, (byte, color) in enumerate(zip(DATA, (RED, SKY, CHARCOAL, LINE))):
        x = LEFT+WIDTH/2+i*PITCH
        dest = LEFT+RIGHT-x
        ribbon(ax,x,dest,color,i)
        label(ax, x, 499, hex(OFFSET+i), 29, RED if not i else GRAY, code=True)
        for cx,y in ((x,TOP-HEIGHT),(dest,BOTTOM)):
            tile = box(ax, cx-WIDTH/2, y, WIDTH, HEIGHT, color, color, radius=5, lw=0)
            tile.set_zorder(2)
            label(ax, cx, y+HEIGHT/2, f"{byte:02x}", 40,
                  INK if color in (SKY,LINE) else "white", code=True)
    bilingual_in_box(ax, 68, TOP-HEIGHT, 250, HEIGHT, "文件字节", "Device ELF", size=(30,25))
    bilingual_in_box(ax, 68, BOTTOM, 250, HEIGHT, "小端序读数", "32-bit word", size=(30,25))
    label(ax, 1608, 550, "地址递增", 26, GRAY, ha="left")
    ax.add_patch(FancyArrowPatch((1607,591),(1754,591),arrowstyle="-|>",
                                 lw=1.7,color=GRAY,mutation_scale=16))
    label(ax, 1608, 821, "最低有效字节", 26, RED, ha="left")
    label(ax, 453, 499, "最低地址", 23, RED, ha="right")
    label(ax, LEFT+WIDTH/2, BOTTOM+HEIGHT+24, "MSB", 24, GRAY)
    label(ax, RIGHT-WIDTH/2, BOTTOM+HEIGHT+24, "LSB", 24, RED)


def log(ax):
    label(ax, 193, 968, "SIM 日志", 30)
    ax.plot([LEFT,LEFT,1088,1115,1142,RIGHT,RIGHT],
            [875,907,907,923,907,907,875], lw=1.2, color="#8D9CA7")
    box(ax, LEFT, 929, RIGHT-LEFT, 78, "#EFF2F5", "#EFF2F5", radius=6, lw=0)
    label(ax, 615, 968, f"PC: {PC:#x}", 32, code=True)
    label(ax, 910, 968, "Binary:", 32, code=True)
    box(ax, 1002, 939, 226, 58, SKY, SKY, radius=4, lw=0)
    label(ax, 1115, 968, f"0x{BINARY:08x}", 33, code=True)
    label(ax, 1385, 968, "MOVK", 32, code=True)


def main():
    assert int.from_bytes(DATA, "little") == BINARY
    fig, ax = canvas("从 Device ELF 到 SIM 日志：一条指令的对应关系",
                     "Mapping a Device ELF Instruction to the SIM Trace")
    mapping(ax)
    byte_rows(ax)
    log(ax)
    save(fig, __file__)


if __name__ == "__main__":
    main()
