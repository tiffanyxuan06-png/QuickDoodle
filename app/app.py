"""Doodle Completer web app.

Run from the project folder:  python -m app.app
Then open http://127.0.0.1:5000
"""
import io
import json
import math
import os

import torch
from flask import Flask, Request, jsonify, render_template, request

from src.classifier import load_classifier
from src.config import CANVAS_SIZE, CATEGORIES, WEIGHTS_DIR
from src.lstm import load_lstm
from src.preprocess import count_points, line_length, simplify_strokes
from src.render import render
from src.sample import MAX_NEW_POINTS, complete_many

from .studio import (NICKNAMES, NeedsAI, StudioError, find_category, load_env, photo_to_strokes, prompt_to_strokes,
                     read_photo, read_prompt, restyle)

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

    def probabilities(self, strokes):
        image = torch.from_numpy(render(strokes)).float()[None, None] / 255
        return torch.softmax(self.classifier(image)[0], dim=0)

    @torch.no_grad()
    def guess(self, strokes):
        """The classifier's best guess so far: what the hamster says while you draw."""
        prob, label = torch.max(self.probabilities(strokes), dim=0)
        return {"category": CATEGORIES[int(label)], "prob": round(float(prob), 4)}

    @torch.no_grad()
    def __call__(self, strokes, seed):
        top = torch.topk(self.probabilities(strokes), CHOICES)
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

    @torch.no_grad()
    def draw(self, label, seed):
        """Draw a whole doodle of one category from a tiny dot, or None if every try was a scribble.

        Three tries at once; tries that hit the point limit are scribbles, and the classifier picks
        the most convincing of the rest.
        """
        start = [[[127, 128], [127, 128]]]
        drawings = complete_many(self.lstm, self.scale, [start] * CHOICES, [label] * CHOICES,
                                 seed=seed, temperature=self.temperature)
        good = [drawing for drawing in drawings if 0 < count_points(drawing) < MAX_NEW_POINTS]
        if not good:
            return None

        def belief(drawing):
            return float(self.probabilities(drawing)[label])
        return max(good, key=belief)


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


class MemoryRequest(Request):
    """Keeps uploads in memory: Flask would put photos over 500 KB in a temporary file."""

    def _get_file_stream(self, *args, **kwargs):
        return io.BytesIO()


def create_app(completer=None):
    app = Flask(__name__)
    app.request_class = MemoryRequest
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024     # photos are shrunk in the browser first
    load_env()
    own_model_only = os.environ.get("OWN_MODEL_ONLY") == "1"      # the online version never uses Gemini
    completer = completer or DoodleCompleter()

    @app.get("/")
    def home():
        return render_template("index.html", categories=CATEGORIES, own_model_only=own_model_only)

    @app.get("/studio")
    def studio():
        return home()

    @app.post("/api/photo")
    def photo_doodle():
        upload = request.files.get("photo")
        if upload is None:
            raise StudioError("Choose a photo first.")
        detail = request.form.get("detail", "5")
        image = read_photo(upload.read())
        return jsonify(strokes=photo_to_strokes(image, int(detail) if detail.isdigit() else 0, request.form.get("artist", "simple")))

    @app.post("/api/prompt")
    def prompt_doodle():
        data = request.get_json(silent=True)
        prompt = read_prompt(data)
        label = find_category(prompt, NICKNAMES if own_model_only else {})
        if own_model_only and label is None:
            raise StudioError(f"I can only draw 9 things here: {', '.join(CATEGORIES[:-1])} and {CATEGORIES[-1]}. Pick one!")
        seed, ours = read_seed(data), None
        for attempt in range(3 if label is not None else 0):      # now and then every try is a scribble
            ours = completer.draw(label, (seed + attempt * 7919) % 2 ** 32)
            if ours is not None:
                break
        if own_model_only:
            if ours is None:
                raise NeedsAI("That one didn't work. Please try again!")
            return jsonify(prompt=prompt, ai_strokes=None, ai_problem=None, category=CATEGORIES[label], our_strokes=ours)
        try:
            ai_strokes, ai_problem = prompt_to_strokes(prompt), None
        except NeedsAI as problem:
            if ours is None:
                raise
            ai_strokes, ai_problem = None, str(problem)    # our model still drew something offline
        return jsonify(prompt=prompt, ai_strokes=ai_strokes, ai_problem=ai_problem,
                       category=CATEGORIES[label] if ours else None, our_strokes=ours)

    @app.post("/api/style")
    def art_style():
        upload = request.files.get("photo")
        if upload is None:
            raise StudioError("Choose a photo first.")
        return jsonify(image=restyle(read_photo(upload.read()), request.form.get("style", "")))

    @app.post("/api/guess")
    def guess_drawing():
        return jsonify(completer.guess(read_strokes(request.get_json(silent=True))))

    @app.post("/api/complete")
    def complete_drawing():
        data = request.get_json(silent=True)
        strokes = read_strokes(data)
        return jsonify(completer(strokes, read_seed(data)))

    @app.errorhandler(BadDrawing)
    @app.errorhandler(StudioError)
    def bad_drawing(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(NeedsAI)
    def needs_ai(error):
        return jsonify(error=str(error)), 503

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="This is too large. Try a smaller photo, or clear the page and draw something simpler."), 413

    @app.errorhandler(500)
    def crashed(_):
        return jsonify(error="The drawing could not be finished. Try again."), 500

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
