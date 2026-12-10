"""Live inference: a loaded detector plus per-camera rolling frame windows."""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np

from .alerting import AlertDecision, EventTracker
from .config import CLASS_NAMES, VIOLENCE_INDEX, ModelConfig
from .preprocessing import normalize_clip, resize_square


class ViolenceDetector:
    def __init__(self, model, config: ModelConfig, meta: dict, device: str) -> None:
        self.model = model
        self.config = config
        self.meta = meta
        self.device = device

    @classmethod
    def from_checkpoint(cls, path, device: str = "cpu") -> "ViolenceDetector":
        from .checkpoint import load_checkpoint  # imports torch lazily

        model, config, meta = load_checkpoint(path, device)
        return cls(model, config, meta, device)

    def predict_clip(self, clip: np.ndarray) -> float:
        """clip: uint8 (T, S, S, 3) RGB already resized to frame_size. Returns P(Violence)."""
        import torch

        if clip.shape != (self.config.sequence_length, self.config.frame_size, self.config.frame_size, 3):
            raise ValueError(f"Clip shape {clip.shape} does not match the model input")
        tensor = torch.from_numpy(normalize_clip(clip)).unsqueeze(0).to(self.device)
        with torch.inference_mode():
            probabilities = torch.softmax(self.model(tensor), dim=-1)[0]
        return float(probabilities[VIOLENCE_INDEX])


@dataclass
class FrameResult:
    status: str  # "buffering" | "predicted"
    frames_buffered: int
    sequence_length: int
    violence_probability: float | None = None
    smoothed_probability: float | None = None
    label: str | None = None
    decision: AlertDecision | None = None


class _StreamSession:
    def __init__(self, sequence_length: int, smoothing: int, cooldown_seconds: float, clear_after: int) -> None:
        self.frames: deque[np.ndarray] = deque(maxlen=sequence_length)
        self.recent: deque[float] = deque(maxlen=smoothing)
        self.tracker = EventTracker(cooldown_seconds=cooldown_seconds, clear_after=clear_after)
        self.frames_since_inference = 0
        self.last_result: FrameResult | None = None
        self.last_seen = time.monotonic()
        self.lock = threading.Lock()


class StreamManager:
    """Separate rolling windows + alert state per camera, so cameras never share a sequence."""

    def __init__(self, *, stride: int = 4, smoothing: int = 3, cooldown_seconds: float = 30.0,
                 clear_after: int = 2, idle_timeout: float = 120.0, max_sessions: int = 32) -> None:
        self.stride = max(1, stride)
        self.smoothing = max(1, smoothing)
        self.cooldown_seconds = cooldown_seconds
        self.clear_after = clear_after
        self.idle_timeout = idle_timeout
        self.max_sessions = max_sessions
        self._sessions: dict[str, _StreamSession] = {}
        self._lock = threading.Lock()

    def _session(self, key: str, sequence_length: int) -> _StreamSession:
        now = time.monotonic()
        with self._lock:
            for stale in [k for k, s in self._sessions.items() if now - s.last_seen > self.idle_timeout]:
                del self._sessions[stale]
            session = self._sessions.get(key)
            if session is None or session.frames.maxlen != sequence_length:
                if len(self._sessions) >= self.max_sessions and key not in self._sessions:
                    oldest = min(self._sessions, key=lambda k: self._sessions[k].last_seen)
                    del self._sessions[oldest]
                session = _StreamSession(sequence_length, self.smoothing, self.cooldown_seconds, self.clear_after)
                self._sessions[key] = session
            session.last_seen = now
            return session

    def reset(self, key: str) -> None:
        with self._lock:
            self._sessions.pop(key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._sessions.clear()

    def active_sessions(self) -> int:
        with self._lock:
            return len(self._sessions)

    def process(self, key: str, frame_rgb: np.ndarray, detector: ViolenceDetector, threshold: float) -> FrameResult:
        seq_len = detector.config.sequence_length
        session = self._session(key, seq_len)
        with session.lock:
            session.frames.append(resize_square(frame_rgb, detector.config.frame_size))
            session.frames_since_inference += 1
            buffered = len(session.frames)
            if buffered < seq_len:
                return FrameResult("buffering", buffered, seq_len)
            if session.last_result is not None and session.frames_since_inference < self.stride:
                last = session.last_result  # between inference strides: report the latest window, no new alert
                return FrameResult("predicted", buffered, seq_len, last.violence_probability,
                                   last.smoothed_probability, last.label,
                                   AlertDecision(last.decision.is_violent, False, False,
                                                 session.tracker.event_active, last.decision.cooldown_remaining)
                                   if last.decision else None)
            session.frames_since_inference = 0
            probability = detector.predict_clip(np.stack(session.frames))
            session.recent.append(probability)
            smoothed = float(np.mean(session.recent))
            decision = session.tracker.update(smoothed, threshold)
            label = CLASS_NAMES[VIOLENCE_INDEX] if decision.is_violent else CLASS_NAMES[0]
            result = FrameResult("predicted", buffered, seq_len, probability, smoothed, label, decision)
            session.last_result = result
            return result
