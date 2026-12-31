"""Doodle Completer web app.

Run from the project folder:  python -m app.app
Then open http://127.0.0.1:5000
"""
import json
import math

import torch
from flask import Flask, jsonify, render_template, request

from src.classifier import load_classifier
from src.config import CANVAS_SIZE, CATEGORIES, WEIGHTS_DIR
from src.lstm import load_lstm
from src.preprocess import count_points, line_length, simplify_strokes
from src.render import render
from src.sample import complete_many

CHOICES = 3
MIN_LINE_LENGTH = 40         # shorter drawings do not give the models enough to work with
MAX_RAW_POINTS = 20_000
MAX_POINTS = 200             # after simplification


class BadDrawing(ValueError):
    """The drawing cannot be used. The message is shown to the user."""


class DoodleCompleter:
    """Loads the trained models once and uses them for every request."""

    def __init__(self):
        settings = json.loads((WEIGHTS_DIR / "app_settings.json").read_text())
        self.classifier = load_classifier(WEIGHTS_DIR / "classifier_half.pt")
        self.lstm, saved = load_lstm(WEIGHTS_DIR / settings["lstm"])
        self.scale = saved["scale"]
        self.temperature = settings["temperature"]
        self.unsure_below = settings["unsure_below"]

    @torch.no_grad()
    def __call__(self, strokes, seed):
        image = torch.from_numpy(render(strokes)).float()[None, None] / 255
        probabilities = torch.softmax(self.classifier(image)[0], dim=0)
        top = torch.topk(probabilities, CHOICES)
        labels = top.indices.tolist()
        drawings = complete_many(self.lstm, self.scale, [strokes] * CHOICES, labels,
                                 seed=seed, temperature=self.temperature)
        return {
            "choices": [
                {"category": CATEGORIES[label], "prob": round(float(prob), 4),
                 "user_strokes": strokes, "ai_strokes": ai_strokes}
                for label, prob, ai_strokes in zip(labels, top.values, drawings)
            ],
            "unsure": bool(top.values[0] < self.unsure_below),
            "seed": seed,
        }


def read_strokes(data):
    """Check the request and return clean strokes, or raise BadDrawing."""
    if not isinstance(data, dict) or not isinstance(data.get("strokes"), list):
        raise BadDrawing("The drawing could not be read. Clear the page and draw again.")
    total = 0
    for stroke in data["strokes"]:
        valid = (isinstance(stroke, list) and len(stroke) == 2
                 and all(isinstance(axis, list) and axis for axis in stroke)
                 and len(stroke[0]) == len(stroke[1]))
        numbers = [value for axis in stroke for value in axis] if valid else [None]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                   and 0 <= v <= CANVAS_SIZE for v in numbers):
            raise BadDrawing("The drawing could not be read. Clear the page and draw again.")
        total += len(stroke[0])
        if total > MAX_RAW_POINTS:
            raise BadDrawing("This drawing has too many lines. Clear the page and draw something simpler.")
    if not data["strokes"]:
        raise BadDrawing("The page is empty. Draw about half of something first.")

    strokes = simplify_strokes(data["strokes"])
    if line_length(strokes) < MIN_LINE_LENGTH:
        raise BadDrawing("That is too little to work with. Add a few longer lines.")
    if count_points(strokes) > MAX_POINTS:
        raise BadDrawing("This drawing has too much detail. Undo a few lines and try again.")
    return strokes


def read_seed(data):
    seed = data.get("seed", 42)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2 ** 32:
        raise BadDrawing("The seed must be a whole number from 0 to 4294967295.")
    return seed


def create_app(completer=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
    completer = completer or DoodleCompleter()

    @app.get("/")
    def home():
        return render_template("index.html", categories=CATEGORIES)

    @app.post("/api/complete")
    def complete_drawing():
        data = request.get_json(silent=True)
        strokes = read_strokes(data)
        return jsonify(completer(strokes, read_seed(data)))

    @app.errorhandler(BadDrawing)
    def bad_drawing(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="This drawing is too large. Clear the page and draw something simpler."), 413

    @app.errorhandler(500)
    def crashed(_):
        return jsonify(error="The drawing could not be finished. Try again."), 500

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
