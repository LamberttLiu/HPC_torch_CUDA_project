"""Vector addition: logical data transfers and valid indices in the last block."""
from theme import (canvas, text, box, save, tint, SKY, RED, INK, CHARCOAL,
                   GRAY, RED_LIGHT)
from matplotlib.patches import FancyArrowPatch, Polygon, Circle

LENGTH, CAPACITY = 1000, 128
FULL, VALID = divmod(LENGTH, CAPACITY)
OFFSET = FULL * CAPACITY
EXCESS = CAPACITY - VALID
LEFT, RIGHT = 222, 1698
START, LIMIT = 395, 1375
AXIS = (LEFT+START)/2 - 7
SAMPLES = (OFFSET, OFFSET+1, OFFSET+2, None, LENGTH-3, LENGTH-2, LENGTH-1)
PITCH = (LIMIT-START)/len(SAMPLES)
CENTERS = [START+(n+0.5)*PITCH for n in range(len(SAMPLES))]


def label(ax, x, y, s, size=28, color=INK, code=False, ha="center"):
    return text(ax, x, y, s, size, color, ha=ha, va="center",
                role="code" if code else "body")


def ellipsis(ax, x, y, color=INK, radius=3.5):
    for dx in (-16,0,16):
        ax.add_patch(Circle((x+dx, y), radius, color=color, linewidth=0, zorder=3))


def bracket(ax, left, right, y, dy, color=GRAY):
    ax.plot([left,left,right,right], [y+dy,y,y,y+dy], color=color, lw=1.55)


def overview(ax):
    left, right = 108, 1812
    unit = (right-left)/LENGTH
    tail = left+unit*OFFSET
    bracket(ax, left, right, 235, 12)
    box(ax, 673, 211, 574, 39, "white", "white", radius=0, lw=0).set_zorder(2.1)
    label(ax, 960, 233, "`1000` 个元素  ·  每个 Block 最多 `128` 个", 30)
    for i in range(FULL+1):
        a, b = i*CAPACITY, min((i+1)*CAPACITY,LENGTH)
        x = left+unit*a
        w = unit*(b-a)
        fill = SKY if i==FULL else tint(SKY,0.77)
        box(ax, x+(3 if i else 0), 263, w-(3 if i in (0,FULL) else 6), 88,
            fill, fill, radius=4, lw=0)
        label(ax, x+w/2, 289, f"Block `{i}`", 29)
        label(ax, x+w/2, 327, f"{a}–{b-1}", 24, INK if i==FULL else CHARCOAL, True)
    # Enlarge only actual data. The out-of-bounds slots are outside the wedge.
    ax.add_patch(Polygon([(tail+3,351),(right,351),(LIMIT,484),(START,484)],
                         facecolor=tint(SKY,0.92), linewidth=0))
    for x1,x2 in [(tail+3,START),(right,LIMIT)]:
        ax.plot([x1,x2], [351,484], color=tint(SKY,0.39), lw=1.2)
    label(ax, left, 410, "Block `7`   ·   起始下标  `7 × 128 = 896`", 28, ha="left")


def indexed(ax, x, y, name, subscript, color=INK, size=32, subsize=22):
    # Compute the group width using Cascadia Code's fixed character advance.
    sub = str(subscript)
    advance = 0.586
    width = (size + len(sub)*subsize)*advance + 2
    label(ax, x-width/2 + size*advance/2, y-4, name, size, color, True)
    label(ax, x+width/2 - len(sub)*advance*subsize/2, y+8, sub, subsize, color, True)


def invalid(ax, y, h):
    for cx in (LIMIT+62, RIGHT-62):
        tile = box(ax, cx-51, y-h/2, 102, h, RED_LIGHT, RED_LIGHT, radius=4, lw=0)
        tile.set_gid(f"outside-{int(y)}-{cx}")
        for direction in (-1,1):
            ax.plot([cx-9,cx+9], [y-9*direction,y+9*direction],
                    color=RED, lw=2.5, solid_capstyle="round")
    ellipsis(ax,(LIMIT+RIGHT)/2,y,RED,3)


def vector(ax, y, symbol, description, fill):
    label(ax, AXIS, y, description, 27)
    for cx,i in zip(CENTERS,SAMPLES):
        if i is None:
            ellipsis(ax, cx, y, CHARCOAL)
            continue
        box(ax, cx-PITCH/2+4, y-28, PITCH-8, 56,
            fill,fill,radius=4,lw=0).set_gid(f"{symbol}-{i}")
        indexed(ax,cx,y,symbol,i)
    invalid(ax,y,56)


def transfer(ax, y1, y2, desc):
    label(ax, AXIS, (y1+y2)/2, desc, 23, GRAY)
    for x,i in zip(CENTERS,SAMPLES):
        if i is not None:
            ax.add_patch(FancyArrowPatch((x,y1),(x,y2),shrinkA=0,shrinkB=0,
                         color=CHARCOAL, arrowstyle="-|>", mutation_scale=15, lw=1.5))


def computation(ax):
    cy = 739
    label(ax, AXIS, cy, "向量加法", 27)
    box(ax, START+4, cy-32, LIMIT-START-8, 64, CHARCOAL,CHARCOAL,radius=5,lw=0)
    mid = (START+LIMIT)/2
    label(ax, mid-148, cy, "Vector Add", 29, "white")
    ax.plot([mid-32,mid-32],[cy-17,cy+17],color=tint(CHARCOAL,0.55),lw=1)
    for pos, symbol in [(20,"z"),(122,"x"),(224,"y")]:
        indexed(ax,mid+pos,cy,symbol,"i","white",32,21)
    for pos,s in [(71,"="),(173,"+")]:
        label(ax,mid+pos,cy,s,30,"white",True)


def detail(ax):
    label(ax, AXIS, 519, "下标 `i`", 25, GRAY)
    for cx,i in zip(CENTERS,SAMPLES):
        if i is not None:
            label(ax,cx,519,str(i),27,INK,True)
        else:
            ellipsis(ax,cx,519,GRAY,3)
    label(ax,LIMIT+62,519,str(LENGTH),27,RED,True)
    label(ax,RIGHT-62,519,str(OFFSET+CAPACITY-1),27,RED,True)
    ellipsis(ax,(LIMIT+RIGHT)/2,519,RED,3)
    ax.plot([LIMIT,LIMIT],[485,882],color=RED,lw=2.6)
    vector(ax,576,"x","输入 `x`",tint(SKY,0.77))
    vector(ax,642,"y","输入 `y`",tint(SKY,0.55))
    transfer(ax,674,703,"搬入 `x` 和 `y`")
    computation(ax)
    label(ax,(LIMIT+RIGHT)/2,739,"越界，不读写",27,RED)
    transfer(ax,776,811,"写回 `z`")
    vector(ax,844,"z","输出 `z`",SKY)
    for a,b,name,lo,hi,col in [
            (START+4,LIMIT-4,f"`{LENGTH} − {OFFSET} = {VALID}` 个有效元素",OFFSET,LENGTH,INK),
            (LIMIT+6,RIGHT,f"`{EXCESS}` 个越界位置",LENGTH,OFFSET+CAPACITY,RED)]:
        bracket(ax,a,b,899,-12,col)
        label(ax,(a+b)/2,936,name,30,col)
        label(ax,(a+b)/2,978,f"[{lo}, {hi})",25,col,True)


def main():
    assert OFFSET+VALID == LENGTH and VALID+EXCESS == CAPACITY
    fig,ax = canvas("从 Block 编号到数据切分：一次向量加法",
                    "Vector Addition: Mapping Block Indices to Data Ranges")
    overview(ax)
    detail(ax)
    save(fig,__file__)


if __name__ == "__main__":
    main()
