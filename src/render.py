"""Draw strokes as a 64x64 black-and-white picture for the CNNs."""
import numpy as np
from PIL import Image, ImageDraw

from .config import IMAGE_SIZE


def render(strokes, size=IMAGE_SIZE, margin=4):
    """White lines on black, centred and scaled to fit the picture.

    Only the strokes we are given are used for centring and scaling. For a half
    doodle this means the size of the finished drawing is never revealed.
    """
    big = size * 2                                     # draw large, then shrink = smooth lines
    xs = np.concatenate([np.asarray(s[0], dtype=float) for s in strokes])
    ys = np.concatenate([np.asarray(s[1], dtype=float) for s in strokes])
    extent = max(np.ptp(xs), np.ptp(ys), 1.0)
    scale = (big - 4 * margin) / extent
    left = big / 2 - scale * (xs.min() + xs.max()) / 2
    top = big / 2 - scale * (ys.min() + ys.max()) / 2

    image = Image.new("L", (big, big))
    draw = ImageDraw.Draw(image)
    for stroke_x, stroke_y in strokes:
        points = [(left + scale * x, top + scale * y) for x, y in zip(stroke_x, stroke_y)]
        if len(points) == 1:
            x, y = points[0]
            draw.ellipse([x - 2, y - 2, x + 2, y + 2], fill=255)
        else:
            draw.line(points, fill=255, width=4, joint="curve")
    return np.array(image.resize((size, size), Image.Resampling.BOX))
