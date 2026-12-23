"""Conceptual partitioning of 1,000 vector elements across 8 logical Blocks."""
from theme import (canvas, bilingual, bilingual_in_box, box, arrow, save, text,
                   RED, SKY, INK, GRAY, BLUE_LIGHT, RED_LIGHT)


def main():
    fig, ax = canvas("向量加尾块切分示意：1000 个元素与 8 个逻辑 Block",
                     "Vector Add Partitioning: 1,000 Elements Across 8 Logical Blocks")

    bilingual(ax, 960, 212,
              "目标计算：z[i] = x[i] + y[i]（0 ≤ i < 1000）· 每块最多处理 128 个元素",
              "z[i] = x[i] + y[i], 0 <= i < 1000 · Max 128 elements per Block",
              INK, size=22)

    x0, y0, h, bw = 96, 376, 148, 216
    for b in range(7):
        bx = x0 + b * bw
        box(ax, bx, y0, bw, h, BLUE_LIGHT, SKY, radius=0, lw=1.6)
        bilingual_in_box(ax, bx, y0, bw, h, f"Block {b}", "128", INK, size=23)

    # Block 7: 104 valid elements + 24 out-of-bounds tail positions
    x7 = x0 + 7 * bw
    vw = bw * 104 / 128
    rw = bw - vw
    box(ax, x7, y0, vw, h, SKY, SKY, radius=0, lw=1.6)
    bilingual_in_box(ax, x7, y0, vw, h, "Block 7", "104", "white", size=22)
    pad = box(ax, x7 + vw, y0, rw, h, RED_LIGHT, RED, radius=0, lw=2.0)
    pad.set_linestyle((0, (4, 3)))
    text(ax, x7 + vw + rw / 2, y0 + h / 2, "24", 18, RED, ha="center", va="center")

    # Callout for the 24 out-of-bounds slots
    pad_cx = x7 + vw + rw / 2
    bilingual(ax, 1730, 290, "越界风险：多出 24 个", "24 out-of-bounds", RED, size=19)
    arrow(ax, [(pad_cx, 352), (pad_cx, 374)], RED)

    # Clean index axis below the bar
    axis_y = y0 + h + 18
    ax.plot([x0, x0 + 8 * bw], [axis_y, axis_y], color=GRAY, lw=1.4)
    for b in range(8):
        tx = x0 + b * bw
        ax.plot([tx, tx], [axis_y, axis_y + 10], color=GRAY, lw=1.4)
        text(ax, tx, axis_y + 16, str(b * 128), 19, GRAY, ha="center")

    # Stagger 1000 (red) and 1024 (gray) so they never touch
    x_1000 = x7 + vw
    x_1024 = x0 + 8 * bw
    ax.plot([x_1000, x_1000], [axis_y, axis_y + 12], color=RED, lw=2.0)
    text(ax, x_1000 - 4, axis_y + 16, "1000", 20, RED, ha="right")
    ax.plot([x_1024, x_1024], [axis_y, axis_y + 42], color=GRAY, lw=1.4)
    text(ax, x_1024, axis_y + 48, "1024", 18, GRAY, ha="center")

    # Two summary cards
    box(ax, 96, 650, 826, 212, BLUE_LIGHT, SKY, radius=12, lw=1.6)
    bilingual_in_box(ax, 96, 650, 826, 212,
                     "常规块（Block 0–6）：7 × 128 = 896 个元素",
                     "Range [128b, 128(b+1)) · Full 128 elements",
                     INK, size=22)

    box(ax, 966, 650, 858, 212, RED_LIGHT, RED, radius=12, lw=1.6)
    bilingual_in_box(ax, 966, 650, 858, 212,
                     "尾块（Block 7）：仅剩 1000 − 896 = 104 个有效元素",
                     "Launch 8 sets count only; clamp tail inside kernel",
                     RED, size=21)

    bilingual(ax, 960, 956,
              "概念示意（未执行向量加实验）；引出第 02 篇硬件数据流与第 03 篇向量加搬运实现",
              "Conceptual illustration (not an executed lab); leads into Articles 02–03",
              GRAY, size=19)
    save(fig, __file__)


if __name__ == "__main__":
    main()
