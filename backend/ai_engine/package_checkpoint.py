"""Wrap externally trained CNNLSTM weights (a raw state_dict .pt/.pth) into a valid checkpoint.

The weights must come from `ai_engine.model.CNNLSTM` with the architecture you pass here, and
you must document the dataset and supply real evaluation metrics (JSON with at least "val").

Usage (from /app/backend):
    python -m ai_engine.package_checkpoint --weights my_weights.pth --dataset-name "RWF-2000" \
        --metrics metrics.json --backbone mobilenet_v3_small --sequence-length 16 --frame-size 112
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import torch

from .checkpoint import CheckpointError, load_checkpoint, save_checkpoint
from .config import DEFAULT_CHECKPOINT_PATH, ModelConfig
from .model import CNNLSTM


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--dataset-name", required=True)
    parser.add_argument("--metrics", type=Path, required=True, help='JSON: {"val": {...}, "test": {...}}')
    parser.add_argument("--output", type=Path, default=DEFAULT_CHECKPOINT_PATH)
    parser.add_argument("--backbone", default="mobilenet_v3_small")
    parser.add_argument("--sequence-length", type=int, default=16)
    parser.add_argument("--frame-size", type=int, default=112)
    parser.add_argument("--hidden-size", type=int, default=256)
    parser.add_argument("--lstm-layers", type=int, default=1)
    parser.add_argument("--bidirectional", action="store_true")
    parser.add_argument("--dropout", type=float, default=0.3)
    parser.add_argument("--threshold", type=float, default=None, help="Recommended alert threshold")
    args = parser.parse_args(argv)
    try:
        config = ModelConfig(backbone=args.backbone, sequence_length=args.sequence_length,
                             frame_size=args.frame_size, hidden_size=args.hidden_size,
                             lstm_layers=args.lstm_layers, bidirectional=args.bidirectional, dropout=args.dropout)
        model = CNNLSTM(config)
        state = torch.load(args.weights, map_location="cpu", weights_only=True)
        state = state.get("state_dict", state) if isinstance(state, dict) else state
        model.load_state_dict(state, strict=True)
        metrics = json.loads(args.metrics.read_text())
        save_checkpoint(args.output, model, dataset={"name": args.dataset_name}, metrics=metrics,
                        training={"source": "external", "weights_file": args.weights.name},
                        recommended_threshold=args.threshold)
        load_checkpoint(args.output)  # prove the packaged file passes the same validation as the backend
    except (CheckpointError, RuntimeError, ValueError, OSError) as exc:
        print(f"[package] error: {exc}", file=sys.stderr)
        return 1
    print(f"[package] wrote validated checkpoint to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
