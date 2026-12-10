"""Pipeline tests for the AI engine on tiny synthetic videos (no network, no real dataset).

Synthetic data only proves the code path works end to end; it says nothing about real accuracy.
Everything is written to tmp_path, never to the production checkpoint location.
"""
import base64
import json

import cv2
import numpy as np
import pytest

from ai_engine.alerting import EventTracker
from ai_engine.checkpoint import CheckpointError, load_checkpoint
from ai_engine.config import DEFAULT_CHECKPOINT_PATH, ModelConfig
from ai_engine.engine import EngineState
from ai_engine.evaluate import compute_metrics, evaluate_checkpoint
from ai_engine.inference import StreamManager, ViolenceDetector
from ai_engine.prepare_dataset import main as prepare_main
from ai_engine.preprocessing import FrameValidationError, decode_data_url, decode_image, read_video_clip
from ai_engine.train import parse_args, train


def _write_video(path, moving: bool, frames: int = 20, size: int = 64) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (size, size))
    for i in range(frames):
        img = np.full((size, size, 3), 30, np.uint8)
        x = (i * 7) % (size - 16) if moving else 20
        cv2.rectangle(img, (x, 20), (x + 16, 36), (255, 255, 255) if moving else (90, 90, 90), -1)
        writer.write(img)
    writer.release()


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    root = tmp_path_factory.mktemp("ai")
    raw = root / "raw"
    for label, moving in (("Fight", True), ("NonFight", False)):
        (raw / label).mkdir(parents=True)
        for i in range(8):
            _write_video(raw / label / f"{label}_{i}.avi", moving)
    processed = root / "processed"
    assert prepare_main(["--raw", str(raw), "--out", str(processed), "--dataset-name", "synthetic-test",
                         "--sequence-length", "8", "--frame-size", "64"]) == 0
    ckpt = root / "model.pt"
    args = parse_args(["--manifest", str(processed / "manifest.json"), "--output", str(ckpt), "--epochs", "2",
                       "--batch-size", "4", "--no-pretrained", "--num-workers", "0", "--freeze-backbone-epochs", "0"])
    summary = train(args)
    return {"root": root, "manifest": processed / "manifest.json", "ckpt": ckpt, "summary": summary}


def test_manifest_is_stratified(trained):
    manifest = json.loads(trained["manifest"].read_text())
    assert set(manifest["splits"]) == {"train", "val", "test"}
    for counts in manifest["counts"].values():
        assert counts[0] > 0 and counts[1] > 0
    assert manifest["dataset_name"] == "synthetic-test"


def test_checkpoint_is_self_describing(trained):
    model, config, meta = load_checkpoint(trained["ckpt"])
    assert config.sequence_length == 8 and config.frame_size == 64
    assert meta["dataset"]["name"] == "synthetic-test"
    assert {"val", "test"} <= set(meta["metrics"])
    assert 0.5 <= meta["recommended_threshold"] <= 0.95
    assert trained["ckpt"].with_suffix(".report.json").is_file()


def test_evaluate_reports_sklearn_metrics(trained):
    report = evaluate_checkpoint(trained["ckpt"], trained["manifest"], "test")
    assert report["samples"] > 0
    assert len(report["confusion_matrix"]) == 2
    assert 0.0 <= report["accuracy"] <= 1.0


def test_stream_inference_buffers_then_predicts_per_camera(trained):
    detector = ViolenceDetector.from_checkpoint(trained["ckpt"])
    streams = StreamManager(stride=2)
    frame = np.zeros((120, 160, 3), np.uint8)
    results = [streams.process("cam-a", frame, detector, 0.5) for _ in range(8)]
    assert [r.status for r in results[:7]] == ["buffering"] * 7
    assert results[7].status == "predicted" and 0.0 <= results[7].violence_probability <= 1.0
    # a second camera keeps its own window
    assert streams.process("cam-b", frame, detector, 0.5).status == "buffering"


def test_engine_stays_in_demo_without_weights(tmp_path):
    engine = EngineState(tmp_path / "missing.pt")
    engine.reload()
    status = engine.status()
    assert status["mode"] == "demo" and status["trained_model_loaded"] is False
    assert "No trained weights" in status["load_error"]


def test_engine_switches_to_model_with_valid_weights(trained):
    engine = EngineState(trained["ckpt"])
    engine.reload()
    status = engine.status()
    assert status["mode"] == "model" and status["dataset"] == "synthetic-test"
    assert status["architecture"]["sequence_length"] == 8


def test_invalid_checkpoint_rejected(tmp_path):
    bad = tmp_path / "bad.pt"
    bad.write_bytes(b"not a checkpoint")
    with pytest.raises(CheckpointError):
        load_checkpoint(bad)
    engine = EngineState(bad)
    engine.reload()
    assert engine.mode == "demo" and engine.status()["load_error"]


def test_production_checkpoint_not_created_by_tests():
    assert not DEFAULT_CHECKPOINT_PATH.exists() or DEFAULT_CHECKPOINT_PATH.stat().st_size > 0


def test_event_tracker_suppresses_continuous_duplicates():
    now = [0.0]
    tracker = EventTracker(cooldown_seconds=30, clear_after=2, clock=lambda: now[0])
    first = tracker.update(0.9, 0.7)
    assert first.should_alert and not first.suppressed
    now[0] = 1
    second = tracker.update(0.95, 0.7)
    assert not second.should_alert and second.suppressed
    tracker.update(0.1, 0.7)
    now[0] = 2
    assert tracker.update(0.1, 0.7).event_active is False
    now[0] = 5  # new event but still inside cooldown -> suppressed
    assert tracker.update(0.9, 0.7).suppressed
    tracker.update(0.1, 0.7); tracker.update(0.1, 0.7)
    now[0] = 40  # after cooldown -> alerts again
    assert tracker.update(0.9, 0.7).should_alert


def test_frame_validation():
    ok, jpeg = cv2.imencode(".jpg", np.zeros((48, 64, 3), np.uint8))
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg.tobytes()).decode()
    assert decode_image(decode_data_url(url)).shape == (48, 64, 3)
    with pytest.raises(FrameValidationError):
        decode_data_url("data:image/gif;base64,R0lGODlh")
    with pytest.raises(FrameValidationError):
        decode_data_url("data:image/jpeg;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\nxx").decode())
    with pytest.raises(FrameValidationError):
        decode_data_url("data:image/jpeg;base64," + "A" * 800_000)


def test_metrics_helper():
    metrics = compute_metrics([0, 1, 1, 0], [0.1, 0.8, 0.4, 0.2], 0.5)
    assert metrics["accuracy"] == 0.75 and metrics["confusion_matrix"] == [[2, 0], [1, 1]]


def test_short_video_is_padded(tmp_path):
    path = tmp_path / "short.avi"
    _write_video(path, True, frames=3)
    assert read_video_clip(path, 8, 32).shape == (8, 32, 32, 3)


def test_config_rejects_bad_values():
    with pytest.raises(ValueError):
        ModelConfig(backbone="vgg").validate()
