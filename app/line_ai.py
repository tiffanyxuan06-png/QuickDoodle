""""AI lines" and "AI sketch" in Photo to doodle: a free ready-made network that draws a photo with pen lines.

Network and weights: "Informative Drawings" (Chan, Durand and Isola, CVPR 2022), MIT licence,
https://github.com/carolineec/informative-drawings. We did NOT train this network.
"""
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn

WEIGHTS = Path(__file__).resolve().parents[1] / "weights" / "line_drawing.pt"


def conv(inputs, outputs, size, stride=1):
    return [nn.Conv2d(inputs, outputs, size, stride, 1 if stride == 2 else 0), nn.InstanceNorm2d(outputs), nn.ReLU()]


class Residual(nn.Module):
    """Two convolutions, with the input added back at the end."""

    def __init__(self, size):
        super().__init__()
        self.conv_block = nn.Sequential(nn.ReflectionPad2d(1), *conv(size, size, 3), nn.ReflectionPad2d(1),
                                        *conv(size, size, 3)[:2])

    def forward(self, x):
        return x + self.conv_block(x)


class LineDrawing(nn.Module):
    """Photo in, line drawing out: shrink twice, 3 residual blocks, grow back twice."""

    def __init__(self, blocks=3):
        super().__init__()

        def grow(inputs, outputs):
            return [nn.ConvTranspose2d(inputs, outputs, 3, 2, 1, output_padding=1), nn.InstanceNorm2d(outputs), nn.ReLU()]

        self.model0 = nn.Sequential(nn.ReflectionPad2d(3), *conv(3, 64, 7))
        self.model1 = nn.Sequential(*conv(64, 128, 3, 2), *conv(128, 256, 3, 2))
        self.model2 = nn.Sequential(*[Residual(256) for _ in range(blocks)])
        self.model3 = nn.Sequential(*grow(256, 128), *grow(128, 64))
        self.model4 = nn.Sequential(nn.ReflectionPad2d(3), nn.Conv2d(64, 1, 7), nn.Sigmoid())

    def forward(self, x):
        return self.model4(self.model3(self.model2(self.model1(self.model0(x)))))


@lru_cache(maxsize=1)
def load_network():
    """Read the weights once, the first time they are needed."""
    network = LineDrawing()
    network.load_state_dict(torch.load(WEIGHTS, map_location="cpu", weights_only=True))
    return network.eval()


def line_drawing(image, size):
    """Return the photo as a black and white pen sketch. Everything runs on this computer."""
    small = ImageOps.contain(image, (size, size))
    small = small.resize([max(16, side // 4 * 4) for side in small.size])        # the network halves the size twice
    photo = torch.from_numpy(np.asarray(small, dtype=np.float32) / 255).permute(2, 0, 1)[None]
    with torch.inference_mode():
        drawing = load_network()(photo)[0, 0].numpy()
    return Image.fromarray((drawing * 255).astype(np.uint8)).resize(image.size, Image.Resampling.BICUBIC)
