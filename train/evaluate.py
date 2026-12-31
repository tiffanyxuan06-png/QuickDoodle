"""Evaluate the trained models. Run the steps in this order:

python -m train.evaluate classifiers   accuracy, confusion matrix and the "unsure" limit
python -m train.evaluate temperature   choose the sampling temperature with the baseline
python -m train.evaluate compare       compare the 3 LSTMs and choose the final one
python -m train.evaluate test          final model on the test set (do this once, at the end)

Every choice uses the validation set. The test set is only used for final numbers.
"""
import argparse
import csv
import json
import math

import numpy as np
import requests
import torch

from src.classifier import load_classifier
from src.config import CATEGORIES, CUT_RANGE, RESULTS_DIR, SEED, WEIGHTS_DIR
from src.dataset import DoodleImages, Drawings
from src.lstm import load_lstm
from src.plots import (AI_INK, AQUA, BLUE, GREY, MUTED, ORANGE, USER_INK, doodle_axis, draw_strokes, plt,
                       save)
from src.preprocess import cut_half, is_short_enough
from src.render import render
from src.sample import complete_many
from train.train_classifier import predict, top_k_accuracy
from train.train_lstm import evaluate_loss

MODELS = {"baseline": "Baseline", "exp1_two_layers": "Exp. 1: two layers", "exp2_resize": "Exp. 2: resizing"}
COLORS = {"baseline": BLUE, "exp1_two_layers": ORANGE, "exp2_resize": AQUA}
SIZES = (0.75, 1.0, 1.15)
SETTINGS = WEIGHTS_DIR / "app_settings.json"
NAMES = [c.capitalize() for c in CATEGORIES]


# ----------------------------------------------------------------- small helpers
def update_settings(**values):
    old = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    SETTINGS.write_text(json.dumps(old | values, indent=2))


def write_json(name, data):
    (RESULTS_DIR / name).write_text(json.dumps(data, indent=2))
    print(name, json.dumps(data, indent=2))


def margin(share, n):
    """Half-width of the 95% confidence interval of a percentage."""
    return 1.96 * math.sqrt(share * (1 - share) / n)


@torch.no_grad()
def probabilities_for(model, drawings):
    images = torch.from_numpy(np.stack([render(d) for d in drawings])).float()[:, None] / 255
    return torch.cat([torch.softmax(model(part), 1) for part in images.split(500)]).numpy()


def half_doodles(split, per_category, size=1.0):
    """The same half doodles every time: fixed drawings and fixed cuts."""
    drawings, rng = Drawings(split), np.random.default_rng(SEED)
    halves, full, labels = [], [], []
    for label in range(len(CATEGORIES)):
        for i in np.flatnonzero(drawings.labels == label)[:per_category]:
            strokes = [[[x * size for x in xs], [y * size for y in ys]] for xs, ys in drawings.strokes(i)]
            full.append(strokes)
            halves.append(cut_half(strokes, rng.uniform(*CUT_RANGE)))
            labels.append(label)
    return halves, full, np.array(labels)


def finish(model, scale, halves, labels, temperature, seed=SEED, batch=300):
    """Return the complete drawings: the user's strokes plus the model's strokes."""
    result = []
    for start in range(0, len(halves), batch):
        part = halves[start:start + batch]
        new = complete_many(model, scale, part, labels[start:start + batch], seed + start, temperature)
        result += [user + ai for user, ai in zip(part, new)]
    return result


def recognised(judge, drawings, labels):
    """For each drawing: did the judge see the category we asked for?"""
    return probabilities_for(judge, drawings).argmax(1) == labels


# ------------------------------------------------------------------- classifiers
def confusion_chart(probabilities, labels, path, title):
    matrix = np.zeros((9, 9))
    np.add.at(matrix, (labels, probabilities.argmax(1)), 1)
    matrix = 100 * matrix / matrix.sum(1, keepdims=True)
    figure, axis = plt.subplots(figsize=(5.6, 4.8))
    axis.imshow(matrix, cmap="Blues", vmin=0, vmax=100)
    for row in range(9):
        for column in range(9):
            if matrix[row, column] >= 0.5:
                axis.text(column, row, f"{matrix[row, column]:.0f}", ha="center", va="center", fontsize=9,
                          color="white" if matrix[row, column] > 55 else MUTED)
    axis.set_xticks(range(9), NAMES, rotation=40, ha="right")
    axis.set_yticks(range(9), NAMES)
    axis.set(xlabel="Predicted category", ylabel="True category", title=title)
    save(figure, path)
    return matrix


def airplanes(count=1000):
    """Drawings of something the classifier was never trained on."""
    url = "https://storage.googleapis.com/quickdraw_dataset/full/simplified/airplane.ndjson"
    drawings = []
    with requests.get(url, stream=True, timeout=60) as response:
        for line in response.iter_lines(chunk_size=1 << 16):
            record = json.loads(line)
            if record["recognized"] and is_short_enough(record["drawing"]):
                drawings.append(record["drawing"])
            if len(drawings) == count:
                break
    rng = np.random.default_rng(SEED)
    return [cut_half(d, rng.uniform(*CUT_RANGE)) for d in drawings]


def classifiers():
    half, judge = load_classifier(WEIGHTS_DIR / "classifier_half.pt"), load_classifier(WEIGHTS_DIR / "classifier_judge.pt")
    report = {}
    predictions = {}
    for split in ("val", "test"):
        for name, model, is_half in (("half", half, True), ("judge", judge, False)):
            p, labels = predict(model, DoodleImages(Drawings(split), half=is_half, training=False))
            predictions[name, split] = p, labels
            report[f"{name}_{split}"] = dict(
                top1=top_k_accuracy(p, labels, 1), top3=top_k_accuracy(p, labels, 3),
                per_category={c: float((p[labels == k].argmax(1) == k).mean()) for k, c in enumerate(CATEGORIES)})

    # "Unsure" limit: the value that best separates right from wrong guesses on the validation set
    p, labels = predictions["half", "val"]
    top, right = p.max(1), p.argmax(1) == labels
    limits = np.arange(0.30, 0.96, 0.01)
    balanced = [((top[~right] < limit).mean() + (top[right] >= limit).mean()) / 2 for limit in limits]
    limit = round(float(limits[int(np.argmax(balanced))]), 2)
    update_settings(unsure_below=limit)
    planes = probabilities_for(half, airplanes())
    test_p, test_labels = predictions["half", "test"]
    test_right = test_p.argmax(1) == test_labels
    report["unsure"] = dict(
        limit=limit,
        test_wrong_guesses_flagged=float((test_p.max(1)[~test_right] < limit).mean()),
        test_right_guesses_flagged=float((test_p.max(1)[test_right] < limit).mean()),
        airplanes_flagged=float((planes.max(1) < limit).mean()),
        airplanes_guessed_as={CATEGORIES[k]: int(n) for k, n in enumerate(np.bincount(planes.argmax(1), minlength=9))})
    confusion_chart(test_p, test_labels, RESULTS_DIR / "confusion_half.png", "Half doodles: share of guesses (%), test set")
    write_json("classifiers.json", report)

    figure, axes = plt.subplots(1, 2, figsize=(7.6, 2.9), sharey=True)
    for axis, task, title in zip(axes, ("half", "judge"), ("Half-doodle classifier", "Judge (complete doodles)")):
        rows = list(csv.DictReader(open(RESULTS_DIR / f"classifier_{task}" / "history.csv")))
        epochs = [int(r["epoch"]) for r in rows]
        axis.plot(epochs, [100 * float(r["train_top1"]) for r in rows], color=GREY, label="Training")
        axis.plot(epochs, [100 * float(r["val_top1"]) for r in rows], color=BLUE, marker="o", markersize=4, label="Validation")
        axis.set(xlabel="Epoch", title=title)
        axis.grid(axis="y")
    axes[0].set_ylabel("Top-1 accuracy (%)")
    axes[0].legend()
    save(figure, RESULTS_DIR / "classifier_curves.png")


# ------------------------------------------------------------------- temperature
def temperature():
    judge = load_classifier(WEIGHTS_DIR / "classifier_judge.pt")
    model, saved = load_lstm(WEIGHTS_DIR / "baseline.pt")
    halves, _, labels = half_doodles("val", 100)
    scores = {}
    for value in (0.2, 0.35, 0.5, 0.7, 1.0):
        scores[value] = float(recognised(judge, finish(model, saved["scale"], halves, labels, value), labels).mean())
    # Scores this close are a tie, so take the highest temperature within 1 point
    # of the best score: it gives more variety when users press "Generate again".
    best = max(value for value, score in scores.items() if score >= max(scores.values()) - 0.01)
    update_settings(temperature=best)
    write_json("temperature.json", dict(recognised=scores, chosen=best, drawings=len(labels)))


# ------------------------------------------------------------------- experiments
def compare(per_category=200):
    judge = load_classifier(WEIGHTS_DIR / "classifier_judge.pt")
    value = json.loads(SETTINGS.read_text())["temperature"]
    val = Drawings("val")
    report = {"models": {}, "references": {}, "temperature": value}
    examples = {}
    for size in SIZES:
        halves, full, labels = half_doodles("val", per_category, size)
        report["references"][str(size)] = dict(half=float(recognised(judge, halves, labels).mean()),
                                               real=float(recognised(judge, full, labels).mean()))
        for name in MODELS:
            model, saved = load_lstm(WEIGHTS_DIR / f"{name}.pt")
            entry = report["models"].setdefault(name, dict(best_epoch=saved["epoch"], nll={}, recognised={}, margin={}))
            entry["nll"][str(size)] = evaluate_loss(model, val, saved["scale"], "cpu", size=size)
            drawings = finish(model, saved["scale"], halves, labels, value)
            right = recognised(judge, drawings, labels)
            entry["recognised"][str(size)] = float(right.mean())
            entry["margin"][str(size)] = margin(right.mean(), len(right))
            if size == 1.0:
                entry["per_category"] = {c: float(right[labels == k].mean()) for k, c in enumerate(CATEGORIES)}
                examples[name] = drawings
    for entry in report["models"].values():
        entry["mean_recognised"] = float(np.mean(list(entry["recognised"].values())))
    # Rule fixed in advance: highest recognition, averaged over the three sizes.
    final = max(report["models"], key=lambda name: report["models"][name]["mean_recognised"])
    report["final"] = final
    report["drawings_per_size"] = len(labels)
    update_settings(lstm=f"{final}.pt")
    write_json("comparison.json", report)

    learning_curves()
    comparison_charts(report)
    halves, full, labels = half_doodles("val", per_category)
    example_grid(halves, full, labels, examples)


def learning_curves():
    figure, axes = plt.subplots(1, 3, figsize=(8.6, 2.9), sharey=True)
    for axis, name in zip(axes, MODELS):
        rows = list(csv.DictReader(open(RESULTS_DIR / name / "history.csv")))
        epochs = [int(r["epoch"]) for r in rows]
        axis.plot(epochs, [float(r["train_loss"]) for r in rows], color=GREY, label="Training")
        axis.plot(epochs, [float(r["val_loss"]) for r in rows], color=COLORS[name], marker="o", markersize=4, label="Validation")
        axis.set(title=MODELS[name], xlabel="Epoch", xticks=range(2, max(epochs) + 1, 2))
        axis.grid(axis="y")
        axis.legend()
    axes[0].set_ylabel("Loss per point (lower is better)")
    save(figure, RESULTS_DIR / "learning_curves.png")


def comparison_charts(report):
    figure, axis = plt.subplots(figsize=(7.4, 3.4))
    for offset, name in enumerate(MODELS):
        entry = report["models"][name]
        x = np.arange(len(SIZES)) + (offset - 1) * 0.25
        heights = [100 * entry["recognised"][str(s)] for s in SIZES]
        errors = [100 * entry["margin"][str(s)] for s in SIZES]
        axis.bar(x, heights, width=0.23, color=COLORS[name], label=MODELS[name])
        axis.errorbar(x, heights, yerr=errors, fmt="none", ecolor=MUTED, elinewidth=1, capsize=3)
        for a, b, c in zip(x, heights, errors):
            axis.text(a, b - c - 2, f"{b:.1f}", ha="center", va="top", fontsize=8.5, color="black")
    real = report["references"]["1.0"]["real"] * 100
    half = report["references"]["1.0"]["half"] * 100
    for height, text in ((real, "Real drawings"), (half, "Half doodles, unfinished")):
        axis.axhline(height, color=GREY, linewidth=1.2, linestyle="--")
        axis.text(2.42, height, f"{text}\n{height:.0f}%", va="center", fontsize=8.5, color=MUTED)
    axis.set_xticks(range(3), [f"{s:g}× size" for s in SIZES])
    axis.set(ylabel="Recognised by the judge (%)", ylim=(0, 108))
    axis.legend(ncols=3, loc="upper center", bbox_to_anchor=(0.5, 1.15))
    axis.grid(axis="y")
    save(figure, RESULTS_DIR / "comparison.png")

    figure, axis = plt.subplots(figsize=(7.4, 3.6))
    final = report["models"][report["final"]]["per_category"]
    order = sorted(CATEGORIES, key=final.get)
    for row, category in enumerate(order):
        values = [100 * report["models"][n]["per_category"][category] for n in MODELS]
        axis.plot([min(values), max(values)], [row, row], color="#e6e6e6", linewidth=3, zorder=1)
        for name, value in zip(MODELS, values):
            axis.scatter(value, row, s=60, color=COLORS[name], edgecolor="white", linewidth=1.5, zorder=2,
                         label=MODELS[name] if row == 0 else None)
    axis.set_yticks(range(9), [c.capitalize() for c in order])
    axis.set(xlabel="Finished doodles recognised by the judge (%), normal size", xlim=(75, 101))
    axis.legend(ncols=3, loc="upper center", bbox_to_anchor=(0.45, 1.13))
    axis.grid(axis="x")
    save(figure, RESULTS_DIR / "per_category.png")


def example_grid(halves, full, labels, examples):
    """First validation drawing of each category: not hand-picked."""
    figure, axes = plt.subplots(5, 9, figsize=(8.6, 5))
    rows = ["User's half"] + list(MODELS.values()) + ["Real drawing"]
    for k in range(9):
        i = int(np.flatnonzero(labels == k)[0])
        n = len(halves[i])
        pictures = [(halves[i], [])] + [(examples[m][i][:n], examples[m][i][n:]) for m in MODELS] + [(full[i], [])]
        for row, (user, ai) in enumerate(pictures):
            axis = axes[row, k]
            draw_strokes(axis, user, USER_INK, 1.2)
            draw_strokes(axis, ai, AI_INK, 1.2)
            doodle_axis(axis)
            if row == 0:
                axis.set_title(NAMES[k], loc="center", fontsize=9, fontweight="normal")
            if k == 0:
                axis.set_ylabel(rows[row].replace(": ", ":\n").replace("User's half", "User's\nhalf").replace("Real drawing", "Real\ndrawing"),
                                rotation=0, ha="right", va="center", fontsize=8.5)
    save(figure, RESULTS_DIR / "examples.png")


# ---------------------------------------------------------------------- test set
def test(per_category=200):
    settings = json.loads(SETTINGS.read_text())
    judge = load_classifier(WEIGHTS_DIR / "classifier_judge.pt")
    classifier = load_classifier(WEIGHTS_DIR / "classifier_half.pt")
    model, saved = load_lstm(WEIGHTS_DIR / settings["lstm"])
    halves, full, labels = half_doodles("test", per_category)
    drawings = finish(model, saved["scale"], halves, labels, settings["temperature"])
    right = recognised(judge, drawings, labels)
    report = dict(
        model=settings["lstm"], drawings=len(labels),
        nll=evaluate_loss(model, Drawings("test"), saved["scale"], "cpu"),
        recognised=float(right.mean()), margin=margin(right.mean(), len(right)),
        half=float(recognised(judge, halves, labels).mean()), real=float(recognised(judge, full, labels).mean()),
        per_category={c: float(right[labels == k].mean()) for k, c in enumerate(CATEGORIES)})

    # What app users see: the 3 choices picked by the classifier
    top3 = np.argsort(-probabilities_for(classifier, halves), axis=1)[:, :3]
    report["app_choices"] = {}
    for rank in range(3):
        asked = top3[:, rank]
        seen = recognised(judge, finish(model, saved["scale"], halves, asked, settings["temperature"]), asked)
        report["app_choices"][f"choice_{rank + 1}"] = float(seen.mean())
    write_json("test.json", report)

    # Error analysis: random failures, not hand-picked
    guesses = probabilities_for(judge, drawings).argmax(1)
    wrong = np.random.default_rng(SEED).choice(np.flatnonzero(~right), 14, replace=False)
    figure, axes = plt.subplots(2, 7, figsize=(8.6, 3))
    for axis, i in zip(axes.flat, sorted(wrong)):
        n = len(halves[i])
        draw_strokes(axis, drawings[i][:n], USER_INK, 1.4)
        draw_strokes(axis, drawings[i][n:], AI_INK, 1.4)
        doodle_axis(axis)
        axis.set_title(f"{NAMES[labels[i]]}, seen\nas {CATEGORIES[guesses[i]]}", loc="center", fontsize=8.5, fontweight="normal")
    save(figure, RESULTS_DIR / "failures.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["classifiers", "temperature", "compare", "test"])
    {"classifiers": classifiers, "temperature": temperature, "compare": compare, "test": test}[parser.parse_args().step]()
