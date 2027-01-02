"""The new Doodle Studio tools: photo to doodle and art styles (local), prompt to doodle (Gemini)."""
import base64
import io
import os
import re
import time

import numpy as np
import requests
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from src.config import CANVAS_SIZE, CATEGORIES, ROOT

from .line_ai import line_drawing
from .svg import svg_to_strokes

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
TEXT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]   # free and fast; the second one is the backup
THINKING = "medium"                              # "minimal" is about twice as fast, but less careful
AI_SECONDS = 60                                  # longest wait for the online AI, all tries together
TRY_NEXT = (404, 429, 500, 502, 503, 504)        # model closed or busy: ask the next one
MAX_PHOTO_PIXELS = 40_000_000
PHOTO_SIZE = 420                                 # photos are traced at this size
MAX_PHOTO_POINTS = 1500
AI_LINES_SIZE = 300                              # the network draws fewer, bigger lines on a small photo
MAX_AI_POINTS = 2000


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


def _flatten(pixels, reach=6, limit=24, rounds=3):
    """Average every pixel with nearby pixels of a similar colour: texture goes away, edges stay."""
    for _ in range(rounds):
        total, weight = np.zeros_like(pixels), np.zeros(pixels.shape[:2] + (1,), np.float32)
        for dy in range(-reach, reach + 1, 2):
            for dx in range(-reach, reach + 1, 2):
                near = np.roll(pixels, (dy, dx), (0, 1))
                alike = np.exp(-((pixels - near) ** 2).sum(2, keepdims=True) / (2 * limit * limit))
                total, weight = total + near * alike, weight + alike
        pixels = total / weight
    return pixels


def trace(skeleton, min_length):
    """Follow one-pixel lines into paths of (y, x), starting from line ends. At a crossing, go straight on."""
    left = skeleton.copy()
    height, width = left.shape

    def neighbours(y, x):
        return [(y + dy, x + dx) for dy, dx in STEPS
                if 0 <= y + dy < height and 0 <= x + dx < width and left[y + dy, x + dx]]

    points = [(int(y), int(x)) for y, x in zip(*np.nonzero(left))]
    ends = [point for point in points if len(neighbours(*point)) == 1]
    paths = []
    for start in ends + points:
        if not left[start]:
            continue
        path = [start]
        left[start] = False
        while options := neighbours(*path[-1]):
            (y, x), (old_y, old_x) = path[-1], path[max(0, len(path) - 7)]

            def straight(step):
                dy, dx = step[0] - y, step[1] - x
                return (dy * (y - old_y) + dx * (x - old_x)) / (dy * dy + dx * dx) ** 0.5

            path.append(max(options, key=straight) if len(path) > 2 else options[0])
            left[path[-1]] = False
        if len(path) >= min_length:
            paths.append(path)
    return paths


def _spread(seed, mask):
    """Grow the seed pixels along the mask, so weak parts stay if they touch a strong line."""
    while True:
        around = np.pad(seed, 1)
        grown = np.any([around[a:a + seed.shape[0], b:b + seed.shape[1]] for a in range(3) for b in range(3)], axis=0)
        grown &= mask
        if (grown == seed).all():
            return seed
        seed = grown


def _smooth_path(path, reach=4):
    """Take the steps out of a pixel path with a moving average. Both ends stay where they are."""
    points = np.array(path, dtype=float)
    if len(points) < 2 * reach + 2:
        return points
    longer = np.concatenate([np.repeat(points[:1], reach, 0), points, np.repeat(points[-1:], reach, 0)])
    sums = np.cumsum(np.concatenate([np.zeros((1, 2)), longer]), axis=0)
    smooth = (sums[2 * reach + 1:] - sums[:-2 * reach - 1]) / (2 * reach + 1)
    smooth[0], smooth[-1] = points[0], points[-1]
    return smooth


def _simple_lines(pixels, detail):
    """Image processing: find the thin dark lines and edges with a difference of Gaussians."""
    sigma = 2.6 - detail * 0.1                         # less blur = more small details
    dark = []
    for colour in range(3):                            # red, green and blue: also finds edges between equal greys
        layer = Image.fromarray(pixels[:, :, colour])
        near = np.asarray(layer.filter(ImageFilter.GaussianBlur(sigma)), np.float32)
        wide = np.asarray(layer.filter(ImageFilter.GaussianBlur(sigma * 1.6)), np.float32)
        dark.append(wide - near)                       # positive on dark lines
    dark = _without_border(np.max(dark, axis=0))
    level = 4 + (detail - 1) * 0.9
    strong = dark > max(np.percentile(dark, 98 - level * 0.6), 2.0)
    weak = dark > max(np.percentile(dark, 93 - level * 1.3), 1.2)
    return strong, weak


def _ai_lines(pixels, detail):
    """AI: the ready-made network of the AI sketch draws the lines. We only keep its dark ones."""
    sketch = _ask_network(Image.fromarray(pixels), AI_LINES_SIZE).filter(ImageFilter.GaussianBlur(1.1))
    dark = _without_border(1 - np.asarray(sketch, np.float32) / 255)
    level = 0.58 - detail * 0.025                      # more detail = lighter lines are kept too
    return dark > level, dark > level * 0.45


def _without_border(dark):
    dark[:5] = dark[-5:] = dark[:, :5] = dark[:, -5:] = 0        # the photo's border is not a line
    return dark


def photo_to_strokes(image, detail=5, artist="simple"):
    """Turn a photo into doodle strokes on the 0-255 canvas.

    detail is 1 (simple) to 10 (detailed). artist is "simple" (image processing) or "ai" (network)."""
    if isinstance(detail, bool) or not isinstance(detail, int) or not 1 <= detail <= 10:
        raise StudioError("Detail must be a whole number from 1 to 10.")
    if artist not in ARTISTS:
        raise StudioError("Pick simple lines or AI lines.")
    image = ImageOps.contain(image.convert("RGB"), (PHOTO_SIZE, PHOTO_SIZE))
    small = image
    for _ in range(3):                                 # wipe out fur, brush marks and noise, keep big shapes
        small = small.filter(ImageFilter.MedianFilter(5))
    pixels = _flatten(np.asarray(small, dtype=np.float32), limit=28 - detail * 0.8, rounds=4).clip(0, 255).astype(np.uint8)

    strong, weak = ARTISTS[artist](pixels, detail)
    paths = trace(thin(_spread(strong, weak)), min_length=int(34 - detail * 2.2))
    if not paths:
        raise StudioError("We could not find any lines in this photo. Try one with a clear subject.")

    scale = (CANVAS_SIZE - 1) / PHOTO_SIZE
    offset = [(CANVAS_SIZE - 1 - side * scale) / 2 for side in (image.height, image.width)]   # centre the photo
    kept, total = [], 0
    for path in sorted(paths, key=len, reverse=True):            # long outlines are drawn first
        points = _smooth_path(path) * scale + offset
        points = np.round(np.concatenate([points[:-1:4], points[-1:]]), 1)
        total += len(points)
        if total > MAX_PHOTO_POINTS:
            break
        kept.append([points[:, 1].tolist(), points[:, 0].tolist()])
    return kept


ARTISTS = {"simple": _simple_lines, "ai": _ai_lines}


# ---------------------------------------------------------------- Gemini AI

def ask_gemini(parts, config):
    """Ask Gemini. If a model is busy or slow, wait a moment and try the backup model too."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        print("Online AI is off: no GEMINI_API_KEY. Add it to .env (see .env.example), then restart the app.")
        raise NeedsAI("The online AI is off right now. Try a cat or a house!")
    tries = TEXT_MODELS + TEXT_MODELS[:1]
    deadline = time.monotonic() + AI_SECONDS
    for number, model in enumerate(tries):
        left = deadline - time.monotonic()
        if number and left < 5:
            break
        try:
            response = requests.post(GEMINI_URL.format(model), headers={"x-goog-api-key": key},
                                     json={"contents": [{"parts": parts}], "generationConfig": config},
                                     timeout=min(left, AI_SECONDS / 2))
        except requests.Timeout:
            print(f"Gemini model {model} was too slow.")
            problem = "The online AI is too slow right now. Try again soon."
        except requests.RequestException as error:
            print(f"Gemini model {model} was not reachable ({type(error).__name__}).")   # never print the key
            raise NeedsAI("No answer from the online AI. Check your internet.") from None
        else:
            if response.ok:
                try:
                    return response.json()["candidates"][0]["content"]["parts"]
                except (KeyError, IndexError, ValueError):
                    raise NeedsAI("The online AI sent no drawing. Try different words.") from None
            print(f"Gemini error {response.status_code} for model {model}.")
            if response.status_code not in TRY_NEXT:
                raise NeedsAI(f"The online AI is not working (error {response.status_code}). Try later.")
            problem = "The online AI is busy. Wait a minute and try again."
            if number + 1 < len(tries):
                time.sleep(1 + number)
    raise NeedsAI(problem)


DRAW_PROMPT = """You are a children's book artist. Draw "{prompt}" as a cute, simple, clean line doodle.

First plan: inside one SVG comment, list the 5 to 10 parts that make "{prompt}" easy to recognise,
and where each part goes on the page, so that they touch and have sensible sizes.
Then draw the parts as SVG with viewBox="0 0 256 256" (x goes right, y goes down).

Rules:
- Draw the whole thing, seen from its most recognisable side, centred and filling the page.
- Use 8 to 24 elements: <path>, <circle>, <ellipse> or <line>. One element is one pen line.
- Use smooth curves (C and Q) for natural shapes. Close body shapes with Z.
- Lines only: no fill, no text, no groups, no transform, no background.
- Parts must join: a leg starts on the body, a hat sits on the head.
- Big shapes first, then small details. Give living things a friendly face.


Example for "a penguin with a scarf":
<svg viewBox="0 0 256 256">
<!-- egg body centre 128,140; white belly inside it; scarf across the neck y 108; flippers on both sides; feet at the bottom y 232; eyes and beak above the scarf -->
<path d="M128 20 C80 20 62 70 60 130 C58 195 85 230 128 230 C171 230 198 195 196 130 C194 70 176 20 128 20 Z"/>
<path d="M90 128 C74 168 90 214 128 214 C166 214 182 168 166 128"/>
<path d="M70 98 C100 116 156 116 186 98 L190 118 C156 136 100 136 66 118 Z"/>
<path d="M150 127 C156 145 156 160 150 176 L170 174 C176 158 176 142 170 123"/>
<path d="M62 128 C40 146 32 170 38 190 C50 186 58 176 62 166"/>
<path d="M194 128 C216 146 224 170 218 190 C206 186 198 176 194 166"/>
<path d="M98 228 C78 230 74 244 92 244 L120 244 C124 236 118 230 112 229"/>
<path d="M158 228 C178 230 182 244 164 244 L136 244 C132 236 138 230 144 229"/>
<circle cx="108" cy="62" r="5"/>
<circle cx="148" cy="62" r="5"/>
<path d="M116 74 C122 70 134 70 140 74 C136 84 132 88 128 90 C124 88 120 84 116 74 Z"/>
</svg>

Now draw "{prompt}". Answer only with the SVG."""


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


NICKNAMES = {**dict.fromkeys(("kitty", "kitties", "kitten", "kittens"), "cat"),
             **dict.fromkeys(("puppy", "puppies", "doggy", "doggie", "doggies"), "dog")}


def find_category(prompt, nicknames={}):
    """The first of our 9 categories named in the prompt, as its number, or None. Only whole words count."""
    for word in re.findall(r"[a-z]+", prompt.lower()):
        word = nicknames.get(word, word)
        for number, category in enumerate(CATEGORIES):
            if word in (category, category + "s", category + "es", category[:-1] + "ies"):
                return number
    return None


def prompt_to_strokes(prompt):
    """The AI plans the parts, then writes them as SVG shapes. We turn the shapes into pen strokes."""
    parts = ask_gemini([{"text": DRAW_PROMPT.format(prompt=prompt)}],
                       {"temperature": 0.8, "thinkingConfig": {"thinkingLevel": THINKING}})
    strokes, total = [], 0
    for stroke in svg_to_strokes("".join(part.get("text", "") for part in parts), CANVAS_SIZE):
        total += len(stroke[0])
        if total > MAX_AI_POINTS:
            break
        strokes.append(stroke)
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


def _without_specks(ink, smallest=45):
    """Remove ink blobs with fewer than `smallest` pixels. Every blob spreads its largest number to all its pixels."""
    height, width = ink.shape
    blob = np.where(ink, np.arange(1, height * width + 1).reshape(height, width), 0)
    for _ in range(400):
        around = np.pad(blob, 1)
        grown = np.max([around[1 + a:height + 1 + a, 1 + b:width + 1 + b]
                        for a in (-1, 0, 1) for b in (-1, 0, 1)], axis=0) * ink
        if (grown == blob).all():
            break
        blob = grown
    return ink & (np.bincount(blob.ravel())[blob] >= smallest)


def _cartoon(image):
    """Flat areas of bright colour with thick ink lines. A picture filter, not an AI."""
    image = ImageOps.contain(image, (520, 520))
    size = image.width * 2, image.height * 2
    for _ in range(4):
        image = image.filter(ImageFilter.MedianFilter(5))
    pixels = _flatten(np.asarray(image, dtype=np.float32)).clip(0, 255)

    flat = ImageEnhance.Color(Image.fromarray(pixels.astype(np.uint8))).enhance(1.4)
    flat = ImageEnhance.Brightness(flat).enhance(1.1)
    flat = flat.quantize(16, method=Image.Quantize.MAXCOVERAGE, kmeans=3, dither=Image.Dither.NONE).convert("RGB")
    flat = flat.filter(ImageFilter.ModeFilter(9)).resize(size, Image.Resampling.BICUBIC)
    flat = flat.filter(ImageFilter.MedianFilter(5))

    grey = Image.fromarray(pixels.mean(axis=2).astype(np.uint8))     # ink where a spot is darker than around it
    near = np.asarray(grey.filter(ImageFilter.GaussianBlur(1.1)), np.float32)
    wide = np.asarray(grey.filter(ImageFilter.GaussianBlur(3.2)), np.float32)
    ink = Image.fromarray((_without_specks(wide - near > 3.5) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
    ink = ink.resize(size, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(1.6))
    ink = ink.point(lambda v: max(0, min(255, (v - 100) * 5)))       # smooth but sharp line edges
    return Image.composite(Image.new("RGB", size, (45, 35, 60)), flat, ink)


# These all run on this computer, for free. No photo is sent anywhere.
def _ask_network(image, size):
    try:
        return line_drawing(image, size)
    except (OSError, RuntimeError) as error:                 # weights file missing or damaged
        raise StudioError("The AI that draws lines is not available right now. The other choices still work.") from error


def _ai_sketch(image):
    """The only style made by a trained network (not ours, see line_ai.py). The other styles are fixed steps."""
    return _ask_network(image, 560).convert("RGB")


STYLES = {"ai sketch": _ai_sketch, "pencil": _pencil, "watercolour": _watercolour, "pop art": _pop_art, "crayon": _crayon,
          "pixel art": _pixel_art, "cartoon": _cartoon}


def restyle(image, style):
    if style not in STYLES:
        raise StudioError("Pick one of the art styles.")
    picture = STYLES[style](ImageOps.contain(image.convert("RGB"), (900, 900)))
    buffer = io.BytesIO()
    picture.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
