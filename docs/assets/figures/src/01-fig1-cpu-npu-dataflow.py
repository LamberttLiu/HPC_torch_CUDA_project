"""PCIe data flow with four illustrative coupled AI Cores, not a target SoC."""
from theme import (canvas, bilingual, bilingual_in_box, box, arrow, save,
                   RED, SKY, INK, CHARCOAL, GRAY, LINE)


def ai_core(ax, x, y, index):
    """Vector and Cube are units of a coupled core; omitted blocks are not absent."""
    frame = box(ax, x, y, 232, 190, "white", LINE, radius=9, lw=1.4)
    frame.set_gid(f"coupled-ai-core-{index}")
    bilingual_in_box(ax, x, y + 8, 232, 60, f"计算核 {index}", f"AI Core {index}", line_gap=8, size=20)
    for offset, zh, en, color in [(12, "向量单元", "Vector", SKY),
                                  (123, "矩阵单元", "Cube", RED)]:
        unit = box(ax, x + offset, y + 78, 97, 88, color, color, radius=5, lw=0)
        unit.set_gid(f"core-{index}-{en.lower()}-unit")
        bilingual_in_box(ax, x + offset, y + 78, 97, 88, zh, en, "white", size=18)


def main():
    fig, ax = canvas("CPU 与昇腾 NPU 之间的数据流", "CPU–Ascend NPU Data Flow over PCIe")
    box(ax, 88, 246, 412, 668, "white", LINE, radius=16, lw=1.5)
    box(ax, 782, 246, 1066, 668, "white", LINE, radius=16, lw=1.5)
    bilingual(ax, 294, 280, "Host", "主机侧", size=30)
    bilingual(ax, 1315, 280, "Ascend NPU", "Device 侧", size=30)
    box(ax, 130, 386, 328, 88, "#FAFAFA", RED, radius=7, lw=1.5)
    bilingual_in_box(ax, 130, 386, 328, 88, "Host 内存", "Host memory", size=23)
    box(ax, 820, 386, 990, 88, "#FAFAFA", RED, radius=7, lw=1.5)
    bilingual_in_box(ax, 820, 386, 990, 88, "Device 内存", "Device memory / GM", size=25)
    # Copies connect memory spaces; the dashed path submits control work.
    bilingual(ax, 638, 286, "总线连接", "PCIe", size=25)
    arrow(ax, [(460, 414), (818, 414)], INK)
    arrow(ax, [(818, 450), (460, 450)], INK)
    bilingual(ax, 638, 496, "双向数据传输", "Bidirectional data", GRAY, size=21)
    for i in range(7):
        p = 215 + i * 27
        ax.plot([p, p], [588, 604], color=GRAY, lw=3)
        ax.plot([p, p], [784, 800], color=GRAY, lw=3)
    for i in range(6):
        p = 624 + i * 27
        ax.plot([182, 198], [p, p], color=GRAY, lw=3)
        ax.plot([392, 408], [p, p], color=GRAY, lw=3)
    box(ax, 198, 604, 194, 180, CHARCOAL, CHARCOAL, radius=9, lw=0)
    bilingual_in_box(ax, 198, 604, 194, 180, "主机处理器", "CPU", "white", size=27)
    arrow(ax, [(270, 488), (270, 580)], INK)
    arrow(ax, [(318, 580), (318, 488)], INK)
    bilingual(ax, 294, 818, "运行控制程序", "Host program", size=23)
    # Abstract memory-access connectors, not a physical on-chip interconnect.
    ax.plot([1315, 1315], [476, 516], color=GRAY, lw=1.2)
    ax.plot([936, 1692], [516, 516], color=GRAY, lw=1.2)
    for column in range(4):
        cx = 936 + 252 * column
        ax.plot([cx, cx], [516, 558], color=GRAY, lw=1.2)
        ai_core(ax, 820 + 252 * column, 558, column)
    bilingual(ax, 1315, 796, "仅示意耦合架构形态，非实际核数或芯片布局",
              "Illustrative coupled cores only", GRAY, size=20)
    arrow(ax, [(410, 746), (544, 746), (544, 862), (780, 862)], GRAY, dashed=True)
    bilingual(ax, 638, 770, "任务提交", "Kernel launch", GRAY, size=20)
    bilingual(ax, 960, 958, "4 核耦合架构示意，非实际硬件核数或芯片布局",
              "4 coupled cores for illustration, not a product floorplan", GRAY, size=20)
    save(fig, __file__)


if __name__ == "__main__":
    main()
