"""Blind human rating of the three LSTMs (9 categories x 3 models x 2 = 54 drawings).

1. python -m train.human_ratings make
   Creates results/ratings/sheet.png (numbered drawings, no model names) and
   ratings.csv. Each member fills in one column with scores from 1 (cannot
   recognise it) to 5 (clear and complete). Do not open key.csv before that.
2. python -m train.human_ratings summarise
   Prints and saves the average score of each model.
"""
import argparse
import csv
import json

import numpy as np

from src.config import CATEGORIES, RESULTS_DIR, SEED, WEIGHTS_DIR
from src.lstm import load_lstm
from src.plots import AI_INK, MUTED, USER_INK, doodle_axis, draw_strokes, plt, save
from train.evaluate import MODELS, SETTINGS, finish, half_doodles

FOLDER = RESULTS_DIR / "ratings"
RATERS = [f"rater_{i}" for i in range(1, 6)]


def make():
    FOLDER.mkdir(parents=True, exist_ok=True)
    if (FOLDER / "ratings.csv").exists():
        raise SystemExit("ratings.csv already exists. Move it away first, so that no scores are lost.")
    value = json.loads(SETTINGS.read_text())["temperature"]
    halves, _, labels = half_doodles("val", 300)
    # Two drawings per category that were not used in the automatic comparison.
    picked = [i for k in range(9) for i in np.flatnonzero(labels == k)[-2:]]
    halves, labels = [halves[i] for i in picked], labels[picked]
    items = []
    for name in MODELS:
        model, saved = load_lstm(WEIGHTS_DIR / f"{name}.pt")
        for half, drawing, label in zip(halves, finish(model, saved["scale"], halves, labels, value), labels):
            items.append((name, int(label), drawing[:len(half)], drawing[len(half):]))
    order = np.random.default_rng(SEED).permutation(len(items))

    figure, axes = plt.subplots(6, 9, figsize=(11, 8.4))
    with open(FOLDER / "key.csv", "w", newline="") as key, open(FOLDER / "ratings.csv", "w", newline="") as form:
        key, form = csv.writer(key), csv.writer(form)
        key.writerow(["number", "model", "category"])
        form.writerow(["number", "category"] + RATERS)
        for number, (axis, i) in enumerate(zip(axes.flat, order), start=1):
            name, label, user, ai = items[i]
            draw_strokes(axis, user, USER_INK, 1.3)
            draw_strokes(axis, ai, AI_INK, 1.3)
            doodle_axis(axis)
            axis.set_title(f"{number}. {CATEGORIES[label]}", loc="center", fontsize=9, color=MUTED, fontweight="normal")
            key.writerow([number, name, CATEGORIES[label]])
            form.writerow([number, CATEGORIES[label]] + [""] * len(RATERS))
    save(figure, FOLDER / "sheet.png")


def summarise():
    models = {row["number"]: row["model"] for row in csv.DictReader(open(FOLDER / "key.csv"))}
    scores = {name: [] for name in MODELS}
    for row in csv.DictReader(open(FOLDER / "ratings.csv")):
        for rater in RATERS:
            if not row[rater].strip():
                raise SystemExit(f"Missing score: drawing {row['number']}, {rater}")
            score = float(row[rater])
            if not 1 <= score <= 5:
                raise SystemExit(f"Score must be from 1 to 5: drawing {row['number']}, {rater}")
            scores[models[row["number"]]].append(score)
    result = {name: dict(mean=float(np.mean(s)), standard_deviation=float(np.std(s)), ratings=len(s))
              for name, s in scores.items()}
    (FOLDER / "summary.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["make", "summarise"])
    {"make": make, "summarise": summarise}[parser.parse_args().step]()
