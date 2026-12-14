import math
from pathlib import Path

import matplotlib
import polars as pl
from cycler import cycler
from cyclopts import App
from loguru import logger
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from polyfix.geometry.layout import Layout
from polyfix.main.main_class import read_layout_from_path
from shapely.plotting import plot_polygon
from utils4plans.io import make_dir

from msd2.ep2.full_layout import FullLayout, OrientedLayout
from msd2.exec.pipeline_quick import read_succeeded_unit_ids
from msd2.paths import ProjectPaths
from msd2.readin.interfaces import MSDSchema
from msd2.run.dataset_paths import DatasetPaths

matplotlib.use("Agg")
import matplotlib.pyplot as plt

graphs = App("gr")

PATH = ProjectPaths.data.test_msd
FIGURES_PATH = ProjectPaths.data.base / "figures"
N_CASES = 10
N_COLS = 5
EXCLUDED_UNITS = {52145, 51245}

BEIGE = "#F5F5F0"
CARDINAL = "#8C1C13"
BLUSHED_BRICK = "#BF4342"
DUSTY_TAUPE = "#A78A7F"
MAUVE_BARK = "#735751"
INK = "#2A211E"

SEQUENTIAL_CMAP_NAME = "house_warm"
SEQUENTIAL_CMAP = LinearSegmentedColormap.from_list(
    SEQUENTIAL_CMAP_NAME, [BEIGE, DUSTY_TAUPE, BLUSHED_BRICK, CARDINAL]
)

HOUSE_RC = {
    "font.family": "serif",
    "font.serif": ["New Computer Modern", "CMU Serif", "STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "cm",
    "axes.unicode_minus": False,
    "font.size": 22,
    "figure.facecolor": BEIGE,
    "axes.facecolor": BEIGE,
    "savefig.facecolor": BEIGE,
    "text.color": INK,
    "axes.edgecolor": INK,
    "axes.titlecolor": INK,
    "figure.titlesize": 22,
    "figure.titleweight": "bold",
    "legend.frameon": False,
    "axes.prop_cycle": cycler(color=[CARDINAL, DUSTY_TAUPE, MAUVE_BARK, BLUSHED_BRICK]),
}

CONNECTION_COLORS = {
    "Door": CARDINAL,
    "Passage": MAUVE_BARK,
    "Window": "#E26D5C",
    "Entrance Door": "white",
}
DIRECTION_VECTORS = {
    "north": (0.0, 1.0),
    "south": (0.0, -1.0),
    "east": (1.0, 0.0),
    "west": (-1.0, 0.0),
}

ROOM_ALPHA = 0.9
EDGE_WIDTH = 2.6
DUPLICATE_TOLERANCE = 0.06


def apply_house_style():
    if SEQUENTIAL_CMAP_NAME not in matplotlib.colormaps:
        matplotlib.colormaps.register(SEQUENTIAL_CMAP)
    matplotlib.rcParams.update(HOUSE_RC)


def case_shades(n: int) -> list:
    if n == 1:
        return [SEQUENTIAL_CMAP(0.6)]
    return [SEQUENTIAL_CMAP(0.4 + 0.6 * i / (n - 1)) for i in range(n)]


def load_preprocessed_rooms(paths: DatasetPaths, unit_id: int) -> Layout:
    return read_layout_from_path(paths.unit(unit_id).pre_process.layout)


def load_oriented_layout(paths: DatasetPaths, unit_id: int) -> OrientedLayout:
    up = paths.unit(unit_id)
    df = MSDSchema.cast(pl.read_parquet(up.pre_process.unit_df))
    fl = FullLayout(up.process.reconciled, up.process.angle, unit_id, df)
    return fl.to_oriented_layout()


def irregularity_score(layout: Layout) -> float:
    deficits = []
    for domain in layout.domains:
        rectangle_area = domain.polygon.minimum_rotated_rectangle.area or 1.0
        deficits.append(1 - domain.polygon.area / rectangle_area)
    return sum(deficits) / len(deficits) if deficits else 0.0


def room_area_signature(layout: Layout) -> list[float]:
    return sorted(domain.polygon.area for domain in layout.domains)


def select_trickiest_cases(paths: DatasetPaths, n: int) -> list[int]:
    scored: list[tuple[float, int, list[float]]] = []
    for unit_id in read_succeeded_unit_ids(paths):
        if unit_id in EXCLUDED_UNITS:
            continue
        try:
            rooms = load_preprocessed_rooms(paths, unit_id)
        except Exception:
            continue
        scored.append((irregularity_score(rooms), unit_id, room_area_signature(rooms)))
    scored.sort(reverse=True, key=lambda entry: entry[0])

    chosen: list[tuple[float, int]] = []
    chosen_signatures: list[list[float]] = []

    def duplicates_a_chosen_case(signature: list[float]) -> bool:
        for other in chosen_signatures:
            if len(other) != len(signature):
                continue
            total = sum(signature) or 1.0
            spread = sum(abs(a - b) for a, b in zip(signature, other)) / total
            if spread < DUPLICATE_TOLERANCE:
                return True
        return False

    for score, unit_id, signature in scored:
        if len(chosen) >= n:
            break
        if duplicates_a_chosen_case(signature):
            continue
        chosen.append((score, unit_id))
        chosen_signatures.append(signature)

    logger.info(
        "Trickiest cases: "
        + ", ".join(f"{unit_id} ({score:.2f})" for score, unit_id in chosen)
    )
    return [unit_id for _, unit_id in chosen]


def arrow_length_for(layout: Layout) -> float:
    xs = [d.centroid.x for d in layout.domains]
    ys = [d.centroid.y for d in layout.domains]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    return 0.18 * (span or 1.0)


def blank(ax: Axes):
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])


def draw_rooms(layout: Layout, ax: Axes, title: str, shade):
    for domain in layout.domains:
        plot_polygon(
            domain.polygon,
            ax=ax,
            add_points=False,
            facecolor=shade,
            edgecolor=INK,
            linewidth=1.0,
            alpha=ROOM_ALPHA,
        )
    ax.set_title(title, fontsize=24)
    blank(ax)


def draw_completed_graph(oriented: OrientedLayout, ax: Axes, title: str, shade):
    layout = oriented.layout
    for domain in layout.domains:
        plot_polygon(
            domain.polygon,
            ax=ax,
            add_points=False,
            facecolor=shade,
            edgecolor=INK,
            linewidth=1.0,
            alpha=ROOM_ALPHA,
        )
    for domain in layout.domains:
        center = domain.centroid
        ax.plot(center.x, center.y, "o", color=INK, markersize=5, zorder=5)

    for edge in oriented.doors + oriented.passages:
        a = layout.get_domain(edge.a).centroid
        b = layout.get_domain(edge.b).centroid
        ax.plot(
            [a.x, b.x],
            [a.y, b.y],
            color=CONNECTION_COLORS[edge.conn],
            lw=EDGE_WIDTH,
            zorder=3,
        )

    arrow_length = arrow_length_for(layout)
    for edge in oriented.windows + [oriented.entrance_door]:
        center = layout.get_domain(edge.a).centroid
        dx, dy = DIRECTION_VECTORS[edge.b.lower()]
        ax.annotate(
            "",
            xy=(center.x + dx * arrow_length, center.y + dy * arrow_length),
            xytext=(center.x, center.y),
            arrowprops=dict(
                arrowstyle="->", color=CONNECTION_COLORS[edge.conn], lw=EDGE_WIDTH
            ),
            zorder=3,
        )
    ax.set_title(title, fontsize=24)
    blank(ax)


def connection_legend_handles() -> list[Line2D]:
    return [
        Line2D([], [], color=color, lw=EDGE_WIDTH, label=conn)
        for conn, color in CONNECTION_COLORS.items()
    ]


@graphs.command()
def rooms_vs_completed(path: Path = PATH, n: int = N_CASES, out: Path | None = None):
    apply_house_style()
    paths = DatasetPaths(path)
    unit_ids = select_trickiest_cases(paths, n)
    shades = case_shades(len(unit_ids))

    rows = math.ceil(len(unit_ids) / N_COLS)
    fig = plt.figure(figsize=(N_COLS * 2 * 2.6, rows * 3.1 + 1.8))
    fig.set_facecolor(BEIGE)
    rooms_fig, graph_fig = fig.subfigures(1, 2, wspace=0.0)
    grid = dict(wspace=0.06, hspace=0.32, top=0.82, bottom=0.16, left=0.02, right=0.98)
    for subfig in (rooms_fig, graph_fig):
        subfig.set_facecolor(BEIGE)
    rooms_fig.suptitle("MSD floor plans", fontsize=30, fontweight="bold")
    graph_fig.suptitle("Simulation-ready plans", fontsize=30, fontweight="bold")
    room_axes = rooms_fig.subplots(rows, N_COLS, gridspec_kw=grid).ravel()
    graph_axes = graph_fig.subplots(rows, N_COLS, gridspec_kw=grid).ravel()

    def render(position: int, unit_id: int):
        shade = shades[position]
        try:
            rooms = load_preprocessed_rooms(paths, unit_id)
        except Exception as error:
            logger.warning(f"Skipping {unit_id}: {error!r}")
            blank(room_axes[position])
            blank(graph_axes[position])
            return
        draw_rooms(rooms, room_axes[position], str(unit_id), shade)
        try:
            oriented = load_oriented_layout(paths, unit_id)
        except Exception as error:
            logger.warning(f"No completed graph for {unit_id}: {error!r}")
            blank(graph_axes[position])
            return
        draw_completed_graph(oriented, graph_axes[position], str(unit_id), shade)

    for position, unit_id in enumerate(unit_ids):
        render(position, unit_id)

    for position in range(len(unit_ids), len(room_axes)):
        room_axes[position].axis("off")
        graph_axes[position].axis("off")

    graph_fig.legend(
        handles=connection_legend_handles(),
        loc="lower center",
        ncol=len(CONNECTION_COLORS),
        fontsize=26,
    )

    if out is None:
        out = FIGURES_PATH / "rooms_vs_completed.png"
    make_dir(out.parent)
    fig.savefig(out, dpi=200, bbox_inches="tight")
    logger.success(f"Wrote {out}")
