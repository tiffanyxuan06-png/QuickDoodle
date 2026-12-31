"""Checks on the prepared data. They need `python -m data.prepare` to have run."""
import pytest

from src.config import CATEGORIES, MAX_POINTS, PROCESSED_DIR, SPLIT_SIZES
from src.dataset import Drawings

pytestmark = pytest.mark.skipif(not (PROCESSED_DIR / "train.npz").exists(), reason="data not prepared")


def test_no_drawing_is_in_two_splits():
    keys = [set(Drawings(name).key_ids.tolist()) for name in SPLIT_SIZES]
    assert not keys[0] & keys[1] and not keys[0] & keys[2] and not keys[1] & keys[2]


@pytest.mark.parametrize("split", SPLIT_SIZES)
def test_sizes_are_balanced(split):
    drawings = Drawings(split)
    for label in range(len(CATEGORIES)):
        assert (drawings.labels == label).sum() == SPLIT_SIZES[split]
    lengths = drawings.offsets[1:] - drawings.offsets[:-1]
    assert lengths.min() >= 2 and lengths.max() <= MAX_POINTS
