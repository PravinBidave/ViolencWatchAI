"""Evaluation with scikit-learn metrics.

Usage (from /app/backend):
    python -m ai_engine.evaluate --checkpoint ai_engine/checkpoints/violence_cnn_lstm.pt \
        --manifest ai_engine/data/processed/manifest.json --split test --output report.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support, roc_auc_score
from torch.utils.data import DataLoader

from .config import VIOLENCE_INDEX


def compute_metrics(y_true, y_prob, threshold: float = 0.5) -> dict:
    """Binary metrics with Violence as the positive class. All values are plain python types."""
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob >= threshold).astype(int)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, average="binary", pos_label=1, zero_division=0)
    roc_auc = float(roc_auc_score(y_true, y_prob)) if len(set(y_true.tolist())) == 2 else None
    return {
        "threshold": float(threshold),
        "samples": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)) if len(y_true) else 0.0,
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "roc_auc": roc_auc,
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
    }


def best_threshold(y_true, y_prob, candidates=None) -> float:
    """Threshold in [0.5, 0.95] that maximises F1 on the given (validation) predictions."""
    candidates = np.round(np.arange(0.5, 0.96, 0.05), 2) if candidates is None else candidates
    scores = [(compute_metrics(y_true, y_prob, float(t))["f1"], float(t)) for t in candidates]
    return max(scores, key=lambda pair: (pair[0], -pair[1]))[1]


@torch.no_grad()
def predict_probabilities(model, loader: DataLoader, device: str) -> tuple[list[int], list[float]]:
    model.eval()
    labels: list[int] = []
    probs: list[float] = []
    for clips, targets in loader:
        logits = model(clips.to(device))
        probs.extend(torch.softmax(logits, dim=-1)[:, VIOLENCE_INDEX].cpu().tolist())
        labels.extend(int(t) for t in targets)
    return labels, probs


def evaluate_checkpoint(checkpoint: str | Path, manifest: str | Path, split: str = "test", *,
                        batch_size: int = 4, threshold: float | None = None, device: str = "cpu") -> dict:
    from .checkpoint import load_checkpoint
    from .dataset import ClipDataset, load_manifest

    model, config, meta = load_checkpoint(checkpoint, device)
    manifest_data = load_manifest(manifest)
    if (manifest_data["sequence_length"], manifest_data["frame_size"]) != (config.sequence_length, config.frame_size):
        raise ValueError("Manifest clip shape does not match the checkpoint's sequence_length/frame_size")
    dataset = ClipDataset(manifest, split)
    if not len(dataset):
        raise ValueError(f"Split '{split}' is empty")
    labels, probs = predict_probabilities(model, DataLoader(dataset, batch_size=batch_size), device)
    used = threshold if threshold is not None else (meta.get("recommended_threshold") or 0.5)
    return {"split": split, "dataset": manifest_data.get("dataset_name"), **compute_metrics(labels, probs, used)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--split", default="test")
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON report path")
    args = parser.parse_args(argv)
    try:
        report = evaluate_checkpoint(args.checkpoint, args.manifest, args.split, batch_size=args.batch_size,
                                     threshold=args.threshold, device=args.device)
    except Exception as exc:  # CLI: print a clear message instead of a traceback
        print(f"[evaluate] error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    if args.output:
        args.output.write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
