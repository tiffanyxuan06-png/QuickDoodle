"""The generative model: an LSTM that draws one point at a time.

It follows the decoder of Sketch-RNN (Ha and Eck, 2017), with the category as
an extra input. At every step it predicts
* where the next point goes, as a mixture of 20 Gaussians (MDN), and
* the pen state: keep drawing, lift the pen, or finished.
"""
import math

import torch
from torch import nn
from torch.nn import functional as F

from .config import CATEGORIES, PEN_END


class DoodleLSTM(nn.Module):
    def __init__(self, layers=1, hidden=512, mixtures=20, embedding=32,
                 classes=len(CATEGORIES)):
        super().__init__()
        self.settings = dict(layers=layers, hidden=hidden, mixtures=mixtures,
                             embedding=embedding, classes=classes)
        self.mixtures = mixtures
        self.category = nn.Embedding(classes, embedding)
        self.lstm = nn.LSTM(2 + 3 + embedding, hidden, num_layers=layers, batch_first=True)
        # per Gaussian: weight, mean x, mean y, log-spread x, log-spread y; plus 3 pen states
        self.output = nn.Linear(hidden, mixtures * 5 + 3)

    def forward(self, points, labels, memory=None):
        """points: (batch, steps, 3) with scaled dx, dy and the pen state."""
        pen = F.one_hot(points[..., 2].long(), 3).float()
        category = self.category(labels)[:, None].expand(-1, points.shape[1], -1)
        features, memory = self.lstm(torch.cat([points[..., :2], pen, category], dim=-1), memory)
        output = self.output(features)
        gaussians = output[..., :-3].reshape(*output.shape[:-1], 5, self.mixtures)
        weight, mean_x, mean_y, spread_x, spread_y = gaussians.unbind(dim=-2)
        # keep the spreads in a safe range
        spread_x, spread_y = spread_x.clamp(-5, 3), spread_y.clamp(-5, 3)
        return (weight, mean_x, mean_y, spread_x, spread_y, output[..., -3:]), memory


def sequence_loss(prediction, targets, mask):
    """Average loss per real point.

    = negative log-likelihood of the next position (MDN)
    + cross-entropy of the pen state.
    Padding is ignored. The 'finished' row has no position, so it only counts
    in the pen loss.
    """
    weight, mean_x, mean_y, spread_x, spread_y, pen = prediction
    x, y = targets[..., :1], targets[..., 1:2]
    log_gaussian = (-0.5 * ((x - mean_x) / spread_x.exp()) ** 2
                    - 0.5 * ((y - mean_y) / spread_y.exp()) ** 2
                    - spread_x - spread_y - math.log(2 * math.pi))
    position_nll = -torch.logsumexp(F.log_softmax(weight, dim=-1) + log_gaussian, dim=-1)

    state = targets[..., 2].long()
    pen_loss = F.cross_entropy(pen.transpose(1, 2), state, reduction="none")
    has_position = mask & (state != PEN_END)
    points = mask.sum()
    return (position_nll * has_position).sum() / points + (pen_loss * mask).sum() / points


def save_lstm(model, path, **extra):
    torch.save({"settings": model.settings, "weights": model.state_dict(), **extra}, path)


def load_lstm(path):
    saved = torch.load(path, map_location="cpu", weights_only=True)
    model = DoodleLSTM(**saved["settings"])
    model.load_state_dict(saved["weights"])
    return model.eval(), saved
