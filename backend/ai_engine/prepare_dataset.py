"""Turn a folder of labelled videos into fixed-length clip arrays + a stratified split manifest.

Expected layout (any depth; the nearest class-named parent folder decides the label):

    data/raw/
      Violence/      *.mp4 | *.avi ...   (aliases: Fight, Fights, Violent)
      NonViolence/   *.mp4 | *.avi ...   (aliases: Non-Violence, NonFight, Normal)

RWF-2000 (train/Fight, train/NonFight, val/...) and "Real Life Violence Situations"
(Violence/, NonViolence/) work as downloaded. For Hockey Fights, move fi*.avi into Fight/
and no*.avi into NonFight/.

Usage (from /app/backend):
    python -m ai_engine.prepare_dataset --raw ai_engine/data/raw --out ai_engine/data/processed \
        --dataset-name "RWF-2000"
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

from .config import CLASS_NAMES, ModelConfig
from .preprocessing import VIDEO_EXTENSIONS, VideoReadError, read_video_clip

VIOLENCE_ALIASES = {"violence", "fight", "fights", "violent"}
NON_VIOLENCE_ALIASES = {"nonviolence", "non-violence", "non_violence", "nonfight", "nonfights",
                        "non-fight", "non_fight", "nofight", "normal"}


def infer_label(video: Path, root: Path) -> int | None:
    for part in reversed(video.relative_to(root).parts[:-1]):
        key = part.lower().replace(" ", "")
        if key in NON_VIOLENCE_ALIASES:
            return 0
        if key in VIOLENCE_ALIASES:
            return 1
    return None


def discover_videos(root: Path) -> tuple[list[Path], list[int], list[str]]:
    videos, labels, unlabelled = [], [], []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
            label = infer_label(path, root)
            if label is None:
                unlabelled.append(str(path.relative_to(root)))
            else:
                videos.append(path)
                labels.append(label)
    return videos, labels, unlabelled


def split_dataset(videos: list[Path], labels: list[int], val_fraction: float, test_fraction: float,
                  seed: int) -> dict[str, list[tuple[Path, int]]]:
    counts = np.bincount(labels, minlength=2)
    if counts.min() < 3:
        raise ValueError(f"Need at least 3 videos per class for a stratified split; found {counts.tolist()}")
    items = list(zip(videos, labels))
    splits: dict[str, list[tuple[Path, int]]] = {}
    remaining = items
    if test_fraction > 0:
        remaining, test = train_test_split(items, test_size=test_fraction, random_state=seed,
                                           stratify=[label for _, label in items])
        splits["test"] = test
    relative_val = val_fraction / (1.0 - test_fraction)
    train, val = train_test_split(remaining, test_size=relative_val, random_state=seed,
                                  stratify=[label for _, label in remaining])
    splits["train"], splits["val"] = train, val
    return splits


def prepare(raw_dir: Path, out_dir: Path, *, sequence_length: int, frame_size: int, val_fraction: float,
            test_fraction: float, seed: int, dataset_name: str) -> dict:
    ModelConfig(sequence_length=sequence_length, frame_size=frame_size).validate()
    if not raw_dir.is_dir():
        raise FileNotFoundError(f"Raw dataset folder not found: {raw_dir}")
    videos, labels, unlabelled = discover_videos(raw_dir)
    if not videos:
        raise ValueError(f"No labelled videos found under {raw_dir}. See the folder layout in this module's docstring.")
    splits = split_dataset(videos, labels, val_fraction, test_fraction, seed)

    manifest_splits: dict[str, list[dict]] = {}
    skipped: list[dict] = []
    for split, items in splits.items():
        entries = []
        for index, (video, label) in enumerate(items):
            try:
                clip = read_video_clip(video, sequence_length, frame_size)
            except VideoReadError as exc:
                skipped.append({"video": str(video.relative_to(raw_dir)), "reason": str(exc)})
                continue
            target = out_dir / split / CLASS_NAMES[label].replace("-", "") / f"{index:06d}_{video.stem}.npy"
            target.parent.mkdir(parents=True, exist_ok=True)
            np.save(target, clip)
            entries.append({"clip": str(target.relative_to(out_dir)), "label": label,
                            "source": str(video.relative_to(raw_dir))})
        manifest_splits[split] = entries
        print(f"[prepare] {split}: {len(entries)} clips")

    manifest = {
        "dataset_name": dataset_name,
        "source_dir": str(raw_dir),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "sequence_length": sequence_length,
        "frame_size": frame_size,
        "class_names": list(CLASS_NAMES),
        "seed": seed,
        "splits": manifest_splits,
        "counts": {split: np.bincount([e["label"] for e in entries], minlength=2).tolist()
                   for split, entries in manifest_splits.items()},
        "skipped": skipped,
        "unlabelled": unlabelled,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"[prepare] manifest written to {out_dir / 'manifest.json'} (skipped {len(skipped)}, unlabelled {len(unlabelled)})")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, required=True, help="Folder with labelled videos")
    parser.add_argument("--out", type=Path, required=True, help="Output folder for clips + manifest.json")
    parser.add_argument("--dataset-name", required=True, help="Documented dataset name, e.g. RWF-2000")
    parser.add_argument("--sequence-length", type=int, default=16)
    parser.add_argument("--frame-size", type=int, default=112)
    parser.add_argument("--val-fraction", type=float, default=0.15)
    parser.add_argument("--test-fraction", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    try:
        prepare(args.raw, args.out, sequence_length=args.sequence_length, frame_size=args.frame_size,
                val_fraction=args.val_fraction, test_fraction=args.test_fraction, seed=args.seed,
                dataset_name=args.dataset_name)
    except (ValueError, FileNotFoundError) as exc:
        print(f"[prepare] error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
