from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import Dataset

from .preprocessing import normalize_clip


def load_manifest(manifest_path: str | Path) -> dict:
    return json.loads(Path(manifest_path).read_text())


class ClipDataset(Dataset):
    """Clips from a manifest written by `prepare_dataset`. Returns (tensor[T,3,H,W], label)."""

    def __init__(self, manifest_path: str | Path, split: str, augment: bool = False) -> None:
        self.manifest_path = Path(manifest_path)
        self.root = self.manifest_path.parent
        manifest = load_manifest(self.manifest_path)
        self.items: list[dict] = manifest["splits"].get(split, [])
        self.augment = augment

    def __len__(self) -> int:
        return len(self.items)

    def labels(self) -> list[int]:
        return [int(item["label"]) for item in self.items]

    @staticmethod
    def _augment(clip: np.ndarray) -> np.ndarray:
        rng = np.random.default_rng()
        if rng.random() < 0.5:  # horizontal flip, applied to the whole clip so motion stays coherent
            clip = clip[:, :, ::-1]
        factor = rng.uniform(0.8, 1.2)  # brightness jitter
        return np.ascontiguousarray(np.clip(clip.astype(np.float32) * factor, 0, 255).astype(np.uint8))

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int]:
        item = self.items[index]
        clip = np.load(self.root / item["clip"])
        if self.augment:
            clip = self._augment(clip)
        return torch.from_numpy(normalize_clip(clip)), int(item["label"])
