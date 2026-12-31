"""Exploratory data analysis: charts and tables about the training set.

Run:  python -m data.eda
Only the training set is explored, so the test set stays unseen.
"""
import csv
import json

import numpy as np

from src.config import CATEGORIES, PEN_UP, PROCESSED_DIR, RESULTS_DIR
from src.dataset import Drawings
from src.plots import BLUE, GRID, GREY, MUTED, USER_INK, doodle_axis, draw_strokes, plt, save
from src.preprocess import cut_half, line_length


def main():
    folder = RESULTS_DIR / "eda"
    folder.mkdir(parents=True, exist_ok=True)
    summary = json.loads((PROCESSED_DIR / "summary.json").read_text())
    drawings = Drawings("train")
    points = np.diff(drawings.offsets)
    stroke_ends = np.concatenate([[0], np.cumsum(drawings.points[:, 2] == PEN_UP)])
    strokes = stroke_ends[drawings.offsets[1:]] - stroke_ends[drawings.offsets[:-1]]
    lengths = np.array([line_length(drawings.strokes(i)) for i in range(len(drawings))])
    names = [c.capitalize() for c in CATEGORIES]

    # table
    with open(folder / "summary.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["category", "downloaded", "not_recognised", "bad_length", "usable", "train_drawings",
                         "median_strokes", "median_points", "median_line_length"])
        for k, category in enumerate(CATEGORIES):
            here, counts = drawings.labels == k, summary[category]
            writer.writerow([category, counts["downloaded"], counts["not_recognised"], counts["bad_length"],
                             counts["usable"], here.sum(), np.median(strokes[here]), np.median(points[here]),
                             round(np.median(lengths[here]))])

    # what cleaning removed
    figure, axis = plt.subplots(figsize=(6.5, 3.2))
    removed = [100 * (1 - summary[c]["usable"] / summary[c]["downloaded"]) for c in CATEGORIES]
    order = np.argsort(removed)
    bars = axis.barh([names[i] for i in order], [removed[i] for i in order], color=BLUE, height=0.6)
    axis.bar_label(bars, fmt="%.1f%%", padding=4, color=MUTED, fontsize=9)
    axis.set(xlabel="Share of downloaded drawings removed (%)", title="Cat lost the most drawings during cleaning")
    axis.grid(axis="x")
    save(figure, folder / "removed.png")

    # distributions per category
    figure, axes = plt.subplots(1, 3, figsize=(8.6, 3.5), sharey=True)
    order = np.argsort([np.median(points[drawings.labels == k]) for k in range(len(CATEGORIES))])
    for axis, values, title in zip(axes, (strokes, points, lengths),
                                   ("Strokes per drawing", "Points per drawing", "Total line length")):
        axis.boxplot([values[drawings.labels == k] for k in order], orientation="horizontal", showfliers=False,
                     widths=0.55, patch_artist=True, tick_labels=[names[k] for k in order],
                     boxprops=dict(facecolor="#cce3fd", edgecolor=BLUE), medianprops=dict(color=BLUE, linewidth=2),
                     whiskerprops=dict(color=GREY), capprops=dict(color=GREY))
        axis.set_title(title)
        axis.grid(axis="x")
    save(figure, folder / "distributions.png")

    # samples
    rng = np.random.default_rng(0)
    figure, axes = plt.subplots(len(CATEGORIES), 10, figsize=(8, 7.2))
    for k, row in enumerate(axes):
        for column, i in enumerate(rng.choice(np.flatnonzero(drawings.labels == k), 10, replace=False)):
            draw_strokes(row[column], drawings.strokes(i), USER_INK, 1)
            doodle_axis(row[column])
        row[0].set_ylabel(names[k], rotation=0, ha="right", va="center", color=MUTED)
    save(figure, folder / "samples.png")

    # how half doodles are made
    figure, axes = plt.subplots(1, 6, figsize=(8, 1.7))
    for axis, k in zip(axes, (1, 5, 6, 3, 7, 8)):
        i = rng.choice(np.flatnonzero(drawings.labels == k))
        whole = drawings.strokes(i)
        draw_strokes(axis, whole, GRID, 1.6)
        draw_strokes(axis, cut_half(whole, 0.55), USER_INK, 1.6)
        doodle_axis(axis)
        axis.set_title(names[k], loc="center", fontsize=9, fontweight="normal")
    save(figure, folder / "half_doodles.png")


if __name__ == "__main__":
    main()
