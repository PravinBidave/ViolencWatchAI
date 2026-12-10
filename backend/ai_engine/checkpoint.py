"""Checkpoint format. A checkpoint is only accepted if it rebuilds the network, loads strictly,
carries dataset + evaluation metadata, and passes a forward-pass self-test."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import torch

from .config import CHECKPOINT_FORMAT_VERSION, CLASS_NAMES, ModelConfig
from .model import CNNLSTM

REQUIRED_KEYS = {"format_version", "state_dict", "config", "class_names", "dataset", "metrics"}


class CheckpointError(RuntimeError):
    """The file is missing, unreadable, or not a valid ViolenceWatch CNN+LSTM checkpoint."""


def save_checkpoint(path: str | Path, model: CNNLSTM, *, dataset: dict, metrics: dict, training: dict,
                    recommended_threshold: float | None) -> Path:
    if not dataset.get("name"):
        raise ValueError("dataset['name'] is required so the model's training data is documented")
    if "val" not in metrics:
        raise ValueError("metrics['val'] is required")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format_version": CHECKPOINT_FORMAT_VERSION,
        "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
        "config": model.config.to_dict(),
        "class_names": list(CLASS_NAMES),
        "dataset": dataset,
        "metrics": metrics,
        "training": training,
        "recommended_threshold": recommended_threshold,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    torch.save(payload, tmp)
    os.replace(tmp, path)  # atomic: a reader never sees a half-written checkpoint
    return path


def load_checkpoint(path: str | Path, device: str = "cpu") -> tuple[CNNLSTM, ModelConfig, dict]:
    path = Path(path)
    if not path.is_file():
        raise CheckpointError(f"No checkpoint file at {path}")
    try:
        # weights_only=True: never unpickle arbitrary objects from an uploaded file
        payload = torch.load(path, map_location=device, weights_only=True)
    except Exception as exc:
        raise CheckpointError(f"Could not read checkpoint: {exc}") from exc
    if not isinstance(payload, dict):
        raise CheckpointError("Checkpoint is not a ViolenceWatch checkpoint (expected a dict)")
    missing = REQUIRED_KEYS - payload.keys()
    if missing:
        raise CheckpointError(
            f"Checkpoint is missing {sorted(missing)}. Train with `python -m ai_engine.train` or wrap external "
            "weights with `python -m ai_engine.package_checkpoint`.")
    if payload["format_version"] != CHECKPOINT_FORMAT_VERSION:
        raise CheckpointError(f"Unsupported checkpoint format version {payload['format_version']}")
    if list(payload["class_names"]) != list(CLASS_NAMES):
        raise CheckpointError(f"Class order must be {list(CLASS_NAMES)}; got {payload['class_names']}")
    if not (payload.get("dataset") or {}).get("name"):
        raise CheckpointError("Checkpoint does not document its training dataset")
    if "val" not in (payload.get("metrics") or {}):
        raise CheckpointError("Checkpoint has no validation metrics")
    try:
        config = ModelConfig.from_dict(payload["config"])
        config.validate()
    except (TypeError, ValueError) as exc:
        raise CheckpointError(f"Invalid model config: {exc}") from exc

    model = CNNLSTM(config, pretrained_backbone=False)
    try:
        model.load_state_dict(payload["state_dict"], strict=True)
    except RuntimeError as exc:
        raise CheckpointError(f"Weights do not match the configured architecture: {exc}") from exc
    model.to(device).eval()

    with torch.inference_mode():  # self-test: correct output shape and finite values
        probe = torch.zeros(1, config.sequence_length, 3, config.frame_size, config.frame_size, device=device)
        out = model(probe)
    if tuple(out.shape) != (1, config.num_classes) or not torch.isfinite(out).all():
        raise CheckpointError("Model self-test failed (unexpected output)")

    meta = {key: payload.get(key) for key in ("dataset", "metrics", "training", "recommended_threshold", "trained_at")}
    return model, config, meta
