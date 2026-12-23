"""Conceptual vector partition with one cell per potential access in Block 7."""
from theme import canvas, box, save, text, tint, SKY, RED, GRAY, INK
from matplotlib.patches import Polygon


LENGTH = 1000
CAPACITY = 128
FULL, VALID = divmod(LENGTH, CAPACITY)
EXCESS = CAPACITY - VALID
LEFT, RIGHT = 128, 1792


def overview(ax):
    width = (RIGHT - LEFT) / (FULL + 1)
    start = LEFT + FULL * width
    stop = start + width * VALID / CAPACITY
    y, h = 334, 100
    text(ax, (LEFT + start) / 2, 222, f"{FULL} × {CAPACITY} = {FULL * CAPACITY}",
         36, ha="center", role="code")
    ax.plot([LEFT, LEFT, start - 4, start - 4], [310, 288, 288, 310], color=GRAY, lw=2)
    text(ax, (start + RIGHT) / 2, 248, f"Block `{FULL}`", 34, ha="center")
    for i in range(FULL):
        x = LEFT + i * width
        box(ax, x, y, width - 6, h, tint(SKY, 0.69), SKY, radius=3, lw=0)
        text(ax, x + width / 2, y + h / 2, f"Block `{i}`", 29, ha="center", va="center")
    box(ax, start, y, stop - start, h, SKY, SKY, radius=0, lw=0)
    box(ax, stop, y, RIGHT - stop, h, RED, RED, radius=0, lw=0)
    # Expand the last 128 slots, preserving the boundary at 104 / 128.
    split = LEFT + (RIGHT - LEFT) * VALID / CAPACITY
    for a, b, c, d, color in [(start, stop, split, LEFT, SKY),
                               (stop, RIGHT, RIGHT, split, RED)]:
        ax.add_patch(Polygon([(a, y + h), (b, y + h), (c, 564), (d, 564)],
                             facecolor=tint(color, 0.82), edgecolor="none"))


def detail(ax):
    rows = 8
    columns = CAPACITY // rows
    pitch = (RIGHT - LEFT) / columns
    for i in range(CAPACITY):
        col, row = divmod(i, rows)
        x, y = LEFT + col * pitch, 564 + row * 40
        color = SKY if i < VALID else RED
        tile = box(ax, x + 2, y, pitch - 4, 36, color, color, radius=3, lw=0)
        tile.set_gid(f"slot-{FULL * CAPACITY + i}")
        if i >= VALID:
            cx = x + pitch / 2
            for sign in (-1, 1):
                ax.plot([cx - 8, cx + 8], [y + 18 - sign * 8, y + 18 + sign * 8],
                        color="white", lw=2.3, solid_capstyle="round")

    split = LEFT + (RIGHT - LEFT) * VALID / CAPACITY
    for start, end, label, indices, color in [
        (LEFT, split, f"`{VALID}` 个有效元素", f"[{FULL * CAPACITY}, {LENGTH})", INK),
        (split, RIGHT, f"`{EXCESS}` 个越界位置", f"[{LENGTH}, {(FULL + 1) * CAPACITY})", RED),
    ]:
        cx = (start + end) / 2
        ax.plot([start + 3, start + 3, end - 3, end - 3], [896, 912, 912, 896],
                lw=2, color=color)
        text(ax, cx, 928, label, 34, color, ha="center")
        text(ax, cx, 977, indices, 30, color, ha="center", role="code")


def main():
    fig, ax = canvas("向量加的最后一个 Block 还剩多少元素？",
                     "Vector Addition · 1,000 Elements in Blocks of up to 128")
    overview(ax)
    detail(ax)
    save(fig, __file__)


if __name__ == "__main__":
    main()
