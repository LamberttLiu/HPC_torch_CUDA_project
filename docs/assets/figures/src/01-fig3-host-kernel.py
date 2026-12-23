"""Schematic dependencies for one launch, not a measured schedule."""
from theme import (canvas, bilingual_in_box, box, text, save, tint, SKY, RED,
                   INK, CHARCOAL, GRAY)
from matplotlib.patches import Circle, FancyArrowPatch


HEIGHT = 130
HOST_Y, STREAM_Y = 345, 663
HOST_END = HOST_Y + HEIGHT
GUIDE = "#9DA9B4"


def event(ax, x, y, n, color):
    ax.add_patch(Circle((x, y), 25, facecolor=color, edgecolor="white", lw=3, zorder=4))
    text(ax, x, y, str(n), 27, "white", ha="center", va="center",
         weight="bold").set_zorder(5)


def api(ax, center, stem, value):
    text(ax, center, 252, value, 23, CHARCOAL, ha="center", va="center", role="code")
    ax.plot([stem, stem], [282, HOST_Y - 9], color=GUIDE, lw=1.35)
    ax.add_patch(Circle((stem, 282), 4.3, color=GUIDE))


def lane(ax, y, zh, en):
    for edge in (y - 9, y + HEIGHT + 9):
        ax.plot([252, 1854], [edge, edge], color=GUIDE, lw=1.1, solid_capstyle="butt")
    bilingual_in_box(ax, 36, y, 202, HEIGHT, zh, en, size=(32, 26))


def kernel(ax, x, w):
    y = STREAM_Y
    box(ax, x, y, w, HEIGHT, SKY, SKY, radius=6, lw=0)
    text(ax, x + w / 2, y + 33, "核函数执行   `hello_world()`", 29,
         INK, ha="center", va="center")
    gap, pad, space = 10, 15, 62
    unit = (w - 2 * pad - 4 * gap - space) / 4
    left = x + pad
    for index in (0, 1, None, 6, 7):
        if index is None:
            for delta in (-16, 0, 16):
                ax.add_patch(Circle((left + space / 2 + delta, y + 88), 3.6, facecolor=INK))
            left += space + gap
            continue
        tile = box(ax, left, y + 60, unit, 56, tint(SKY, 0.92), "white", radius=4, lw=0)
        tile.set_gid(f"logical-block-{index}")
        text(ax, left + unit / 2, y + 88, f"Block `{index}`", 25,
             INK, ha="center", va="center")
        left += unit + gap


def connector(ax, source, target, color):
    ax.add_patch(FancyArrowPatch(source, target, connectionstyle="arc3,rad=0",
                                 arrowstyle="-|>", mutation_scale=21, lw=3.1,
                                 color=color, capstyle="butt", joinstyle="miter",
                                 shrinkA=21, shrinkB=23, zorder=3))


def main():
    fig, ax = canvas("从 Host 到 Device 的异步执行路径", "Asynchronous Execution from Host to Device")
    lane(ax, HOST_Y, "Host", "主机侧")
    lane(ax, STREAM_Y, "Device 流", "NPU Stream")
    for center, stem, value in [(244, 345, "aclrtCreateStream(&stream)"),
                                (697, 636, "hello_world<<<8, 0, stream>>>()"),
                                (1180, 1125, "aclrtSynchronizeStream(stream)"),
                                (1650, 1690, "aclrtDestroyStream(stream)")]:
        api(ax, center, stem, value)
    for x, w, zh, en, color in [(264, 232, "初始化", "Initialize", CHARCOAL),
                                (532, 172, "提交", "Launch", SKY),
                                (740, 760, "同步等待", "Synchronize", RED),
                                (1536, 306, "清理资源", "Clean up", CHARCOAL)]:
        box(ax, x, HOST_Y, w, HEIGHT, color, color, radius=6, lw=0)
        bilingual_in_box(ax, x, HOST_Y, w, HEIGHT, zh, en, INK if color == SKY else "white",
                         size=(32, 26))
    kernel(ax, 766, 610)
    event(ax, 704, HOST_END, 1, SKY)
    event(ax, 1376, STREAM_Y, 2, SKY)
    event(ax, 1500, HOST_END, 3, RED)
    connector(ax, (704, HOST_END), (828, STREAM_Y + 12), SKY)
    connector(ax, (1376, STREAM_Y), (1500, HOST_END), RED)
    text(ax, 684, 543, "启动调用返回", 28, INK, ha="right", va="center")
    text(ax, 1358, 601, "执行完成", 28, INK, ha="right", va="center")
    text(ax, 1520, 543, "同步成功返回  `ret = 0`", 27, RED, va="center")

    ax.add_patch(FancyArrowPatch((252, 878), (1858, 878), color=CHARCOAL, lw=2,
                                 arrowstyle="-|>", mutation_scale=19))
    text(ax, 1840, 916, "时间  Time", 24, GRAY, ha="right", va="center")
    text(ax, 960, 933, "本图以 Kernel 在 Host 等待期间完成为例，条长不代表实测耗时。",
         26, GRAY, ha="center", va="center")
    text(ax, 960, 980, "`8` 个 Block 均为逻辑任务，图中未展示执行顺序或物理核映射。",
         25, GRAY, ha="center", va="center")
    save(fig, __file__)


if __name__ == "__main__":
    main()
