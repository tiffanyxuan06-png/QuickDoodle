"""Settings shared by every part of the project."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
WEIGHTS_DIR = ROOT / "weights"
RESULTS_DIR = ROOT / "results"

# The position in this list is the category number used by every model.
CATEGORIES = ["apple", "cat", "dog", "fish", "flower", "house", "butterfly", "car", "tree"]

SEED = 42

# Dataset size (per category)
CANDIDATES = 20_000          # drawings downloaded, before cleaning
SPLIT_SIZES = {"train": 8_000, "val": 1_000, "test": 1_000}
MAX_POINTS = 100             # longer drawings are removed

# Pen states used in every (dx, dy, state) sequence
PEN_DOWN = 0                 # keep drawing the same stroke
PEN_UP = 1                   # this point ends the stroke
PEN_END = 2                  # the whole drawing is finished

# Same simplification that Google applied to the QuickDraw "simplified" files
CANVAS_SIZE = 256
RESAMPLE_SPACING = 1.0
RDP_EPSILON = 2.0

# How much of a drawing is kept when we make a "half" doodle
CUT_RANGE = (0.40, 0.70)

IMAGE_SIZE = 64              # input size of the CNN classifiers
