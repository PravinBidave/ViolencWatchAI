"""Frame/video preprocessing with OpenCV + NumPy (no torch import here).

The same resize/normalise path is used for training clips and live webcam frames, so the
model sees identically prepared input in both cases.
"""
from __future__ import annotations

import base64
import binascii
from pathlib import Path

import numpy as np

try:  # optional at import time so the web backend can still start in DEMO MODE
    import cv2
except ImportError:  # pragma: no cover - exercised only when opencv is absent
    cv2 = None

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".mpg", ".mpeg", ".wmv", ".webm"}
MAX_FRAME_BYTES = 512 * 1024  # upload limit for a single webcam frame
MAX_FRAME_SIDE = 1920
ALLOWED_FRAME_MIME = {"image/jpeg", "image/png", "image/webp"}


class FrameValidationError(ValueError):
    """Raised when an uploaded frame is malformed, too large or not an allowed image type."""


class VideoReadError(RuntimeError):
    """Raised when a video cannot be opened or contains no decodable frames."""


def _require_cv2() -> None:
    if cv2 is None:
        raise RuntimeError("opencv-python-headless is required for frame decoding")


def _magic_matches(raw: bytes, mime: str) -> bool:
    if mime == "image/jpeg":
        return raw[:3] == b"\xff\xd8\xff"
    if mime == "image/png":
        return raw[:8] == b"\x89PNG\r\n\x1a\n"
    if mime == "image/webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    return False


def decode_data_url(data_url: str, max_bytes: int = MAX_FRAME_BYTES) -> bytes:
    """Validate a `data:image/...;base64,...` frame and return its raw bytes."""
    if not isinstance(data_url, str) or not data_url.startswith("data:"):
        raise FrameValidationError("Frame must be a base64 data URL")
    header, sep, payload = data_url.partition(",")
    if not sep:
        raise FrameValidationError("Malformed data URL")
    mime = header[5:].split(";")[0].lower()
    if mime not in ALLOWED_FRAME_MIME or ";base64" not in header:
        raise FrameValidationError("Frame must be a base64-encoded JPEG, PNG or WebP image")
    if len(payload) > (max_bytes * 4) // 3 + 4:
        raise FrameValidationError(f"Frame exceeds the {max_bytes // 1024} KB upload limit")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise FrameValidationError("Frame is not valid base64") from exc
    if not raw or len(raw) > max_bytes:
        raise FrameValidationError(f"Frame exceeds the {max_bytes // 1024} KB upload limit")
    if not _magic_matches(raw, mime):
        raise FrameValidationError("Frame content does not match its declared image type")
    return raw


def decode_image(raw: bytes, max_side: int = MAX_FRAME_SIDE) -> np.ndarray:
    """Decode image bytes into an RGB uint8 array (H, W, 3)."""
    _require_cv2()
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise FrameValidationError("Frame could not be decoded as an image")
    height, width = image.shape[:2]
    if min(height, width) < 16 or max(height, width) > max_side:
        raise FrameValidationError(f"Frame dimensions {width}x{height} are outside the allowed range")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def resize_square(frame_rgb: np.ndarray, size: int) -> np.ndarray:
    """Centre-crop to a square, then resize to (size, size). Keeps aspect ratio undistorted."""
    _require_cv2()
    height, width = frame_rgb.shape[:2]
    side = min(height, width)
    top, left = (height - side) // 2, (width - side) // 2
    square = frame_rgb[top:top + side, left:left + side]
    return cv2.resize(square, (size, size), interpolation=cv2.INTER_AREA)


def sample_frame_indices(total_frames: int, sequence_length: int) -> np.ndarray:
    """Uniformly spaced frame indices covering the whole video (repeats frames for short videos)."""
    if total_frames <= 0:
        raise VideoReadError("Video has no frames")
    return np.linspace(0, total_frames - 1, sequence_length).round().astype(int)


def read_video_clip(path: str | Path, sequence_length: int, frame_size: int) -> np.ndarray:
    """Read a video file and return `sequence_length` uniformly sampled RGB frames (T, S, S, 3) uint8."""
    _require_cv2()
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise VideoReadError(f"Cannot open video: {path}")
    frames: list[np.ndarray] = []
    try:
        while True:
            ok, frame_bgr = capture.read()
            if not ok:
                break
            frames.append(resize_square(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB), frame_size))
    finally:
        capture.release()
    if not frames:
        raise VideoReadError(f"No decodable frames in: {path}")
    indices = sample_frame_indices(len(frames), sequence_length)
    return np.stack([frames[i] for i in indices])


def normalize_clip(clip: np.ndarray) -> np.ndarray:
    """uint8 (T, H, W, 3) RGB -> float32 (T, 3, H, W), ImageNet-normalised."""
    if clip.ndim != 4 or clip.shape[-1] != 3:
        raise ValueError(f"Expected clip shaped (T, H, W, 3); got {clip.shape}")
    scaled = clip.astype(np.float32) / 255.0
    normalised = (scaled - IMAGENET_MEAN) / IMAGENET_STD
    return np.ascontiguousarray(normalised.transpose(0, 3, 1, 2))
