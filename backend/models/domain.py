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
    source: Literal["model", "demo", "manual"] = "demo"


class DashboardStats(BaseModel):
    total_cameras: int
    active_cameras: int
    total_incidents: int
    potential_violence_alerts: int
    resolved_incidents: int
    open_incidents: int
    incidents_last_7d: int = 0
    incidents_prev_7d: int = 0
    violence_last_7d: int = 0
    violence_prev_7d: int = 0
    cameras_added_7d: int = 0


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


class ModelArchitecture(BaseModel):
    backbone: str
    sequence_length: int
    frame_size: int
    hidden_size: int
    lstm_layers: int
    bidirectional: bool


class ModelMetrics(BaseModel):
    threshold: float | None = None
    samples: int | None = None
    accuracy: float | None = None
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    roc_auc: float | None = None
    confusion_matrix: list[list[int]] | None = None


class AIStatus(BaseModel):
    mode: Literal["model", "demo"]
    engine_available: bool
    trained_model_loaded: bool
    model_name: str
    model_path: str
    message: str
    load_error: str | None = None
    architecture: ModelArchitecture | None = None
    dataset: str | None = None
    validation_metrics: ModelMetrics | None = None
    test_metrics: ModelMetrics | None = None
    recommended_threshold: float | None = None
    trained_at: str | None = None
    loaded_at: datetime | None = None
    active_streams: int = 0


class PredictFrameRequest(BaseModel):
    camera_id: str = Field(min_length=1, max_length=64)
    frame: str = Field(max_length=720_000, description="data:image/jpeg|png|webp;base64,... (max 512 KB decoded)")
    threshold: float = Field(default=0.72, ge=0.5, le=0.99)


class PredictFrameResponse(BaseModel):
    mode: Literal["model", "demo"]
    status: Literal["no_model", "buffering", "predicted"]
    frames_buffered: int = 0
    sequence_length: int = 0
    label: Literal["Violence", "Non-Violence"] | None = None
    confidence: float | None = None
    violence_probability: float | None = None
    threshold: float
    should_alert: bool = False
    alert_suppressed: bool = False
    event_active: bool = False
    incident_id: str | None = None
    message: str


class SimulateRequest(BaseModel):
    camera_id: str = Field(min_length=1, max_length=64)
    scenario: Literal["violence", "non_violence"]
    threshold: float = Field(default=0.72, ge=0.5, le=0.99)


class SimulateResponse(BaseModel):
    mode: Literal["demo"] = "demo"
    label: Literal["Violence", "Non-Violence"]
    confidence: float
    threshold: float
    should_alert: bool
    alert_suppressed: bool
    event_active: bool
    incident_id: str | None = None
    note: str