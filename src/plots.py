"""One shared look for every chart in the report."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#b5b5b5"
USER_INK, AI_INK = "#3d3a35", "#e87979"   # the line colours of the web page

plt.rcParams.update({
    "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED, "axes.titlesize": 11,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.edgecolor": GRID,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "xtick.color": MUTED, "ytick.color": MUTED, "xtick.major.size": 0, "ytick.major.size": 0,
    "grid.color": GRID, "legend.frameon": False, "lines.linewidth": 2,
    "savefig.dpi": 200, "savefig.bbox": "tight", "figure.constrained_layout.use": True,
})


def draw_strokes(axis, strokes, color=INK, width=1.4):
    for xs, ys in strokes:
        if len(xs) == 1:
            axis.plot(xs, ys, ".", color=color, markersize=width * 2)
        else:
            axis.plot(xs, ys, color=color, linewidth=width, solid_capstyle="round", solid_joinstyle="round")


def doodle_axis(axis):
    """Square picture area with y pointing down, like a screen."""
    axis.set_aspect("equal", adjustable="datalim")
    if not axis.yaxis_inverted():
        axis.invert_yaxis()
    axis.set_xticks([])
    axis.set_yticks([])
    axis.margins(0.1)
    for side in axis.spines.values():
        side.set_visible(False)


def save(figure, path):
    figure.savefig(path)
    plt.close(figure)
    print("saved", path.name)
