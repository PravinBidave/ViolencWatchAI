import os
import time

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from ai_engine.alerting import EventTracker
from ai_engine.engine import EngineState
from ai_engine.preprocessing import FrameValidationError, decode_data_url, decode_image
from authz import require_admin
from lib.db import db
from models.domain import AIStatus, PredictFrameRequest, PredictFrameResponse, SimulateRequest, SimulateResponse
from routers.resources import record_incident

router = APIRouter(prefix="/ai")

engine = EngineState.from_env()
# DEMO simulations get their own trackers so they can never mix with real model events.
_demo_trackers: dict[str, EventTracker] = {}
MAX_CHECKPOINT_BYTES = 300 * 1024 * 1024
DEMO_NOTE = "DEMO MODE simulation - deterministic test signal, not model output."


async def _camera_or_404(camera_id: str) -> dict:
    camera = await db.cameras.find_one({"id": camera_id}, {"_id": 0})
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


async def _status() -> AIStatus:
    await run_in_threadpool(engine.ensure_loaded)
    return AIStatus(**engine.status())


@router.get("/health")
async def ai_health():
    await run_in_threadpool(engine.ensure_loaded)
    return {"status": "ok", "mode": engine.mode, "service": "violencewatch-ai"}


@router.get("/model/status", response_model=AIStatus)
async def model_status(member: dict = Depends(require_admin)):
    return await _status()


@router.post("/model/reload", response_model=AIStatus)
async def model_reload(member: dict = Depends(require_admin)):
    await run_in_threadpool(engine.reload)
    return AIStatus(**engine.status())


@router.post("/model/upload", response_model=AIStatus)
async def model_upload(file: UploadFile = File(...), member: dict = Depends(require_admin)):
    if not (file.filename or "").lower().endswith((".pt", ".pth")):
        raise HTTPException(status_code=422, detail="Upload a PyTorch checkpoint (.pt or .pth)")
    target = engine.model_path
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".upload-{int(time.time() * 1000)}.tmp")
    size = 0
    try:
        with tmp.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_CHECKPOINT_BYTES:
                    raise HTTPException(status_code=413, detail="Checkpoint exceeds the 300 MB limit")
                out.write(chunk)
        from ai_engine.engine import dependencies_available
        ok, reason = dependencies_available()
        if not ok:
            raise HTTPException(status_code=503, detail=reason)
        from ai_engine.inference import ViolenceDetector
        try:  # validate the uploaded file fully before it replaces anything
            await run_in_threadpool(ViolenceDetector.from_checkpoint, tmp, engine.device)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Rejected checkpoint: {exc}") from exc
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    await run_in_threadpool(engine.reload)
    return AIStatus(**engine.status())


@router.post("/predict-frame", response_model=PredictFrameResponse)
async def predict_frame(payload: PredictFrameRequest, member: dict = Depends(require_admin)):
    camera = await _camera_or_404(payload.camera_id)
    try:
        raw = decode_data_url(payload.frame)  # size, type and signature checks run in every mode
    except FrameValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await run_in_threadpool(engine.ensure_loaded)
    detector = engine.detector
    if detector is None:
        return PredictFrameResponse(
            mode="demo", status="no_model", threshold=payload.threshold,
            message="Frame received and validated. No trained model is loaded, so live frames are NOT classified.")
    try:
        frame = decode_image(raw)
    except FrameValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result = await run_in_threadpool(engine.streams.process, camera["id"], frame, detector, payload.threshold)
    if result.status == "buffering":
        return PredictFrameResponse(
            mode="model", status="buffering", frames_buffered=result.frames_buffered,
            sequence_length=result.sequence_length, threshold=payload.threshold,
            message=f"Collecting temporal window ({result.frames_buffered}/{result.sequence_length} frames)")
    decision = result.decision
    probability = float(result.smoothed_probability or 0.0)
    incident_id = None
    if decision and decision.should_alert:
        incident = await record_incident(camera, "Violence", probability, "model")
        incident_id = incident.incident_id
    violent = result.label == "Violence"
    return PredictFrameResponse(
        mode="model", status="predicted", frames_buffered=result.frames_buffered,
        sequence_length=result.sequence_length, label=result.label,
        confidence=round(probability if violent else 1.0 - probability, 4),
        violence_probability=round(probability, 4), threshold=payload.threshold,
        should_alert=bool(decision and decision.should_alert),
        alert_suppressed=bool(decision and decision.suppressed),
        event_active=bool(decision and decision.event_active), incident_id=incident_id,
        message="Duplicate alert suppressed (same continuous event)" if decision and decision.suppressed
        else "Alert raised - human review required" if incident_id else "Window classified")


@router.post("/sessions/{camera_id}/reset", status_code=204)
async def reset_session(camera_id: str, member: dict = Depends(require_admin)):
    engine.streams.reset(camera_id)
    _demo_trackers.pop(camera_id, None)


@router.post("/simulate", response_model=SimulateResponse)
async def simulate(payload: SimulateRequest, member: dict = Depends(require_admin)):
    """Explicit DEMO MODE test signal. Never derived from camera frames; always tagged source=demo."""
    camera = await _camera_or_404(payload.camera_id)
    violent = payload.scenario == "violence"
    probability = 0.91 if violent else 0.03
    tracker = _demo_trackers.setdefault(
        camera["id"], EventTracker(cooldown_seconds=engine.streams.cooldown_seconds, clear_after=1))
    decision = tracker.update(probability, payload.threshold)
    incident_id = None
    if decision.should_alert:
        incident_id = (await record_incident(camera, "Violence", probability, "demo")).incident_id
    return SimulateResponse(
        label="Violence" if violent else "Non-Violence", confidence=probability if violent else 1 - probability,
        threshold=payload.threshold, should_alert=decision.should_alert, alert_suppressed=decision.suppressed,
        event_active=decision.event_active, incident_id=incident_id, note=DEMO_NOTE)
