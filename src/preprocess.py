"""Stroke processing used by BOTH training and the web app.

A drawing is a list of strokes. A stroke is ``[[x0, x1, ...], [y0, y1, ...]]``
with coordinates from 0 to 255, exactly like the QuickDraw simplified files.
"""
import math

import numpy as np

from .config import (MAX_POINTS, PEN_DOWN, PEN_END, PEN_UP, RDP_EPSILON,
                     RESAMPLE_SPACING)


# ---------------------------------------------------------------- canvas input
def resample(points, spacing=RESAMPLE_SPACING):
    """Place points along a line at an equal distance from each other."""
    points = np.asarray(points, dtype=float)
    if len(points) < 2:
        return points
    steps = np.hypot(*np.diff(points, axis=0).T)
    distance = np.concatenate([[0.0], np.cumsum(steps)])
    keep = np.concatenate([[True], steps > 0])        # remove repeated points
    points, distance = points[keep], distance[keep]
    total = distance[-1]
    if total == 0:
        return points[:1]
    targets = np.append(np.arange(0, total, spacing), total)
    return np.stack([np.interp(targets, distance, points[:, 0]),
                     np.interp(targets, distance, points[:, 1])], axis=1)


def rdp(points, epsilon=RDP_EPSILON):
    """Ramer-Douglas-Peucker: drop points that barely change the line's shape."""
    points = np.asarray(points, dtype=float)
    if len(points) < 3:
        return points
    keep = np.zeros(len(points), dtype=bool)
    keep[0] = keep[-1] = True
    todo = [(0, len(points) - 1)]
    while todo:
        first, last = todo.pop()
        if last - first < 2:
            continue
        start, line = points[first], points[last] - points[first]
        offset = points[first + 1:last] - start
        length = np.hypot(*line)
        if length == 0:                                # closed shape
            gap = np.hypot(offset[:, 0], offset[:, 1])
        else:
            gap = np.abs(line[0] * offset[:, 1] - line[1] * offset[:, 0]) / length
        worst = int(gap.argmax())
        if gap[worst] > epsilon:
            middle = first + 1 + worst
            keep[middle] = True
            todo += [(first, middle), (middle, last)]
    return points[keep]


def simplify_strokes(strokes):
    """Turn raw canvas strokes into the same style as the QuickDraw files.

    The canvas already sends 0-255 coordinates. We resample at 1-pixel spacing
    and then apply RDP. We never stretch the drawing, because the size of the
    finished drawing is unknown.
    """
    result = []
    for xs, ys in strokes:
        points = rdp(resample(np.stack([xs, ys], axis=1)))
        points = np.round(points).astype(int)
        result.append([points[:, 0].tolist(), points[:, 1].tolist()])
    return result


# ------------------------------------------------------------------- sequences
def strokes_to_sequence(strokes):
    """Strokes -> array of (dx, dy, state). The first point is (0, 0)."""
    rows, previous = [], None
    for xs, ys in strokes:
        for i, (x, y) in enumerate(zip(xs, ys)):
            if previous is None:
                previous = (x, y)
            state = PEN_UP if i == len(xs) - 1 else PEN_DOWN
            rows.append((x - previous[0], y - previous[1], state))
            previous = (x, y)
    return np.array(rows, dtype=np.float32).reshape(-1, 3)


def sequence_to_strokes(sequence, start=(0.0, 0.0)):
    """Array of (dx, dy, state) -> strokes. The opposite of the function above."""
    strokes, xs, ys = [], [], []
    x, y = start
    for dx, dy, state in sequence:
        if state == PEN_END:
            break
        x, y = x + float(dx), y + float(dy)
        xs.append(x)
        ys.append(y)
        if state == PEN_UP:
            strokes.append([xs, ys])
            xs, ys = [], []
    if xs:
        strokes.append([xs, ys])
    return strokes


def break_line(sequence, rng):
    """Lift the pen once in the middle of a random line.

    App users often stop halfway through a line. Training on broken lines
    teaches the model to continue from that point.
    """
    middle = np.flatnonzero(sequence[:, 2] == PEN_DOWN)
    if len(middle) == 0:
        return sequence
    i = int(rng.choice(middle))
    before, after = sequence[:i + 1].copy(), sequence[i + 1:]
    before[-1, 2] = PEN_UP
    restart = np.array([[0, 0, PEN_DOWN]], dtype=sequence.dtype)
    return np.concatenate([before, restart, after])


# --------------------------------------------------------------------- halving
def line_length(strokes):
    return sum(math.dist((xs[i], ys[i]), (xs[i + 1], ys[i + 1]))
               for xs, ys in strokes for i in range(len(xs) - 1))


def cut_half(strokes, fraction):
    """Keep the first part of a drawing, measured by total line length."""
    remaining = line_length(strokes) * fraction
    kept = []
    for xs, ys in strokes:
        if remaining <= 0 and kept:
            break
        new_x, new_y = [xs[0]], [ys[0]]
        for i in range(len(xs) - 1):
            a, b = (xs[i], ys[i]), (xs[i + 1], ys[i + 1])
            step = math.dist(a, b)
            if step >= remaining:                      # stop inside this line
                share = remaining / step if step else 0
                new_x.append(a[0] + (b[0] - a[0]) * share)
                new_y.append(a[1] + (b[1] - a[1]) * share)
                remaining = 0
                break
            new_x.append(b[0])
            new_y.append(b[1])
            remaining -= step
        kept.append([new_x, new_y])
    return kept


def count_points(strokes):
    return sum(len(xs) for xs, _ in strokes)


def is_short_enough(strokes):
    return 2 <= count_points(strokes) <= MAX_POINTS
