import json

import numpy as np
import pytest

from src.config import MAX_POINTS, PEN_DOWN, PEN_UP, RAW_DIR
from src.preprocess import (break_line, count_points, cut_half, line_length, rdp, resample,
                            sequence_to_strokes, simplify_strokes, strokes_to_sequence)

DRAWING = [[[10, 60, 110], [10, 40, 10]], [[60, 60], [60, 100]]]


def test_sequence_round_trip():
    back = sequence_to_strokes(strokes_to_sequence(DRAWING), start=(10, 10))
    assert back == [[[10, 60, 110], [10, 40, 10]], [[60, 60], [60, 100]]]


def test_resample_is_evenly_spaced():
    points = resample([[0, 0], [30, 40]])
    assert np.allclose(np.hypot(*np.diff(points, axis=0).T), 1.0)


def test_rdp_removes_points_on_a_straight_line():
    line = [[i, 2 * i] for i in range(50)]
    assert len(rdp(line)) == 2


def test_rdp_keeps_a_corner():
    corner = resample([[0, 0], [50, 0], [50, 50]])
    assert rdp(corner).tolist() == [[0, 0], [50, 0], [50, 50]]


def test_dense_mouse_input_becomes_quickdraw_style():
    t = np.linspace(0, 2 * np.pi, 800)
    circle = [[(128 + 80 * np.cos(t)).tolist(), (128 + 80 * np.sin(t)).tolist()]]
    assert 8 <= count_points(simplify_strokes(circle)) <= 30


def test_dot_survives():
    assert simplify_strokes([[[5, 5, 5], [7, 7, 7]]]) == [[[5], [7]]]


@pytest.mark.parametrize("fraction", [0.4, 0.5, 0.7])
def test_cut_half_keeps_the_right_length(fraction):
    kept = cut_half(DRAWING, fraction)
    assert line_length(kept) == pytest.approx(fraction * line_length(DRAWING))


def test_break_line_keeps_the_shape():
    sequence = strokes_to_sequence(DRAWING)
    broken = break_line(sequence, np.random.default_rng(0))
    assert len(broken) == len(sequence) + 1
    assert (broken[:, 2] == PEN_UP).sum() == (sequence[:, 2] == PEN_UP).sum() + 1
    assert np.allclose(broken[:, :2].sum(0), sequence[:, :2].sum(0))
    assert set(broken[:, 2]) <= {PEN_DOWN, PEN_UP}


@pytest.mark.skipif(not (RAW_DIR / "cat.ndjson").exists(), reason="raw data not downloaded")
def test_google_files_are_already_simplified():
    """Our canvas processing should hardly change drawings that Google simplified."""
    with open(RAW_DIR / "cat.ndjson", encoding="utf-8") as file:
        drawings = [json.loads(next(file))["drawing"] for _ in range(200)]
    before = sum(count_points(d) for d in drawings)
    after = sum(count_points(simplify_strokes(d)) for d in drawings)
    assert abs(after - before) / before < 0.05
    assert all(count_points(d) < 3 * MAX_POINTS for d in drawings)
