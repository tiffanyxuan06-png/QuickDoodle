"""Train a CNN on pictures of doodles.

Half-doodle classifier (used in the app):  python -m train.train_classifier --task half
Judge (only scores generated drawings):    python -m train.train_classifier --task judge
"""
import argparse
import csv
import json
import time

import numpy as np
import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader

from src.classifier import DoodleCNN
from src.config import CATEGORIES, RESULTS_DIR, SEED, WEIGHTS_DIR
from src.dataset import DoodleImages, Drawings


@torch.no_grad()
def predict(model, dataset, device="cpu", workers=2):
    """Return the probabilities and the true labels for a whole dataset."""
    model.eval()
    probabilities, labels = [], []
    for images, truth in DataLoader(dataset, batch_size=500, num_workers=workers):
        probabilities.append(F.softmax(model(images.to(device)), dim=1).cpu())
        labels.append(truth)
    return torch.cat(probabilities).numpy(), torch.cat(labels).numpy()


def top_k_accuracy(probabilities, labels, k):
    best = np.argsort(-probabilities, axis=1)[:, :k]
    return float((best == labels[:, None]).any(axis=1).mean())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--task", choices=["half", "judge"], required=True)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()

    torch.manual_seed(SEED)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    half = args.task == "half"
    train = DoodleImages(Drawings("train"), half=half, training=True)
    val = DoodleImages(Drawings("val"), half=half, training=False)
    model = DoodleCNN().to(device)
    optimiser = torch.optim.Adam(model.parameters(), lr=args.lr)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, args.epochs)
    folder = RESULTS_DIR / f"classifier_{args.task}"
    folder.mkdir(parents=True, exist_ok=True)
    WEIGHTS_DIR.mkdir(exist_ok=True)
    history, best, waited = [], 0.0, 0

    for epoch in range(1, args.epochs + 1):
        started = time.time()
        train.epoch = epoch                      # a new random cut every epoch
        model.train()
        total = correct = 0.0
        for images, labels in DataLoader(train, args.batch_size, shuffle=True, num_workers=args.workers):
            images, labels = images.to(device), labels.to(device)
            scores = model(images)
            loss = F.cross_entropy(scores, labels)
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
            total += loss.item() * len(labels)
            correct += (scores.argmax(1) == labels).sum().item()
        schedule.step()
        probabilities, labels = predict(model, val, device, args.workers)
        val_loss = float(-np.log(probabilities[np.arange(len(labels)), labels] + 1e-9).mean())
        top1 = top_k_accuracy(probabilities, labels, 1)
        history.append(dict(epoch=epoch, train_loss=total / len(train), train_top1=correct / len(train),
                            val_loss=val_loss, val_top1=top1, val_top3=top_k_accuracy(probabilities, labels, 3),
                            seconds=round(time.time() - started)))
        print({k: round(v, 4) for k, v in history[-1].items()}, flush=True)
        if top1 > best:
            best, waited = top1, 0
            torch.save(model.state_dict(), WEIGHTS_DIR / f"classifier_{args.task}.pt")
        else:
            waited += 1
            if waited == args.patience:
                break

    with open(folder / "history.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, history[0].keys())
        writer.writeheader()
        writer.writerows(history)
    (folder / "settings.json").write_text(json.dumps(vars(args) | dict(
        best_val_top1=best, categories=CATEGORIES, device=device,
        parameters=sum(p.numel() for p in model.parameters())), indent=2))


if __name__ == "__main__":
    main()
