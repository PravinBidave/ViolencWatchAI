# ViolenceWatch AI living spec

## Product
Premium dark security operations dashboard for webcam surveillance. The MVP uses Emergent-managed Clerk email/password sign-in and Mongo-backed operational data.

## Current flows
- Signed-out visitors land on `/sign-in`; Clerk owns sign-in, sign-up, verification, password recovery, and session lifecycle.
- Signed-in operators can view the command center, manage cameras, monitor the browser webcam, run explicit deterministic DEMO MODE simulations, create human-review incidents, acknowledge/resolve incidents, view evidence references, and inspect analytics/settings/profile.
- Live monitoring uses browser `getUserMedia` when permitted. The `/api/ai/predict-frame` endpoint is an explicit deterministic simulator until trained CNN+LSTM weights are supplied.
- Violence simulations create Mongo-backed incidents and alerts; every incident is marked `human_review_required` and is not auto-confirmed.

## Data model
- `users`: Clerk `user_id`, role, environment, created_at. Single-operator MVP fallback defaults authenticated users to `admin`; configure `ADMIN_EMAIL` before a multi-user production deployment.
- `cameras`: id, camera_name, camera_type, location, status, created_at.
- `incidents`: incident_id, camera_id, camera_name, activity, confidence, severity, status, timestamp, evidence_url, human_review_required.
- `alerts`: incident_id, message, acknowledged, created_at.

## Roles and security
Clerk manages identity. Protected FastAPI routes require a verified Clerk session and an app user role. Server-side `require_admin` gates operational data and mutations. No facial recognition or identity tracking is implemented.

## Intentional MVP boundaries
- **DEMO MODE** is always visible. No trained model, random prediction, fake evidence file, Socket.IO server, or email escalation is claimed as operational.
- Evidence gallery displays incident references and simulated-frame placeholders; it does not store webcam frames.
- Analytics is backed by incident data; charts are empty-safe when no incidents exist.