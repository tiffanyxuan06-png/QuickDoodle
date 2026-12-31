"""Finish half doodles with the trained LSTM."""
import numpy as np
import torch
from torch.nn import functional as F

from .config import PEN_END, PEN_UP
from .preprocess import sequence_to_strokes, strokes_to_sequence

TEMPERATURE = 0.35           # low = safe and repetitive, high = wild and messy
MAX_NEW_POINTS = 100
MIN_NEW_POINTS = 4           # the model may not stop before adding something


def pick(scores, generator):
    """Choose one option per row, with probability softmax(scores)."""
    return torch.multinomial(F.softmax(scores, dim=-1), 1, generator=generator).squeeze(1)


@torch.no_grad()
def complete_many(model, scale, drawings, labels, seed=42, temperature=TEMPERATURE):
    """Finish several drawings at once and return only the new strokes.

    1. The user's points are fed in one by one, so the LSTM memory "sees" them.
    2. After the last user point, the model's own points are fed back in,
       until it predicts 'finished' or reaches the maximum.
    """
    generator = torch.Generator().manual_seed(seed)
    given = [strokes_to_sequence(strokes) for strokes in drawings]
    given = [np.concatenate([s[:, :2] / scale, s[:, 2:]], axis=1) for s in given]
    lengths = torch.tensor([len(s) for s in given])
    steps = int(lengths.max()) + MAX_NEW_POINTS
    rows = torch.zeros(len(given), int(lengths.max()), 3)
    for i, sequence in enumerate(given):
        rows[i, :len(sequence)] = torch.from_numpy(sequence)
    labels = torch.as_tensor(labels)

    created = [[] for _ in given]
    finished = torch.zeros(len(given), dtype=torch.bool)
    current, memory = rows[:, 0], None
    everyone = torch.arange(len(given))
    for step in range(1, steps + 1):
        prediction, memory = model(current[:, None], labels, memory)
        weight, mean_x, mean_y, spread_x, spread_y, pen = (part[:, 0] for part in prediction)
        new_points = step - lengths                    # how many the model has added so far
        pen = pen / temperature
        pen[new_points < MIN_NEW_POINTS, PEN_END] = -1e9

        chosen = pick(weight / temperature, generator)
        noise = torch.randn(len(given), 2, generator=generator) * temperature ** 0.5
        x = mean_x[everyone, chosen] + spread_x[everyone, chosen].exp() * noise[:, 0]
        y = mean_y[everyone, chosen] + spread_y[everyone, chosen].exp() * noise[:, 1]
        state = pick(pen, generator)
        current = torch.stack([x, y, state.float()], dim=1)

        still_given = step < lengths
        if still_given.any():
            current[still_given] = rows[still_given, step]
        finished |= ~still_given & ((state == PEN_END) | (new_points >= MAX_NEW_POINTS))
        for i in torch.flatten(torch.nonzero(~still_given & ~finished)).tolist():
            created[i].append(current[i].tolist())
        if finished.all():
            break

    result = []
    for strokes, points in zip(drawings, created):
        if points:
            points = np.array(points)
            points[:, :2] *= scale
            points[-1, 2] = PEN_UP
        last = (strokes[-1][0][-1], strokes[-1][1][-1])  # continue from the user's last point
        result.append(sequence_to_strokes(points, start=last))
    return result


def complete(model, scale, strokes, category, seed=42, temperature=TEMPERATURE):
    """Finish one drawing as the given category number."""
    return complete_many(model, scale, [strokes], [category], seed, temperature)[0]
