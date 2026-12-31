"""Clean the raw drawings and split them into train, validation and test sets.

Run:  python -m data.prepare

Order matters:
1. keep recognised drawings with a sensible number of points,
2. randomly pick 10,000 per category,
3. split by drawing (key_id) BEFORE any half doodle is made, so that parts of
   the same drawing can never appear in two sets.
"""
import json

import numpy as np

from src.config import (CATEGORIES, PROCESSED_DIR, RAW_DIR, SEED, SPLIT_SIZES)
from src.preprocess import is_short_enough, strokes_to_sequence


def load_category(category):
    """Return the usable drawings and a count of what was removed."""
    drawings, seen = [], set()
    counts = {"downloaded": 0, "not_recognised": 0, "duplicate": 0, "bad_length": 0}
    with open(RAW_DIR / f"{category}.ndjson", encoding="utf-8") as file:
        for line in file:
            record = json.loads(line)
            counts["downloaded"] += 1
            if not record["recognized"]:
                counts["not_recognised"] += 1
            elif record["key_id"] in seen:
                counts["duplicate"] += 1
            elif not is_short_enough(record["drawing"]):
                counts["bad_length"] += 1
            else:
                seen.add(record["key_id"])
                drawings.append((int(record["key_id"]), record["drawing"]))
    counts["usable"] = len(drawings)
    return drawings, counts


def save_split(name, items):
    """Store all sequences in one long array, plus where each one starts."""
    sequences = [strokes_to_sequence(drawing) for _, _, drawing in items]
    offsets = np.concatenate([[0], np.cumsum([len(s) for s in sequences])])
    np.savez_compressed(
        PROCESSED_DIR / f"{name}.npz",
        points=np.concatenate(sequences).astype(np.int16),
        offsets=offsets.astype(np.int64),
        labels=np.array([label for label, _, _ in items], dtype=np.int64),
        key_ids=np.array([key for _, key, _ in items], dtype=np.uint64),
    )
    return sequences


def main():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    splits = {name: [] for name in SPLIT_SIZES}
    summary = {}

    for label, category in enumerate(CATEGORIES):
        drawings, counts = load_category(category)
        needed = sum(SPLIT_SIZES.values())
        if len(drawings) < needed:
            raise ValueError(f"{category}: only {len(drawings)} usable drawings, need {needed}")
        picked = rng.permutation(len(drawings))[:needed]
        start = 0
        for name, size in SPLIT_SIZES.items():
            for i in picked[start:start + size]:
                splits[name].append((label, *drawings[i]))
            start += size
        summary[category] = counts
        print(f"{category:10s} {counts}")

    train = save_split("train", splits["train"])
    save_split("val", splits["val"])
    save_split("test", splits["test"])

    # The scale comes from the training set only, so no information leaks in.
    offsets = np.concatenate([s[1:, :2] for s in train])
    summary["scale"] = float(offsets.std())
    (PROCESSED_DIR / "summary.json").write_text(json.dumps(summary, indent=2))

    keys = {name: {key for _, key, _ in items} for name, items in splits.items()}
    assert not (keys["train"] & keys["val"] or keys["train"] & keys["test"] or keys["val"] & keys["test"])
    print({name: len(items) for name, items in splits.items()}, "scale", round(summary["scale"], 2))


if __name__ == "__main__":
    main()
