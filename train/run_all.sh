#!/usr/bin/env bash
# Train everything in order. Run from the project folder:  bash train/run_all.sh
set -e
PYTHON=${PYTHON:-python}
$PYTHON -m train.train_classifier --task half
$PYTHON -m train.train_classifier --task judge
$PYTHON -m train.train_lstm --name baseline
$PYTHON -m train.train_lstm --name exp2_resize --resize
$PYTHON -m train.train_lstm --name exp1_two_layers --layers 2
