from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from pathlib import Path

CLASS_NAMES: tuple[str, str] = ("Non-Violence", "Violence")
VIOLENCE_INDEX = 1
SUPPORTED_BACKBONES = ("mobilenet_v3_small", "resnet18")
CHECKPOINT_FORMAT_VERSION = 1

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_CHECKPOINT_PATH = PACKAGE_DIR / "checkpoints" / "violence_cnn_lstm.pt"


@dataclass
class ModelConfig:
    """Architecture hyper-parameters. Stored inside every checkpoint so inference rebuilds the exact network."""

    backbone: str = "mobilenet_v3_small"
    sequence_length: int = 16
    frame_size: int = 112
    hidden_size: int = 256
    lstm_layers: int = 1
    bidirectional: bool = False
    dropout: float = 0.3
    num_classes: int = 2

    def validate(self) -> None:
        if self.backbone not in SUPPORTED_BACKBONES:
            raise ValueError(f"Unsupported backbone '{self.backbone}'. Use one of {SUPPORTED_BACKBONES}.")
        if not 4 <= self.sequence_length <= 64:
            raise ValueError("sequence_length must be between 4 and 64 frames")
        if not 32 <= self.frame_size <= 320:
            raise ValueError("frame_size must be between 32 and 320 pixels")
        if not 32 <= self.hidden_size <= 2048:
            raise ValueError("hidden_size must be between 32 and 2048")
        if not 1 <= self.lstm_layers <= 4:
            raise ValueError("lstm_layers must be between 1 and 4")
        if not 0.0 <= self.dropout < 0.9:
            raise ValueError("dropout must be in [0, 0.9)")
        if self.num_classes != len(CLASS_NAMES):
            raise ValueError(f"num_classes must be {len(CLASS_NAMES)} (Non-Violence, Violence)")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ModelConfig":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})
