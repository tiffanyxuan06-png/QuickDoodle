"""Train the generative LSTM.

Baseline:      python -m train.train_lstm --name baseline
Experiment 1:  python -m train.train_lstm --name exp1_two_layers --layers 2
Experiment 2:  python -m train.train_lstm --name exp2_resize --resize
Quick check:   python -m train.train_lstm --name check --overfit 200 --epochs 150

A checkpoint is saved after every epoch. Run the same command again to continue.
"""
import argparse
import csv
import json
import time

import numpy as np
import torch

from src.config import RESULTS_DIR, SEED, WEIGHTS_DIR
from src.dataset import Drawings, load_scale, sequence_batches
from src.lstm import DoodleLSTM, save_lstm, sequence_loss

RESIZE_RANGE = (0.75, 1.15)


@torch.no_grad()
def evaluate_loss(model, drawings, scale, device, size=1.0, batch_size=256, indices=None):
    """Average loss per point on a whole set, without any randomness."""
    model.eval()
    total, points = 0.0, 0
    for inputs, targets, mask, labels in sequence_batches(
            drawings, batch_size, scale, fixed_resize=size, indices=indices):
        prediction, _ = model(inputs.to(device), labels.to(device))
        count = int(mask.sum())
        total += sequence_loss(prediction, targets.to(device), mask.to(device)).item() * count
        points += count
    return total / points


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    parser.add_argument("--layers", type=int, default=1)
    parser.add_argument("--resize", action="store_true", help="randomly resize drawings, 0.75-1.15x")
    parser.add_argument("--hidden", type=int, default=512)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--patience", type=int, default=3, help="stop after this many epochs without improvement")
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--lr-decay", type=float, default=0.85, help="learning rate multiplier per epoch")
    parser.add_argument("--overfit", type=int, default=0, help="use only this many drawings (sanity check)")
    args = parser.parse_args()

    torch.manual_seed(SEED)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    scale = load_scale()
    train, val = Drawings("train"), Drawings("val")
    subset = None
    if args.overfit:
        subset = np.random.default_rng(SEED).choice(len(train), args.overfit, replace=False)
        args.lr_decay, args.patience = 1.0, args.epochs

    model = DoodleLSTM(layers=args.layers, hidden=args.hidden).to(device)
    optimiser = torch.optim.Adam(model.parameters(), lr=args.lr)
    schedule = torch.optim.lr_scheduler.ExponentialLR(optimiser, args.lr_decay)
    folder = RESULTS_DIR / args.name
    folder.mkdir(parents=True, exist_ok=True)
    WEIGHTS_DIR.mkdir(exist_ok=True)
    checkpoint = folder / "checkpoint.pt"
    history, best, waited = [], float("inf"), 0

    if checkpoint.exists():
        saved = torch.load(checkpoint, map_location=device, weights_only=False)
        model.load_state_dict(saved["model"])
        optimiser.load_state_dict(saved["optimiser"])
        schedule.load_state_dict(saved["schedule"])
        history, best, waited = saved["history"], saved["best"], saved["waited"]
        print(f"continuing after epoch {len(history)}")

    print(f"{args.name}: {sum(p.numel() for p in model.parameters()):,} parameters on {device}", flush=True)
    while len(history) < args.epochs and waited < args.patience:
        epoch, started = len(history) + 1, time.time()
        # The random numbers depend only on the seed and epoch, so every
        # experiment sees the drawings in the same order.
        rng = np.random.default_rng((SEED, epoch))
        model.train()
        total, points = 0.0, 0
        for inputs, targets, mask, labels in sequence_batches(
                train, args.batch_size, scale, rng=rng,
                resize=RESIZE_RANGE if args.resize else None, indices=subset):
            prediction, _ = model(inputs.to(device), labels.to(device))
            loss = sequence_loss(prediction, targets.to(device), mask.to(device))
            optimiser.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimiser.step()
            count = int(mask.sum())
            total += loss.item() * count
            points += count
        val_loss = evaluate_loss(model, train if args.overfit else val, scale, device, indices=subset)
        history.append(dict(epoch=epoch, train_loss=total / points, val_loss=val_loss,
                            lr=optimiser.param_groups[0]["lr"], seconds=round(time.time() - started)))
        schedule.step()
        if val_loss < best:
            best, waited = val_loss, 0
            if not args.overfit:
                save_lstm(model, WEIGHTS_DIR / f"{args.name}.pt", scale=scale, epoch=epoch)
        else:
            waited += 1
        torch.save(dict(model=model.state_dict(), optimiser=optimiser.state_dict(),
                        schedule=schedule.state_dict(), history=history, best=best, waited=waited), checkpoint)
        print("epoch {epoch:2d}  train {train_loss:.4f}  val {val_loss:.4f}  {seconds}s".format(**history[-1]), flush=True)

    with open(folder / "history.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, history[0].keys())
        writer.writeheader()
        writer.writerows(history)
    (folder / "settings.json").write_text(json.dumps(
        vars(args) | dict(best_val_loss=best, parameters=sum(p.numel() for p in model.parameters()),
                          device=device), indent=2))


if __name__ == "__main__":
    main()
