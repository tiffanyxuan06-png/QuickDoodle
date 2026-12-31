"""A small CNN. The same design is trained twice:

* half-doodle classifier - used in the app to pick the 3 most likely categories
* judge - trained on complete doodles, used only to score generated drawings
"""
import torch
from torch import nn

from .config import CATEGORIES


def conv_block(channels_in, channels_out):
    return nn.Sequential(
        nn.Conv2d(channels_in, channels_out, kernel_size=3, padding=1, bias=False),
        nn.BatchNorm2d(channels_out),
        nn.ReLU(),
        nn.MaxPool2d(2),
    )


class DoodleCNN(nn.Module):
    def __init__(self, classes=len(CATEGORIES)):
        super().__init__()
        self.features = nn.Sequential(          # 64x64 -> 32 -> 16 -> 8
            conv_block(1, 16),
            conv_block(16, 32),
            conv_block(32, 64),
        )
        self.classify = nn.Sequential(
            nn.Flatten(),
            nn.Linear(64 * 8 * 8, 128),
            nn.ReLU(),
            nn.Dropout(0.4),
            nn.Linear(128, classes),
        )

    def forward(self, images):
        """Return one raw score per category (softmax is applied later)."""
        return self.classify(self.features(images))


def load_classifier(path):
    model = DoodleCNN()
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return model.eval()
