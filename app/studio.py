"""The new Doodle Studio tools: photo to doodle and most art styles (local), prompt to doodle and anime (Gemini)."""
import base64
import io
import json
import os
import re

import numpy as np
import requests
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from src.config import CANVAS_SIZE, CATEGORIES, ROOT
from src.preprocess import simplify_strokes

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
MAX_PHOTO_PIXELS = 40_000_000
MAX_PHOTO_POINTS = 1500
MAX_AI_POINTS = 2000
STYLES = {
    "pencil": "a soft graphite pencil sketch on white paper, with light shading",
    "watercolour": "a loose watercolour painting with soft washes and visible paper texture",
    "anime": "a clean anime illustration with bold outlines and cel shading",
    "pop art": "bold pop art with thick black outlines, flat bright colours and halftone dots",
    "crayon": "a child's wax crayon drawing with waxy texture and bright colours",
    "pixel art": "16-bit pixel art with a small colour palette and crisp pixels",
}


class StudioError(ValueError):
    """A problem with what the user sent. The message is shown to the user."""


class NeedsAI(RuntimeError):
    """The online AI cannot be used right now. The message is shown to the user."""


def load_env(path=ROOT / ".env"):
    """Read KEY=value lines from .env into the environment (existing variables win)."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# ------------------------------------------------------------ photo to doodle

def read_photo(data):
    """Open an uploaded image safely, or raise StudioError."""
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PHOTO_PIXELS:
            raise StudioError("This photo is too big. Try a smaller one.")
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise StudioError("That file is not a photo we can open. Try a JPG or PNG.") from None
    return ImageOps.exif_transpose(image).convert("RGB")


def thin(mask):
    """Zhang-Suen thinning: shrink lines to one pixel wide."""
    image = np.pad(mask.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            p = image
            n = [p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:], p[2:, 2:],       # P2..P9, clockwise from the top
                 p[2:, 1:-1], p[2:, :-2], p[1:-1, :-2], p[:-2, :-2]]
            centre = p[1:-1, 1:-1]
            neighbours = sum(n)
            ring = n + [n[0]]
            turns = sum((ring[i] == 0) & (ring[i + 1] == 1) for i in range(8))
            if step == 0:
                a, b = n[0] * n[2] * n[4], n[2] * n[4] * n[6]
            else:
                a, b = n[0] * n[2] * n[6], n[0] * n[4] * n[6]
            remove = (centre == 1) & (neighbours >= 2) & (neighbours <= 6) & (turns == 1) & (a == 0) & (b == 0)
            if remove.any():
                image[1:-1, 1:-1][remove] = 0
                changed = True
        if not changed:
            return image[1:-1, 1:-1].astype(bool)


STEPS = [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]   # straight steps first


def trace(skeleton, min_length):
    """Follow one-pixel lines into strokes, starting from line ends."""
    left = skeleton.copy()
    height, width = left.shape

    def neighbours(y, x):
        return [(y + dy, x + dx) for dy, dx in STEPS
                if 0 <= y + dy < height and 0 <= x + dx < width and left[y + dy, x + dx]]

    ys, xs = np.nonzero(left)
    ends = [(y, x) for y, x in zip(ys, xs) if len(neighbours(y, x)) == 1]
    strokes = []
    for start in ends + list(zip(ys, xs)):
        if not left[start]:
            continue
        path, here = [start], start
        left[here] = False
        while (nxt := neighbours(*here)):
            here = nxt[0]
            left[here] = False
            path.append(here)
        if len(path) >= min_length:
            strokes.append([[float(x) for _, x in path], [float(y) for y, _ in path]])
    return strokes


def photo_to_strokes(image, detail=5):
    """Turn a photo into doodle strokes on the 0-255 canvas. detail is 1 (simple) to 10 (detailed)."""
    if isinstance(detail, bool) or not isinstance(detail, int) or not 1 <= detail <= 10:
        raise StudioError("Detail must be a whole number from 1 to 10.")
    gray = ImageOps.contain(image.convert("L"), (CANVAS_SIZE, CANVAS_SIZE))
    sigma = 2.2 - detail * 0.15                        # less blur = more small details
    soft = np.asarray(gray.filter(ImageFilter.GaussianBlur(sigma)), dtype=float)
    wide = np.asarray(gray.filter(ImageFilter.GaussianBlur(sigma * 1.6)), dtype=float)
    darker_edge = wide - soft                          # difference of Gaussians, positive on dark lines
    share = 2.0 + detail * 0.8                         # percent of pixels that become ink
    mask = darker_edge > max(np.percentile(darker_edge, 100 - share), 1.0)
    strokes = trace(thin(mask), min_length=14 - detail)
    if not strokes:
        raise StudioError("We could not find any lines in this photo. Try one with a clear subject.")

    offset_x = (CANVAS_SIZE - gray.width) / 2           # centre portrait or landscape photos
    offset_y = (CANVAS_SIZE - gray.height) / 2
    strokes = [[[x + offset_x for x in xs], [y + offset_y for y in ys]] for xs, ys in strokes]
    strokes = sorted(simplify_strokes(strokes), key=lambda s: -len(s[0]))   # long outlines are drawn first
    kept, total = [], 0
    for stroke in strokes:
        if total + len(stroke[0]) > MAX_PHOTO_POINTS:
            break
        kept.append(stroke)
        total += len(stroke[0])
    return kept


# ---------------------------------------------------------------- Gemini AI

def ask_gemini(model_setting, default, parts, config):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise NeedsAI("This needs the online AI, but no Gemini key is set up yet. See .env.example.")
    model = os.environ.get(model_setting, default)
    try:
        response = requests.post(GEMINI_URL.format(model), headers={"x-goog-api-key": key},
                                 json={"contents": [{"parts": parts}], "generationConfig": config},
                                 timeout=90)
    except requests.RequestException:
        raise NeedsAI("The online AI is not reachable. Check the internet connection and try again.") from None
    if response.status_code == 429:
        raise NeedsAI("The online AI is busy (too many requests). Wait a minute and try again.")
    if not response.ok:
        raise NeedsAI(f"The online AI said no (error {response.status_code}). Check the key and model in .env.")
    try:
        return response.json()["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, ValueError):
        raise NeedsAI("The online AI did not send a drawing back. Try different words.") from None


DRAW_PROMPT = """You are a doodle artist. Draw "{prompt}" as a simple, cute line doodle, like a
quick marker sketch. Use a 256 by 256 canvas: x goes right, y goes down, both from 0 to 255.
Fill most of the canvas. Use 4 to 30 strokes, in the order a person would draw them (big shapes
first, details last). Each stroke is one pen line with 2 to 60 points; curves need enough points
to look smooth. Answer only with JSON: {{"strokes": [{{"x": [..], "y": [..]}}, ...]}}"""


def clean_ai_strokes(raw):
    """Keep only well-formed strokes inside the canvas."""
    strokes, total = [], 0
    for stroke in raw.get("strokes", []) if isinstance(raw, dict) else []:
        xs, ys = (stroke.get("x"), stroke.get("y")) if isinstance(stroke, dict) else (None, None)
        if not (isinstance(xs, list) and isinstance(ys, list)) or not xs or len(xs) != len(ys):
            continue
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in xs + ys):
            continue
        if total + len(xs) > MAX_AI_POINTS:
            break
        clamp = lambda v: round(min(CANVAS_SIZE - 1, max(0, float(v))), 1)   # noqa: E731
        strokes.append([[clamp(x) for x in xs], [clamp(y) for y in ys]])
        total += len(xs)
    return strokes


# Kids use the prompt box, so clearly unsafe ideas never reach Gemini. A word is caught when it starts or
# ends with a stem ("shotgun", "killer"); stems that start common words ("war", "hell", "die") are left out.
UNSAFE_WORDS = frozenset("""gun kill blood knife bomb murder weapon shoot corpse suicide drug cocaine heroin
    beer vodka alcohol cigarette sex naked nude porn boob penis vagina fuck shit bitch nazi terrorist""".split())
SAFE_WORDS = frozenset({"begun"})


def is_unsafe(prompt):
    words = re.findall(r"[a-z]+", prompt.lower())
    return any(w not in SAFE_WORDS and any(w.startswith(s) or w.endswith(s) for s in UNSAFE_WORDS)
               for w in words)


def read_prompt(data):
    prompt = data.get("prompt") if isinstance(data, dict) else None
    if not isinstance(prompt, str) or not prompt.strip():
        raise StudioError("Type what you would like to see first, for example: a cat wearing a hat.")
    prompt = " ".join(prompt.split())
    if len(prompt) > 200:
        raise StudioError("That is a long idea. Keep it under 200 letters.")
    if is_unsafe(prompt):
        raise StudioError("Let's draw something friendly instead!")
    return prompt


def find_category(prompt):
    """The first of our 9 categories named in the prompt, as its number, or None."""
    for word in re.findall(r"[a-z]+", prompt.lower()):
        for number, category in enumerate(CATEGORIES):
            if word in (category, category + "s", category + "es", category[:-1] + "ies"):
                return number
    return None


def prompt_to_strokes(prompt):
    parts = ask_gemini("GEMINI_TEXT_MODEL", "gemini-flash-latest", [{"text": DRAW_PROMPT.format(prompt=prompt)}],
                       {"responseMimeType": "application/json", "temperature": 0.8})
    try:
        strokes = clean_ai_strokes(json.loads("".join(part.get("text", "") for part in parts)))
    except ValueError:
        strokes = []
    if not strokes:
        raise NeedsAI("The online AI could not draw that. Try different words.")
    return strokes


def _edges(image, gain):
    """Outlines as a grey image: white paper, darker where the photo has edges. More gain, darker lines."""
    grey = ImageOps.grayscale(image).filter(ImageFilter.GaussianBlur(1.2))
    edge = np.asarray(grey.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    return Image.fromarray((255 - np.clip(edge * gain, 0, 255)).astype(np.uint8))


def _pencil(image):
    grey = np.asarray(ImageOps.grayscale(image), dtype=np.float32)
    blur = np.asarray(Image.fromarray(255 - grey.astype(np.uint8)).filter(ImageFilter.GaussianBlur(12)), np.float32)
    dodge = np.clip(grey * 255 / np.maximum(1, 255 - blur), 0, 255)   # colour dodge: classic pencil look
    return ImageOps.autocontrast(Image.fromarray(dodge.astype(np.uint8)), cutoff=1).convert("RGB")


def _watercolour(image):
    soft = image.filter(ImageFilter.MedianFilter(7)).filter(ImageFilter.MedianFilter(7))
    soft = ImageEnhance.Color(soft).enhance(1.25).filter(ImageFilter.SMOOTH_MORE)
    wash = Image.blend(soft, Image.new("RGB", soft.size, (255, 252, 245)), 0.18)
    return ImageChops.multiply(wash, _edges(image, 4).convert("RGB"))


def _pop_art(image):
    bold = ImageOps.posterize(ImageEnhance.Color(image).enhance(2.0), 2)
    bold = ImageEnhance.Contrast(bold.filter(ImageFilter.MedianFilter(5))).enhance(1.2)
    outline = _edges(image, 8).point(lambda v: 0 if v < 170 else 255).filter(ImageFilter.MinFilter(3)).convert("RGB")
    return ImageChops.multiply(bold, outline)


def _crayon(image):
    flat = ImageOps.posterize(ImageEnhance.Color(image).enhance(1.6).filter(ImageFilter.MedianFilter(5)), 3)
    grain = np.random.default_rng(7).integers(0, 256, (flat.height, flat.width), dtype=np.uint8)
    wax = Image.fromarray(grain).filter(ImageFilter.BoxBlur(1)).point(lambda v: 255 if v > 80 else 0)
    textured = Image.composite(flat, Image.new("RGB", flat.size, (255, 255, 255)), wax)   # paper shows through
    return ImageChops.multiply(textured, _edges(image, 5).convert("RGB"))


def _pixel_art(image):
    tiny = ImageOps.contain(image, (72, 72), Image.Resampling.BOX).quantize(16).convert("RGB")
    return tiny.resize((tiny.width * 12, tiny.height * 12), Image.Resampling.NEAREST)


# These run on this computer in a fraction of a second. Anime needs the online AI.
LOCAL_STYLES = {"pencil": _pencil, "watercolour": _watercolour, "pop art": _pop_art,
                "crayon": _crayon, "pixel art": _pixel_art}


def restyle(image, style):
    if style not in STYLES:
        raise StudioError("Pick one of the art styles.")
    if style in LOCAL_STYLES:
        picture = LOCAL_STYLES[style](ImageOps.contain(image.convert("RGB"), (900, 900)))
        buffer = io.BytesIO()
        picture.save(buffer, "PNG")
        return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    small = ImageOps.contain(image, (1024, 1024))
    buffer = io.BytesIO()
    small.save(buffer, "JPEG", quality=90)
    parts = ask_gemini("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image", [
        {"text": f"Redraw this photo as {STYLES[style]}. Keep the same subject, pose and framing."},
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buffer.getvalue()).decode()}},
    ], {"responseModalities": ["TEXT", "IMAGE"]})
    for part in parts:
        picture = part.get("inlineData") or part.get("inline_data")
        if picture:
            mime = picture.get("mimeType") or picture.get("mime_type") or "image/png"
            return f"data:{mime};base64,{picture['data']}"
    raise NeedsAI("The online AI did not send a picture back. Try again or pick another style.")
