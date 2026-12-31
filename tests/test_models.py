import numpy as np
import torch

from src.classifier import DoodleCNN
from src.dataset import make_batch
from src.lstm import DoodleLSTM, sequence_loss
from src.preprocess import strokes_to_sequence
from src.render import render
from src.sample import MAX_NEW_POINTS, MIN_NEW_POINTS, complete, complete_many

HALF = [[[20, 90, 160], [100, 40, 100]]]
OTHER = [[[10, 10], [10, 90]], [[10, 80, 80, 10], [90, 90, 10, 10]]]


def small_model():
    torch.manual_seed(0)
    return DoodleLSTM(hidden=32, mixtures=4).eval()


def test_padding_does_not_change_the_loss():
    model = small_model()
    a, b = strokes_to_sequence(HALF), strokes_to_sequence(OTHER)

    def total(sequences, labels):
        inputs, targets, mask, labels = make_batch(sequences, labels, 30.0)
        return sequence_loss(model(inputs, labels)[0], targets, mask).item() * int(mask.sum())

    assert np.isclose(total([a], [1]) + total([b], [5]), total([a, b], [1, 5]), rtol=1e-4)


def test_same_seed_same_drawing():
    model = small_model()
    assert complete(model, 30.0, HALF, 1, seed=7) == complete(model, 30.0, HALF, 1, seed=7)
    assert complete(model, 30.0, HALF, 1, seed=7) != complete(model, 30.0, HALF, 1, seed=8)


def test_completion_length_is_limited():
    for strokes in complete_many(small_model(), 30.0, [HALF, OTHER, HALF], [0, 5, 8]):
        assert MIN_NEW_POINTS - 1 <= sum(len(xs) for xs, _ in strokes) <= MAX_NEW_POINTS


def test_memory_matches_one_pass():
    """Feeding points one by one must give the same result as feeding them together."""
    model = small_model()
    points = torch.from_numpy(strokes_to_sequence(OTHER))[None]
    together, _ = model(points, torch.tensor([3]))
    memory = None
    for step in range(points.shape[1]):
        single, memory = model(points[:, step:step + 1], torch.tensor([3]), memory)
    for a, b in zip(together, single):
        assert torch.allclose(a[:, -1], b[:, 0], atol=1e-5)


def test_render_ignores_position_and_size():
    moved = [[[x * 0.5 + 30 for x in xs], [y * 0.5 + 70 for y in ys]] for xs, ys in HALF]
    assert np.abs(render(HALF).astype(int) - render(moved).astype(int)).max() <= 3


def test_classifier_output_shape():
    assert DoodleCNN()(torch.zeros(2, 1, 64, 64)).shape == (2, 9)
