"""Loading the prepared data and turning it into batches."""
import json

import numpy as np
import torch

from .config import CUT_RANGE, PEN_END, PROCESSED_DIR, SEED
from .preprocess import break_line, cut_half, sequence_to_strokes
from .render import render


def load_scale():
    """The number that all dx and dy values are divided by (from the training set)."""
    return json.loads((PROCESSED_DIR / "summary.json").read_text())["scale"]


class Drawings:
    """All drawings of one split, stored as (dx, dy, state) sequences."""

    def __init__(self, split):
        with np.load(PROCESSED_DIR / f"{split}.npz") as data:
            self.points = data["points"]
            self.offsets = data["offsets"]
            self.labels = data["labels"]
            self.key_ids = data["key_ids"]

    def __len__(self):
        return len(self.labels)

    def sequence(self, i):
        return self.points[self.offsets[i]:self.offsets[i + 1]].astype(np.float32)

    def strokes(self, i):
        return sequence_to_strokes(self.sequence(i))


def make_batch(sequences, labels, scale):
    """Pad sequences to the same length and add the 'finished' row at the end.

    Returns inputs, targets, a mask (True = real point) and the labels.
    The target of each step is the next row.
    """
    longest = max(len(s) for s in sequences) + 1
    rows = np.zeros((len(sequences), longest, 3), dtype=np.float32)
    rows[:, :, 2] = PEN_END
    mask = np.zeros((len(sequences), longest - 1), dtype=bool)
    for i, sequence in enumerate(sequences):
        rows[i, :len(sequence)] = sequence
        mask[i, :len(sequence)] = True
    rows[:, :, :2] /= scale
    rows = torch.from_numpy(rows)
    return rows[:, :-1], rows[:, 1:], torch.from_numpy(mask), torch.as_tensor(labels)


def sequence_batches(drawings, batch_size, scale, rng=None, resize=None, fixed_resize=1.0,
                     indices=None):
    """Yield batches for the LSTM.

    With ``rng`` (training) the order is shuffled, half of the drawings get a
    broken line and, if ``resize`` is a (low, high) range, each drawing is
    randomly resized. Without ``rng`` (evaluation) nothing is random.
    """
    order = np.arange(len(drawings)) if indices is None else np.asarray(indices)
    if rng is not None:
        order = rng.permutation(order)
    lengths = np.diff(drawings.offsets)
    # Drawings of similar length go together, which avoids useless padding.
    chunk = batch_size * 50
    batches = []
    for start in range(0, len(order), chunk):
        part = order[start:start + chunk]
        part = part[np.argsort(lengths[part], kind="stable")]
        batches += [part[i:i + batch_size] for i in range(0, len(part), batch_size)]
    if rng is not None:
        rng.shuffle(batches)

    for batch in batches:
        sequences = []
        for i in batch:
            sequence = drawings.sequence(i)
            size = fixed_resize
            if rng is not None:
                if rng.random() < 0.5:
                    sequence = break_line(sequence, rng)
                if resize:
                    size = rng.uniform(*resize)
            sequence[:, :2] *= size
            sequences.append(sequence)
        yield make_batch(sequences, drawings.labels[batch], scale)


class DoodleImages(torch.utils.data.Dataset):
    """64x64 pictures for the CNNs: half doodles or complete doodles."""

    def __init__(self, drawings, half, training):
        self.drawings, self.half, self.training = drawings, half, training
        self.epoch = 0

    def __len__(self):
        return len(self.drawings)

    def __getitem__(self, i):
        strokes = self.drawings.strokes(i)
        if self.half:
            # Training: a new cut every epoch. Validation/test: always the same cut.
            epoch = self.epoch if self.training else 0
            rng = np.random.default_rng((SEED, epoch, i))
            strokes = cut_half(strokes, rng.uniform(*CUT_RANGE))
        image = torch.from_numpy(render(strokes)).float().unsqueeze(0) / 255
        return image, int(self.drawings.labels[i])
