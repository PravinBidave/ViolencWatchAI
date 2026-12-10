from datetime import datetime, timezone
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from lib.db import db
from lib.realtime import broadcast
from authz import require_admin
from models.domain import (
    AnalyticsData, AnalyticsPoint, Camera, CameraCreate, CameraUpdate, DashboardStats,
    Incident, IncidentCreate, IncidentUpdate,
)

router = APIRouter()


def clean(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


def severity_for(confidence: float) -> str:
    return "critical" if confidence >= 0.9 else "high" if confidence >= 0.8 else "medium"


async def record_incident(camera: dict, activity: str, confidence: float, source: str,
                          severity: str | None = None) -> Incident:
    """Single write path for incidents + their alert row. Every incident requires human review."""
    now = datetime.now(timezone.utc)
    incident = Incident(
        incident_id=f"INC-{now.strftime('%y%m%d')}-{uuid.uuid4().hex[-6:].upper()}",
        camera_id=camera["id"], camera_name=camera["camera_name"], activity=activity,
        confidence=round(float(confidence), 4), severity=severity or severity_for(confidence),
        status="new", timestamp=now, human_review_required=True, source=source,
    )
    await db.incidents.insert_one(incident.model_dump())
    origin = {"model": "AI model", "demo": "DEMO simulation"}.get(source, "manual report")
    await db.alerts.insert_one({"incident_id": incident.incident_id,
                                "message": f"Potential violence on {incident.camera_name} ({origin}) - review required",
                                "acknowledged": False, "created_at": now})
    await broadcast("incident:new", incident.model_dump(mode="json"))
    return incident


@router.get("/me")
async def get_me(member: dict = Depends(require_admin)):
    return {"user_id": member["user_id"], "email": member.get("email", "Operator"),
            "role": member["role"], "environment": member["env"]}


@router.get("/dashboard", response_model=DashboardStats)
async def dashboard(member: dict = Depends(require_admin)):
    total_cameras = await db.cameras.count_documents({})
    active_cameras = await db.cameras.count_documents({"status": "active"})
    total_incidents = await db.incidents.count_documents({})
    violence = await db.incidents.count_documents({"activity": "Violence"})
    resolved = await db.incidents.count_documents({"status": "resolved"})
    return DashboardStats(total_cameras=total_cameras, active_cameras=active_cameras,
                          total_incidents=total_incidents,
                          potential_violence_alerts=violence, resolved_incidents=resolved,
                          open_incidents=total_incidents - resolved)


@router.get("/cameras", response_model=list[Camera])
async def list_cameras(member: dict = Depends(require_admin)):
    docs = await db.cameras.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)
    if not docs:
        starter = Camera(camera_name="Laptop webcam", camera_type="webcam", location="Security desk",
                         status="offline", created_at=datetime.now(timezone.utc))
        await db.cameras.insert_one(starter.model_dump())
        docs = [starter.model_dump()]
    return [Camera(**doc) for doc in docs]


@router.post("/cameras", response_model=Camera)
async def create_camera(payload: CameraCreate, member: dict = Depends(require_admin)):
    camera = Camera(**payload.model_dump(), created_at=datetime.now(timezone.utc))
    await db.cameras.insert_one(camera.model_dump())
    return camera


@router.patch("/cameras/{camera_id}", response_model=Camera)
async def update_camera(camera_id: str, payload: CameraUpdate, member: dict = Depends(require_admin)):
    update = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update:
        doc = await db.cameras.find_one({"id": camera_id}, {"_id": 0})
    else:
        await db.cameras.update_one({"id": camera_id}, {"$set": update})
        doc = await db.cameras.find_one({"id": camera_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Camera not found")
    return Camera(**clean(doc))


@router.delete("/cameras/{camera_id}", status_code=204)
async def delete_camera(camera_id: str, member: dict = Depends(require_admin)):
    result = await db.cameras.delete_one({"id": camera_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Camera not found")


@router.get("/incidents", response_model=list[Incident])
async def list_incidents(status: str | None = Query(default=None), q: str | None = Query(default=None),
                         member: dict = Depends(require_admin)):
    query: dict = {}
    if status and status != "all":
        query["status"] = status
    if q:
        query["$or"] = [{"incident_id": {"$regex": q, "$options": "i"}},
                        {"camera_name": {"$regex": q, "$options": "i"}},
                        {"activity": {"$regex": q, "$options": "i"}}]
    docs = await db.incidents.find(query, {"_id": 0}).sort("timestamp", -1).to_list(250)
    return [Incident(**clean(doc)) for doc in docs]


@router.post("/incidents", response_model=Incident)
async def create_incident(payload: IncidentCreate, member: dict = Depends(require_admin)):
    camera = await db.cameras.find_one({"id": payload.camera_id}, {"_id": 0})
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return await record_incident(camera, payload.activity, payload.confidence, "manual", payload.severity)


@router.patch("/incidents/{incident_id}", response_model=Incident)
async def update_incident(incident_id: str, payload: IncidentUpdate, member: dict = Depends(require_admin)):
    update = {k: v for k, v in payload.model_dump().items() if v is not None}
    if update:
        await db.incidents.update_one({"incident_id": incident_id}, {"$set": update})
    doc = await db.incidents.find_one({"incident_id": incident_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Incident not found")
    updated = Incident(**clean(doc))
    if update:
        await broadcast("incident:updated", updated.model_dump(mode="json"))
    return updated


@router.get("/evidence", response_model=list[Incident])
async def list_evidence(member: dict = Depends(require_admin)):
    docs = await db.incidents.find({"activity": "Violence"}, {"_id": 0}).sort("timestamp", -1).to_list(100)
    return [Incident(**clean(doc)) for doc in docs]


@router.get("/analytics", response_model=AnalyticsData)
async def analytics(member: dict = Depends(require_admin)):
    all_docs = await db.incidents.find({}, {"_id": 0}).to_list(1000)
    now = datetime.now(timezone.utc)
    days = []
    for offset in range(6, -1, -1):
        day = (now.date()).fromordinal(now.date().toordinal() - offset)
        day_docs = [d for d in all_docs if d["timestamp"].date() == day]
        days.append(AnalyticsPoint(label=day.strftime("%a"), incidents=len(day_docs),
                                   violence=sum(d["activity"] == "Violence" for d in day_docs),
                                   non_violence=sum(d["activity"] == "Non-Violence" for d in day_docs)))
    severity = [{"label": label, "value": sum(d["severity"] == label for d in all_docs)}
                for label in ["critical", "high", "medium", "low"]]
    cameras = []
    for camera in await db.cameras.find({}, {"_id": 0}).to_list(100):
        cameras.append({"label": camera["camera_name"], "value": sum(d["camera_id"] == camera["id"] for d in all_docs)})
    return AnalyticsData(daily=days, weekly=days, monthly=days, severity=severity, cameras=cameras)