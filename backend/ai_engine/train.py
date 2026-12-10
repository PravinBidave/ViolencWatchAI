"""Train the CNN+LSTM violence classifier on a prepared manifest.

Usage (from /app/backend):
    python -m ai_engine.train --manifest ai_engine/data/processed/manifest.json \
        --backbone mobilenet_v3_small --epochs 25 --batch-size 8

The best epoch (by validation F1) is saved to ai_engine/checkpoints/violence_cnn_lstm.pt with its
architecture, dataset name, validation + test metrics and an F1-optimal alert threshold.
Then press "Reload model" in Settings (or POST /api/ai/model/reload) to switch from DEMO MODE.
"""
from __future__ import annotations

import argparse
import copy
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader

from .checkpoint import save_checkpoint
from .config import DEFAULT_CHECKPOINT_PATH, ModelConfig
from .dataset import ClipDataset, load_manifest
from .evaluate import best_threshold, compute_metrics, predict_probabilities
from .model import CNNLSTM


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_CHECKPOINT_PATH)
    parser.add_argument("--backbone", default="mobilenet_v3_small", choices=["mobilenet_v3_small", "resnet18"])
    parser.add_argument("--hidden-size", type=int, default=256)
    parser.add_argument("--lstm-layers", type=int, default=1)
    parser.add_argument("--bidirectional", action="store_true")
    parser.add_argument("--dropout", type=float, default=0.3)
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--freeze-backbone-epochs", type=int, default=2,
                        help="Train only LSTM+head for the first N epochs (protects pretrained features)")
    parser.add_argument("--no-pretrained", action="store_true", help="Do not download ImageNet backbone weights")
    parser.add_argument("--patience", type=int, default=6, help="Early-stopping patience (epochs without val F1 gain)")
    parser.add_argument("--num-workers", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    return parser.parse_args(argv)


def train(args: argparse.Namespace) -> dict:
    set_seed(args.seed)
    manifest = load_manifest(args.manifest)
    config = ModelConfig(backbone=args.backbone, sequence_length=manifest["sequence_length"],
                         frame_size=manifest["frame_size"], hidden_size=args.hidden_size,
                         lstm_layers=args.lstm_layers, bidirectional=args.bidirectional, dropout=args.dropout)
    config.validate()

    train_ds = ClipDataset(args.manifest, "train", augment=True)
    val_ds = ClipDataset(args.manifest, "val")
    test_ds = ClipDataset(args.manifest, "test")
    if not len(train_ds) or not len(val_ds):
        raise ValueError("Manifest needs non-empty train and val splits")

    loader_kwargs = {"batch_size": args.batch_size, "num_workers": args.num_workers,
                     "pin_memory": args.device.startswith("cuda")}
    train_loader = DataLoader(train_ds, shuffle=True, drop_last=len(train_ds) > args.batch_size, **loader_kwargs)
    val_loader = DataLoader(val_ds, **loader_kwargs)

    device = args.device
    model = CNNLSTM(config, pretrained_backbone=not args.no_pretrained).to(device)

    counts = np.bincount(train_ds.labels(), minlength=2).astype(np.float32)
    class_weights = torch.tensor(counts.sum() / (2.0 * np.maximum(counts, 1.0)), dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(args.epochs, 1))

    dataset_info = {"name": manifest.get("dataset_name"), "counts": manifest.get("counts"),
                    "manifest": str(args.manifest), "created_at": manifest.get("created_at")}
    training_info = {"epochs_requested": args.epochs, "batch_size": args.batch_size, "lr": args.lr,
                     "weight_decay": args.weight_decay, "pretrained_backbone": not args.no_pretrained,
                     "freeze_backbone_epochs": args.freeze_backbone_epochs, "seed": args.seed, "device": device}

    history: list[dict] = []
    best_f1, best_state, best_val, best_epoch, stale = -1.0, None, None, 0, 0
    best_thr = 0.5
    for epoch in range(1, args.epochs + 1):
        started = time.time()
        model.set_backbone_trainable(epoch > args.freeze_backbone_epochs)
        model.train()
        if not model.backbone_trainable:
            model.cnn.eval()  # frozen backbone: keep BatchNorm statistics fixed
        running_loss, seen = 0.0, 0
        for clips, targets in train_loader:
            clips, targets = clips.to(device), targets.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(clips), targets)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            running_loss += float(loss) * len(targets)
            seen += len(targets)
        scheduler.step()

        val_labels, val_probs = predict_probabilities(model, val_loader, device)
        val_metrics = compute_metrics(val_labels, val_probs, 0.5)
        record = {"epoch": epoch, "train_loss": running_loss / max(seen, 1), "val": val_metrics,
                  "seconds": round(time.time() - started, 1)}
        history.append(record)
        print(f"[train] epoch {epoch}/{args.epochs} loss={record['train_loss']:.4f} "
              f"val_acc={val_metrics['accuracy']:.3f} val_f1={val_metrics['f1']:.3f} ({record['seconds']}s)")

        if val_metrics["f1"] > best_f1:
            best_f1, best_epoch, stale = val_metrics["f1"], epoch, 0
            best_state = copy.deepcopy(model.state_dict())
            best_thr = best_threshold(val_labels, val_probs)
            best_val = compute_metrics(val_labels, val_probs, best_thr)
            save_checkpoint(args.output, model, dataset=dataset_info, metrics={"val": best_val},
                            training={**training_info, "best_epoch": best_epoch},
                            recommended_threshold=best_thr)
        else:
            stale += 1
            if stale >= args.patience:
                print(f"[train] early stop after {epoch} epochs (best epoch {best_epoch})")
                break

    model.load_state_dict(best_state)
    metrics = {"val": best_val}
    if len(test_ds):
        test_labels, test_probs = predict_probabilities(model, DataLoader(test_ds, **loader_kwargs), device)
        metrics["test"] = compute_metrics(test_labels, test_probs, best_thr)
        print(f"[train] test acc={metrics['test']['accuracy']:.3f} f1={metrics['test']['f1']:.3f} "
              f"(threshold {best_thr})")
    save_checkpoint(args.output, model, dataset=dataset_info, metrics=metrics,
                    training={**training_info, "best_epoch": best_epoch, "epochs_run": len(history)},
                    recommended_threshold=best_thr)
    summary = {"checkpoint": str(args.output), "best_epoch": best_epoch, "recommended_threshold": best_thr,
               "metrics": metrics, "history": history, "config": config.to_dict(), "dataset": dataset_info}
    Path(args.output).with_suffix(".report.json").write_text(json.dumps(summary, indent=2))
    print(f"[train] saved {args.output}")
    return summary


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        train(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"[train] error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
