from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field
import uuid


def new_id() -> str:
    return str(uuid.uuid4())


class CameraCreate(BaseModel):
    camera_name: str = Field(min_length=2, max_length=80)
    camera_type: Literal["webcam", "cctv"] = "webcam"
    location: str = Field(min_length=2, max_length=120)


class CameraUpdate(BaseModel):
    camera_name: str | None = Field(default=None, min_length=2, max_length=80)
    location: str | None = Field(default=None, min_length=2, max_length=120)
    status: Literal["active", "offline", "maintenance"] | None = None


class Camera(BaseModel):
    id: str = Field(default_factory=new_id)
    camera_name: str
    camera_type: Literal["webcam", "cctv"]
    location: str
    status: Literal["active", "offline", "maintenance"] = "offline"
    created_at: datetime


class IncidentCreate(BaseModel):
    camera_id: str
    activity: Literal["Violence", "Non-Violence"] = "Violence"
    confidence: float = Field(ge=0, le=1)
    severity: Literal["low", "medium", "high", "critical"] = "high"
    evidence_url: str | None = None
    human_review_required: bool = True


class IncidentUpdate(BaseModel):
    status: Literal["new", "acknowledged", "resolved"] | None = None
    severity: Literal["low", "medium", "high", "critical"] | None = None


class Incident(BaseModel):
    id: str = Field(default_factory=new_id)
    incident_id: str
    camera_id: str
    camera_name: str
    activity: Literal["Violence", "Non-Violence"]
    confidence: float
    severity: Literal["low", "medium", "high", "critical"]
    status: Literal["new", "acknowledged", "resolved"]
    timestamp: datetime
    evidence_url: str | None = None
    human_review_required: bool = True


class DashboardStats(BaseModel):
    total_cameras: int
    active_cameras: int
    total_incidents: int
    potential_violence_alerts: int
    resolved_incidents: int
    open_incidents: int


class AnalyticsPoint(BaseModel):
    label: str
    incidents: int
    violence: int
    non_violence: int


class AnalyticsData(BaseModel):
    daily: list[AnalyticsPoint]
    weekly: list[AnalyticsPoint]
    monthly: list[AnalyticsPoint]
    severity: list[dict[str, int | str]]
    cameras: list[dict[str, int | str]]


class AIStatus(BaseModel):
    mode: Literal["demo"] = "demo"
    model_name: str = "Deterministic CNN+LSTM simulator"
    trained_model_loaded: bool = False
    message: str


class PredictFrameRequest(BaseModel):
    camera_id: str
    frame_index: int = Field(ge=0)
    threshold: float = Field(default=0.72, ge=0.5, le=0.99)
    simulation: Literal["auto", "violence", "non_violence"] = "auto"


class PredictFrameResponse(BaseModel):
    mode: Literal["demo"] = "demo"
    label: Literal["Violence", "Non-Violence"]
    confidence: float
    threshold: float
    should_alert: bool
    frame_index: int
    note: str