from fastapi import APIRouter, Depends
from authz import require_admin
from models.domain import AIStatus, PredictFrameRequest, PredictFrameResponse

router = APIRouter(prefix="/ai")


@router.get("/health")
async def ai_health():
    return {"status": "ok", "mode": "demo", "service": "violencewatch-ai"}


@router.get("/model/status", response_model=AIStatus)
async def model_status(member: dict = Depends(require_admin)):
    return AIStatus(message="No trained CNN+LSTM weights are loaded. Results are deterministic DEMO MODE simulations.")


@router.post("/predict-frame", response_model=PredictFrameResponse)
async def predict_frame(payload: PredictFrameRequest, member: dict = Depends(require_admin)):
    if payload.simulation == "violence" or (payload.simulation == "auto" and payload.frame_index % 7 == 0):
        label, confidence = "Violence", 0.91
    else:
        label, confidence = "Non-Violence", 0.97
    return PredictFrameResponse(label=label, confidence=confidence, threshold=payload.threshold,
                                should_alert=label == "Violence" and confidence >= payload.threshold,
                                frame_index=payload.frame_index,
                                note="Simulated deterministic output; replace with trained weights for production inference.")