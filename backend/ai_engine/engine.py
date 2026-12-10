"""EngineState decides DEMO vs MODEL mode. MODEL mode exists only while a validated,
self-tested checkpoint is loaded; every other situation is reported as DEMO MODE with the reason."""
from __future__ import annotations

import importlib.util
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from .config import DEFAULT_CHECKPOINT_PATH, PACKAGE_DIR
from .inference import StreamManager, ViolenceDetector

logger = logging.getLogger(__name__)


def dependencies_available() -> tuple[bool, str | None]:
    missing = [name for name, module in (("PyTorch", "torch"), ("torchvision", "torchvision"),
                                          ("OpenCV", "cv2")) if importlib.util.find_spec(module) is None]
    return (not missing, f"Missing AI dependencies: {', '.join(missing)}" if missing else None)


class EngineState:
    def __init__(self, model_path: Path, device: str = "cpu", *, cooldown_seconds: float = 30.0) -> None:
        self.model_path = Path(model_path)
        self.device = device
        self.detector: ViolenceDetector | None = None
        self.error: str | None = None
        self.loaded_at: datetime | None = None
        self._attempted = False
        self._lock = threading.Lock()
        self.streams = StreamManager(cooldown_seconds=cooldown_seconds)

    @classmethod
    def from_env(cls, default_path: Path = DEFAULT_CHECKPOINT_PATH) -> "EngineState":
        path = Path(os.environ.get("AI_MODEL_PATH") or default_path)
        cooldown = float(os.environ.get("AI_ALERT_COOLDOWN_SECONDS", "30"))
        return cls(path, os.environ.get("AI_DEVICE", "cpu"), cooldown_seconds=cooldown)

    @property
    def mode(self) -> str:
        return "model" if self.detector is not None else "demo"

    @property
    def display_path(self) -> str:
        try:
            return str(self.model_path.relative_to(PACKAGE_DIR.parent))
        except ValueError:
            return self.model_path.name

    def ensure_loaded(self) -> None:
        if not self._attempted:
            self.reload()

    def reload(self) -> None:
        with self._lock:
            self._attempted = True
            self.detector, self.error, self.loaded_at = None, None, None
            self.streams.reset_all()
            ok, reason = dependencies_available()
            if not ok:
                self.error = reason
                return
            if not self.model_path.is_file():
                self.error = f"No trained weights found at {self.display_path}"
                return
            try:
                self.detector = ViolenceDetector.from_checkpoint(self.model_path, self.device)
                self.loaded_at = datetime.now(timezone.utc)
                logger.info("Loaded CNN+LSTM checkpoint from %s", self.model_path)
            except Exception as exc:  # any failure keeps DEMO MODE; the reason is surfaced in status
                self.error = str(exc)
                logger.warning("Model load failed, staying in DEMO MODE: %s", exc)

    def status(self) -> dict:
        deps_ok, deps_error = dependencies_available()
        detector = self.detector
        if detector is None:
            return {
                "mode": "demo", "engine_available": deps_ok, "trained_model_loaded": False,
                "model_name": "CNN+LSTM (no trained weights loaded)", "model_path": self.display_path,
                "message": "DEMO MODE: live webcam frames are validated but NOT classified. Only explicit "
                           "simulation buttons produce (demo-labelled) results.",
                "load_error": self.error or deps_error, "architecture": None, "dataset": None,
                "validation_metrics": None, "test_metrics": None, "recommended_threshold": None,
                "trained_at": None, "loaded_at": None, "active_streams": self.streams.active_sessions(),
            }
        config, meta = detector.config, detector.meta
        metrics = meta.get("metrics") or {}
        return {
            "mode": "model", "engine_available": True, "trained_model_loaded": True,
            "model_name": f"CNN+LSTM ({config.backbone} + LSTM-{config.hidden_size})",
            "model_path": self.display_path,
            "message": "Trained CNN+LSTM model loaded and self-tested. Live frames are classified in "
                       f"{config.sequence_length}-frame windows; every alert still requires human review.",
            "load_error": None,
            "architecture": {k: getattr(config, k) for k in ("backbone", "sequence_length", "frame_size",
                                                               "hidden_size", "lstm_layers", "bidirectional")},
            "dataset": (meta.get("dataset") or {}).get("name"),
            "validation_metrics": metrics.get("val"), "test_metrics": metrics.get("test"),
            "recommended_threshold": meta.get("recommended_threshold"), "trained_at": meta.get("trained_at"),
            "loaded_at": self.loaded_at, "active_streams": self.streams.active_sessions(),
        }
