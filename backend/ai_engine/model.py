"""CNN + LSTM violence classifier.

Input : clips shaped (batch, time, 3, H, W), ImageNet-normalised RGB.
Flow  : a 2D CNN backbone embeds every frame (spatial features) -> an LSTM reads the
        per-frame embeddings in order (temporal dynamics) -> a linear head on the last
        hidden state produces logits for (Non-Violence, Violence).
"""
from __future__ import annotations

import torch
from torch import nn
from torchvision import models

from .config import ModelConfig


def build_backbone(name: str, pretrained: bool) -> tuple[nn.Module, int]:
    """Return (frame encoder, embedding size). Classifier heads are stripped."""
    if name == "mobilenet_v3_small":
        weights = models.MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None
        net = models.mobilenet_v3_small(weights=weights)
        return nn.Sequential(net.features, net.avgpool, nn.Flatten()), 576
    if name == "resnet18":
        weights = models.ResNet18_Weights.IMAGENET1K_V1 if pretrained else None
        net = models.resnet18(weights=weights)
        return nn.Sequential(*list(net.children())[:-1], nn.Flatten()), 512
    raise ValueError(f"Unsupported backbone '{name}'")


class CNNLSTM(nn.Module):
    def __init__(self, config: ModelConfig, pretrained_backbone: bool = False) -> None:
        super().__init__()
        config.validate()
        self.config = config
        self.cnn, feature_dim = build_backbone(config.backbone, pretrained_backbone)
        self.lstm = nn.LSTM(
            input_size=feature_dim,
            hidden_size=config.hidden_size,
            num_layers=config.lstm_layers,
            batch_first=True,
            bidirectional=config.bidirectional,
            dropout=config.dropout if config.lstm_layers > 1 else 0.0,
        )
        out_dim = config.hidden_size * (2 if config.bidirectional else 1)
        self.head = nn.Sequential(nn.Dropout(config.dropout), nn.Linear(out_dim, config.num_classes))

    def set_backbone_trainable(self, trainable: bool) -> None:
        for param in self.cnn.parameters():
            param.requires_grad = trainable

    @property
    def backbone_trainable(self) -> bool:
        return any(p.requires_grad for p in self.cnn.parameters())

    def forward(self, clips: torch.Tensor) -> torch.Tensor:
        if clips.dim() != 5:
            raise ValueError(f"Expected (batch, time, channels, height, width); got {tuple(clips.shape)}")
        batch, steps, channels, height, width = clips.shape
        frame_features = self.cnn(clips.reshape(batch * steps, channels, height, width))
        sequence, _ = self.lstm(frame_features.reshape(batch, steps, -1))
        return self.head(sequence[:, -1])
