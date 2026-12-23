"""Shared Matplotlib layout, palette and bilingual typography; coordinates in px."""
from pathlib import Path
import os
import re

ROOT = Path(__file__).resolve().parents[4]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".local" / "matplotlib"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.textpath import TextPath

WIDTH, HEIGHT, DPI = 1920, 1080, 100
TITLE_SIZE, TITLE_EN_SIZE = 48, 28
BODY_SIZE, BODY_EN_SIZE = 28, 25
WATERMARK_SIZE = 18
WATERMARK = "AI Kernel 101 | From Hello World to FlashAttention in Ascend C @LamberttLiu"
WATERMARK_COLOR = "#CFD3D7"
# Sampled from the two flat swatches in the author's color.png.
RED, SKY = "#C00000", "#00B0F0"
INK, CHARCOAL = "#20262C", "#3C4650"
GRAY, LINE = "#59636D", "#D7DDE2"


def tint(color, white=0.85):
    """Derive accents from the two swatches instead of introducing extra hues."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c * (1 - white) + 255 * white):02X}" for c in rgb)


BLUE_LIGHT, RED_LIGHT = tint(SKY, 0.91), tint(RED, 0.92)


def _legacy_fonts():
    """Chinese titles use STZhongsong; body uses YaHei; English uses Cascadia."""
    roles = {"TITLE_CHINESE": "STZhongsong", "CHINESE": "Microsoft YaHei",
             "ENGLISH": "Cascadia Code"}
    local_font = ROOT / ".local" / "figure-fonts" / "CascadiaCode-Regular.ttf"
    if local_font.exists():
        font_manager.fontManager.addfont(local_font)
    names = {f.name for f in font_manager.fontManager.ttflist}
    for role, default in roles.items():
        override = os.environ.get(f"FIGURE_{role}_FONT")
        if override:
            font_manager.fontManager.addfont(override)
            roles[role] = font_manager.FontProperties(fname=override).get_name()
        elif default not in names:
            raise RuntimeError(f"Install {default} or set FIGURE_{role}_FONT to its file path.")
    return roles


def setup_font(legacy=False):
    if legacy:
        roles = _legacy_fonts()
    else:
        folder = Path(os.environ.get("FIGURE_FONT_DIR", ROOT / ".local" / "figure-fonts"))
        files = ("SourceHanSansSC-Regular.otf", "SourceHanSansSC-Bold.otf",
                 "Inter-400.ttf", "Inter-500.ttf", "Inter-700.ttf", "CascadiaCode-Regular.ttf")
        missing = [name for name in files if not (folder / name).is_file()]
        if missing:
            raise FileNotFoundError(f"Missing in {folder}: {', '.join(missing)}. "
                                    "See docs/assets/figures/README.md for font setup.")
        for name in files:
            font_manager.fontManager.addfont(folder / name)
        roles = {"CHINESE": "Source Han Sans SC", "ENGLISH": "Inter",
                 "SUBTITLE": "Inter Medium", "CODE": "Cascadia Code"}
    plt.rcParams.update({"font.family": [roles["ENGLISH"], roles["CHINESE"]],
                         "axes.unicode_minus": False, "svg.fonttype": "path",
                         "svg.hashsalt": "ai-kernel-101", "text.hinting": "none",
                         "figure.facecolor": "white", "savefig.facecolor": "white"})
    return roles


def canvas(title_zh, title_en, *, legacy=False):
    fonts = setup_font(legacy)
    fig = plt.figure(figsize=(WIDTH / DPI, HEIGHT / DPI), dpi=DPI)
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, WIDTH), ylim=(HEIGHT, 0))
    ax.set_axis_off()
    ax._figure_fonts = fonts
    ax._inline_labels = []
    text(ax, WIDTH / 2, 78, title_zh, 42 if legacy else TITLE_SIZE, ha="center", role="title")
    text(ax, WIDTH / 2, 140 if legacy else 144, title_en, 32 if legacy else TITLE_EN_SIZE,
         GRAY, ha="center", role="subtitle")
    for y in (20, HEIGHT - 38):
        text(ax, WIDTH / 2, y, WATERMARK, WATERMARK_SIZE, WATERMARK_COLOR, ha="center", role="code")
    return fig, ax


def text(ax, x, y, value, size=None, color=INK, weight="normal", ha="left", va="top", role="body"):
    fonts = ax._figure_fonts
    family = [fonts["ENGLISH"], fonts["CHINESE"]]
    if "CODE" not in fonts:
        # Preserve the original typography for figures awaiting migration.
        family = [fonts["ENGLISH"]]
        if re.search(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]", value):
            family.append(fonts["TITLE_CHINESE" if role == "title" else "CHINESE"])
    elif role == "title":
        weight = 700
    elif role in ("subtitle", "code"):
        family = [fonts[role.upper()]]
    size = round(size or BODY_SIZE)
    parts = value.split("`")
    if len(parts) % 2 == 0:
        raise ValueError(f"Unpaired code marker in {value!r}")
    if len(parts) == 3 and not parts[0] and not parts[2]:
        family = [fonts["CODE"]]
        parts = [parts[1]]
    label = ax.text(x, y, "".join(parts), fontsize=size * 72 / DPI, color=color,
                    fontfamily=family, fontweight=weight, ha=ha, va=va, linespacing=1.45)
    if len(parts) > 1:
        ax._inline_labels.append((label, parts))
    return label


def _layout_inline(ax, renderer):
    """Align inline code with the final baseline and anchor of its label."""
    for label, parts in ax._inline_labels:
        x, y = label.get_position()
        anchor = {"left": 0, "center": 0.5, "right": 1}[label.get_ha()]
        original = label.get_window_extent(renderer)
        label.set_va("baseline")
        y += label.get_window_extent(renderer).y0 - original.y0
        label.set_ha("left")
        first = 0 if parts[0] else 1
        label.set_text(parts[first])
        if first == 1:
            label.set_fontfamily(ax._figure_fonts["CODE"])
        runs = [label]
        for i in range(first + 1, len(parts)):
            if parts[i]:
                runs.append(text(ax, x, y, parts[i], label.get_fontsize() * DPI / 72,
                                 label.get_color(), va="baseline", role="code" if i % 2 else "body"))
        widths = [run.get_window_extent(renderer).width for run in runs]
        x -= anchor * sum(widths)
        for run, width in zip(runs, widths):
            run.set_position((x, y))
            x += width
    ax._inline_labels.clear()


def _sizes(size):
    if size is None:
        return BODY_SIZE, BODY_EN_SIZE
    return size if isinstance(size, tuple) else (size, size)


def bilingual(ax, x, y, zh, en, color=INK, ha="center", gap=None, *, size=None):
    """Pass a single pixel size or a (primary, secondary) pair."""
    sizes = _sizes(size)
    gap = max(sizes) + 11 if gap is None else gap
    return (text(ax, x, y, zh, sizes[0], color, ha=ha),
            text(ax, x, y + gap, en, sizes[1], color, ha=ha))


def bilingual_in_box(ax, x, y, w, h, zh, en, color=INK, line_gap=12, *, size=None):
    """Center the two lines as one group, using glyph ink bounds, not line leading."""
    sizes = _sizes(size)
    labels = [text(ax, x + w / 2, 0, value, size, color, ha="center", va="baseline")
              for value, size in zip((zh, en), sizes)]
    bounds = [TextPath((0, 0), label.get_text(), size=size,
                       prop=label.get_fontproperties()).get_extents()
              for label, size in zip(labels, sizes)]
    top = y + (h - bounds[0].height - line_gap - bounds[1].height) / 2
    for label, ink in zip(labels, bounds):
        label.set_y(top + ink.y1)
        top += ink.height + line_gap
    return tuple(labels)


def box(ax, x, y, w, h, fill="white", edge=LINE, radius=10, lw=1):
    patch = FancyBboxPatch((x, y), w, h,
                          boxstyle=f"round,pad=0,rounding_size={radius}",
                          facecolor=fill, edgecolor=edge, linewidth=lw)
    ax.add_patch(patch)
    return patch


def arrow(ax, points, color=GRAY, dashed=False):
    if len(points) > 2:
        ax.plot(*zip(*points[:-1]), color=color, lw=1.1,
                linestyle=(0, (4, 3)) if dashed else "-", solid_capstyle="round")
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>",
                                mutation_scale=10, color=color, lw=1.1,
                                linestyle=(0, (4, 3)) if dashed else "-",
                                shrinkA=0, shrinkB=0))


def save(fig, script):
    """Keep exact dimensions; embed SVG glyph outlines, not font files."""
    output = Path(__file__).resolve().parents[1] / "gen"
    output.mkdir(parents=True, exist_ok=True)
    stem = Path(script).stem
    _layout_inline(fig.axes[0], fig.canvas.get_renderer())
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for ax in fig.axes:
        for label in ax.texts:
            bounds = label.get_window_extent(renderer)
            if bounds.x0 < 0 or bounds.y0 < 0 or bounds.x1 > WIDTH or bounds.y1 > HEIGHT:
                raise ValueError(f"Text outside canvas: {label.get_text()}")
    for extension in ("png", "svg"):
        path = output / f"{stem}.{extension}"
        metadata = {"Software": "AI Kernel 101 / Matplotlib"} if extension == "png" else {
            "Creator": "AI Kernel 101 / Matplotlib", "Date": None}
        fig.savefig(path, dpi=DPI, metadata=metadata)
        if extension == "svg":
            svg = path.read_text(encoding="utf-8")
            root = re.search(r"<svg\b[^>]*>", svg).group(0)
            header = re.sub(r'\b(width|height)="[^"]+"',
                            lambda m: f'{m[1]}="{WIDTH if m[1] == "width" else HEIGHT}px"', root)
            svg = svg.replace(root, header, 1)
            path.write_text("\n".join(line.rstrip() for line in svg.splitlines())
                            + "\n", encoding="utf-8")
        print(path)
    plt.close(fig)
