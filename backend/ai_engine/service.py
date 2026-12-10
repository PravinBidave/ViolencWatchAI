"""Optional standalone AI service (the web backend embeds the same engine under /api/ai).

Run independently, e.g. on a GPU host:
    cd /app/backend && AI_ENGINE_API_KEY=<secret> uvicorn ai_engine.service:app --port 8002

Endpoints: GET /health, GET /model/status, POST /model/reload, POST /predict-frame.
Every endpoint except /health requires the X-API-Key header.
"""
from __future__ import annotations

import os
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .engine import EngineState
from .preprocessing import FrameValidationError, decode_data_url, decode_image

app = FastAPI(title="ViolenceWatch AI Engine")
engine = EngineState.from_env()


def require_api_key(x_api_key: str = Header(default="")) -> None:
    expected = os.environ.get("AI_ENGINE_API_KEY", "")
    if not expected:
        raise HTTPException(status_code=503, detail="AI_ENGINE_API_KEY is not configured")
    if not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")


class FrameIn(BaseModel):
    camera_id: str = Field(min_length=1, max_length=64)
    frame: str = Field(max_length=720_000)
    threshold: float = Field(default=0.72, ge=0.5, le=0.99)


@app.get("/health")
async def health():
    await run_in_threadpool(engine.ensure_loaded)
    return {"status": "ok", "mode": engine.mode}


@app.get("/model/status", dependencies=[Depends(require_api_key)])
async def model_status():
    await run_in_threadpool(engine.ensure_loaded)
    return engine.status()


@app.post("/model/reload", dependencies=[Depends(require_api_key)])
async def model_reload():
    await run_in_threadpool(engine.reload)
    return engine.status()


@app.post("/predict-frame", dependencies=[Depends(require_api_key)])
async def predict_frame(body: FrameIn):
    await run_in_threadpool(engine.ensure_loaded)
    try:
        raw = decode_data_url(body.frame)
        detector = engine.detector
        if detector is None:
            return {"mode": "demo", "status": "no_model", "message": "No trained model loaded; frame not classified"}
        frame = decode_image(raw)
    except FrameValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result = await run_in_threadpool(engine.streams.process, body.camera_id, frame, detector, body.threshold)
    decision = result.decision
    return {"mode": "model", "status": result.status, "frames_buffered": result.frames_buffered,
            "sequence_length": result.sequence_length, "label": result.label,
            "violence_probability": result.smoothed_probability,
            "should_alert": bool(decision and decision.should_alert),
            "alert_suppressed": bool(decision and decision.suppressed),
            "event_active": bool(decision and decision.event_active)}
