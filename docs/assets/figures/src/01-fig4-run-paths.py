"""Follow the Hello World printing logic through three separately built demos.
Architectures and payload sizes describe the samples in the three-mode report.
"""
from theme import (canvas, text, bilingual_in_box, box, save, tint, SKY, RED,
                   CHARCOAL, GRAY, INK, LINE, BLUE_LIGHT)
from matplotlib.patches import Polygon, FancyArrowPatch, Circle

CENTERS = (360, 960, 1560)


def label(ax, x, y, value, size, color=INK, code=False):
    return text(ax, x, y, value, size, color, ha="center", va="center",
                role="code" if code else "body")


def down(ax, x, top, bottom, color=INK, width=1.8, head=16):
    ax.add_patch(FancyArrowPatch((x, top), (x, bottom), arrowstyle="-|>",
                                 color=color, lw=width, mutation_scale=head,
                                 shrinkA=0, shrinkB=0, joinstyle="miter", zorder=3))


def source(ax):
    # One input file at the root of three independent builds.
    x, y = 772, 213
    ax.add_patch(Polygon([(x, y), (x+56, y), (x+82, y+26), (x+82, y+90), (x, y+90)],
                         facecolor=RED, edgecolor="none"))
    ax.add_patch(Polygon([(x+56, y), (x+56, y+26), (x+82, y+26)],
                         facecolor=tint(RED, 0.6), edgecolor="none"))
    label(ax, x+41, y+50, "</>", 30, "white", code=True)
    text(ax, 879, 237, "hello_world.cpp", 31, ha="left", va="center", role="code")
    text(ax, 879, 278, "Ascend C 源码", 26, GRAY, ha="left", va="center")
    ax.plot([960, 960], [309, 337], color=CHARCOAL, lw=1.8)
    ax.plot([CENTERS[0], CENTERS[-1]], [337, 337], color=CHARCOAL, lw=1.8)
    for cx, mode in zip(CENTERS, ("CPU", "SIM", "NPU")):
        down(ax, cx, 337, 412, CHARCOAL)
        text(ax, cx + 24, 374, mode + " 构建", 30, INK, va="center")


def executable(ax, cx, mode, arch, size):
    """Only the code behind the print is highlighted, not all executed code."""
    host = mode == "CPU"
    box(ax, cx-258, 424, 516, 174, "#EEF1F4", LINE, radius=10, lw=1.5)
    text(ax, cx-233, 460, "demo", 31, INK, va="center", role="code")
    text(ax, cx+230, 460, f"Host ELF  ·  `{arch}`", 26, CHARCOAL, ha="right", va="center")
    symbol = "hello_world()" if host else "hello_world"
    for dx, title, detail, active in [
        (-124, "Host `.text`", symbol, host),
        (124, "Device ELF", f"{size} B", not host),
    ]:
        color = SKY if active else "white"
        tile = box(ax, cx+dx-118, 492, 236, 90, color, color, radius=5, lw=0)
        tile.set_gid(f"{mode.lower()}-{'host' if dx < 0 else 'device'}-code")
        label(ax, cx+dx, 518, title, 27, INK if active else GRAY)
        label(ax, cx+dx, 556, detail, 25, INK if active else GRAY, code=True)

    # Mark the source of the printed message, not the loading of the whole file.
    px = cx - 73 if host else cx + 73
    ax.add_patch(Circle((px, 582), 8, facecolor=SKY, edgecolor='white', lw=2, zorder=4))
    down(ax, px, 586, 688, SKY, 3.4, 20)
    action = {"CPU": "本机调用", "SIM": "模拟执行", "NPU": "真机执行"}[mode]
    text(ax, px + (24 if host else -24), 627, action, 25, CHARCOAL,
         ha="left" if host else "right", va="center")


def environment(ax, x, width, name):
    border = box(ax, x, 661, width, 232, 'none', "#91A0AD", radius=13, lw=1.4)
    border.set_linestyle((0, (5, 4)))
    border.set_zorder(0)
    title = label(ax, x+width/2, 893, name, 26, CHARCOAL)
    title.set_bbox(dict(facecolor="white", edgecolor="none", pad=5))


def package(ax, cx, cy, width, height, color):
    x, y = cx - width/2, cy - height/2
    for i in range(1, 9):
        pin_x = x + i*width/9
        for edge, offset in [(y,-12), (y+height,12)]:
            ax.plot([pin_x, pin_x], [edge, edge+offset], color=CHARCOAL,
                    lw=3.5, solid_capstyle="butt")
    for i in range(1, 6):
        pin_y = y + i*height/6
        for edge, offset in [(x,-12), (x+width,12)]:
            ax.plot([edge, edge+offset], [pin_y, pin_y], color=CHARCOAL,
                    lw=3.5, solid_capstyle="butt")
    box(ax, x, y, width, height, color, color, radius=8, lw=0)


def processors(ax):
    cpu, sim, npu = CENTERS
    cy = 777
    package(ax, cpu, cy, 230, 136, CHARCOAL)
    box(ax, cpu-102, cy-55, 204, 110, SKY, SKY, radius=5, lw=0)
    label(ax, cpu, cy, "Host CPU", 31)
    package(ax, sim, cy, 260, 136, CHARCOAL)
    label(ax, sim, cy-41, "Host CPU", 26, "white")
    model = box(ax, sim-111, cy-15, 222, 68, BLUE_LIGHT, SKY, radius=5, lw=1.6)
    model.set_linestyle((0,(4,3)))
    label(ax, sim, cy+19, "NPU 仿真模型", 27)

    # Generic physical accelerator card. No product-specific layout implied.
    box(ax, npu-146, cy-73, 292, 138, CHARCOAL, CHARCOAL, radius=9, lw=0)
    ax.plot([npu-161, npu-161, npu-141], [cy-82, cy+76, cy+76], color=GRAY, lw=2.8)
    for i in range(10):
        xx = npu - 99 + i*22
        ax.plot([xx, xx], [cy+65, cy+80], color=GRAY, lw=3.2, solid_capstyle="butt")
    for xx in (npu-124, npu+104):
        for yy in (-46, -26, 12, 32):
            box(ax, xx, cy+yy, 20, 10, "#AAB2B9", "none", radius=2, lw=0)
    box(ax, npu-81, cy-57, 162, 106, SKY, SKY, radius=6, lw=0)
    box(ax, npu-73, cy-49, 146, 90, SKY, tint(SKY, 0.62), radius=4, lw=1)
    label(ax, npu, cy-4, "物理 NPU", 27)


def main():
    fig, ax = canvas("同一份源码，三种执行路径：CPU / SIM / NPU",
                     "One Source, Three Execution Paths: CPU / SIM / NPU")
    source(ax)
    environment(ax, 80, 1160, "本地无卡环境  ·  WSL2")
    environment(ax, 1280, 560, "云端真机环境")
    for cx, args in zip(CENTERS, [("CPU", "x86-64", 128376),
                                  ("SIM", "x86-64", 7152),
                                  ("NPU", "AArch64", 7152)]):
        executable(ax, cx, *args)
    processors(ax)
    for cx, (zh, en) in zip(CENTERS, [
        ("本机功能调试", "CPU Debugging"),
        ("模型仿真与分析", "Simulation & Analysis"),
        ("真机验证与性能测量", "Hardware Validation & Profiling"),
    ]):
        bilingual_in_box(ax, cx-265, 929, 530, 91, zh, en, size=(29, 24))
    save(fig, __file__)


if __name__ == "__main__":
    main()
