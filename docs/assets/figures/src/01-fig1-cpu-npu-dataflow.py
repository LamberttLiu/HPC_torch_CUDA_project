"""PCIe data flow with a schematic array of coupled AI Cores."""
from matplotlib.patches import Circle

from theme import (canvas, bilingual, bilingual_in_box, box, arrow, save,
                   RED, SKY, INK, CHARCOAL, GRAY, LINE)


def ai_core(ax, x, y, index):
    """Vector and Cube are units of a coupled core; omitted blocks are not absent."""
    frame = box(ax, x, y, 232, 190, "white", LINE, radius=9, lw=1.4)
    frame.set_gid(f"coupled-ai-core-{index}")
    bilingual_in_box(ax, x, y + 8, 232, 60, f"计算核 `{index}`", f"AI Core `{index}`",
                     line_gap=6, size=(25, 22))
    for offset, zh, en, color in [(12, "向量单元", "Vector", SKY),
                                  (123, "矩阵单元", "Cube", RED)]:
        unit = box(ax, x + offset, y + 78, 97, 88, color, color, radius=5, lw=0)
        unit.set_gid(f"core-{index}-{en.lower()}-unit")
        bilingual_in_box(ax, x + offset, y + 78, 97, 88, zh, en, "white", size=21)


def main():
    fig, ax = canvas("CPU 与昇腾 NPU 之间的数据流", "CPU–Ascend NPU Data Flow over PCIe")
    box(ax, 88, 216, 412, 720, "white", LINE, radius=16, lw=1.5)
    box(ax, 782, 216, 1066, 720, "white", LINE, radius=16, lw=1.5)
    bilingual(ax, 294, 242, "Host", "主机侧", size=(30, 26))
    bilingual(ax, 1315, 242, "Ascend NPU", "Device 侧", size=(30, 26))
    box(ax, 130, 344, 328, 88, "#FAFAFA", RED, radius=7, lw=1.5)
    bilingual_in_box(ax, 130, 344, 328, 88, "Host 内存", "Host memory", size=(28, 25))
    box(ax, 820, 344, 990, 88, "#FAFAFA", RED, radius=7, lw=1.5)
    bilingual_in_box(ax, 820, 344, 990, 88, "Device 内存", "Device memory / GM", size=(28, 25))
    # Copies connect memory spaces; the dashed path submits control work.
    bilingual(ax, 638, 250, "总线连接", "PCIe", size=(28, 25))
    arrow(ax, [(460, 372), (818, 372)], INK)
    arrow(ax, [(818, 408), (460, 408)], INK)
    bilingual(ax, 638, 454, "双向数据传输", "Bidirectional data", GRAY, size=(25, 23))
    for i in range(7):
        p = 215 + i * 27
        ax.plot([p, p], [588, 604], color=GRAY, lw=3)
        ax.plot([p, p], [784, 800], color=GRAY, lw=3)
    for i in range(6):
        p = 624 + i * 27
        ax.plot([182, 198], [p, p], color=GRAY, lw=3)
        ax.plot([392, 408], [p, p], color=GRAY, lw=3)
    box(ax, 198, 604, 194, 180, CHARCOAL, CHARCOAL, radius=9, lw=0)
    bilingual_in_box(ax, 198, 604, 194, 180, "主机处理器", "CPU", "white", size=(28, 25))
    arrow(ax, [(270, 446), (270, 580)], INK)
    arrow(ax, [(318, 580), (318, 446)], INK)
    bilingual(ax, 294, 818, "运行控制程序", "Host program", size=(28, 25))
    # Abstract memory-access connectors, not a physical on-chip interconnect.
    ax.plot([1314, 1314], [434, 696], color=GRAY, lw=1.2)
    for y, row in [(480, (0, 1, 2, 3)), (696, (4, None, "N-1", "N"))]:
        ax.plot([936, 1692], [y, y], color=GRAY, lw=1.2)
        for column, index in enumerate(row):
            cx = 936 + 252 * column
            if index is None:
                for offset in (-34, 0, 34):
                    ax.add_patch(Circle((cx + offset, y + 109), 8, color=GRAY))
                continue
            ax.plot([cx, cx], [y, y + 14], color=GRAY, lw=1.2)
            ai_core(ax, cx - 116, y + 14, index)
    arrow(ax, [(410, 746), (544, 746), (544, 862), (780, 862)], GRAY, dashed=True)
    bilingual(ax, 638, 770, "任务提交", "Kernel launch", GRAY, size=(25, 23))
    bilingual(ax, 960, 958, "耦合架构示意，N 表示末核编号",
              "Coupled architecture · N is the last core index", GRAY, size=(24, 22))
    save(fig, __file__)


if __name__ == "__main__":
    main()
