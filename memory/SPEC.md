# ViolenceWatch AI living spec

## Product
Premium dark security operations dashboard for webcam surveillance. Emergent-managed Clerk email/password sign-in, Mongo-backed operational data, and an embedded CNN+LSTM AI engine (`backend/ai_engine/`).

## AI modes (critical invariant)
- **MODEL mode** only while a validated, self-tested checkpoint is loaded (`backend/ai_engine/checkpoints/violence_cnn_lstm.pt` or `AI_MODEL_PATH`). A checkpoint must document its dataset, include validation metrics, load strictly and pass a forward-pass self-test.
- **DEMO MODE** otherwise (the current state: no trained weights exist yet). Webcam frames are still sent and validated, but `/api/ai/predict-frame` returns `status: "no_model"` with **no label**. Only `/api/ai/simulate` produces deterministic demo results (violence 0.91, non-violence 0.97 confidence), and incidents from it get `source: "demo"`.
- The UI shows the mode everywhere (header `ai-mode-banner`, dashboard notice, monitoring badge and overlay, Settings model panel). The demo simulation panel is hidden in MODEL mode.

## AI engine (`backend/ai_engine/`, documented in its README.md)
- `model.py` CNNLSTM: MobileNetV3-Small or ResNet-18 per-frame encoder, then an LSTM, then a linear head (Non-Violence, Violence).
- `prepare_dataset.py` (OpenCV uniform sampling + stratified sklearn split), `train.py`, `evaluate.py` (sklearn metrics), `package_checkpoint.py`, `checkpoint.py` (weights_only loading + validation), `inference.py` (per-camera rolling windows, stride 4, 3-window smoothing), `alerting.py` (one alert per continuous event + 30 s cooldown), `engine.py` (mode decision), `service.py` (standalone FastAPI with X-API-Key).
- Tests: `backend/tests/test_ai_engine.py` (synthetic videos in tmp; never writes the production checkpoint).

## Current flows
- Signed-out visitors land on `/sign-in`. Clerk owns sign-in, sign-up, verification and sessions.
- Live monitoring: Start stream (getUserMedia, with clear errors for denied, missing or busy cameras) samples JPEG frames (224px wide; 4 fps in MODEL mode, every 2 s in DEMO) and sends them to `/api/ai/predict-frame`. MODEL mode buffers 16 frames and then classifies. A rising-edge alert creates an incident with `source: "model"`; repeats are suppressed. Stop resets the camera session.
- Settings → AI model: status, architecture, dataset, val/test metrics, **Upload checkpoint** (`/api/ai/model/upload`, at most 300 MB, validated before it replaces anything) and **Reload**.
- Incidents and evidence show the source (`model` / `demo` / `manual`). Every incident is `human_review_required` and is acknowledged/resolved by a human.

## Real-time alerts (Socket.IO)
- Server: `backend/lib/realtime.py`, mounted at `/api/socket.io` (python-socketio, ASGI). A connection must send `auth: {token: <Clerk session JWT>}`. It is verified with Clerk JWKS and the user must be an admin; refused connections get `ConnectionRefusedError`. Admins join room `admins`.
- Events: `incident:new` (emitted from `record_incident`, so model, demo and manual incidents all push; suppressed duplicates never reach it) and `incident:updated` (after PATCH /incidents/{id}).
- Client: `src/lib/liveAlerts.tsx` (one socket per tab, mounted in App; a fresh token on every reconnect), `src/components/LiveAlertBanner.tsx` (fixed banner under the header: Acknowledge / View / Dismiss, "+N more", DEMO vs model wording), `src/lib/alarm.ts` (Web Audio three-pulse tone; audio is unlocked on the first user gesture).
- Header: `realtime-status` Live/Offline dot, `alert-sound-toggle` mute (persisted in localStorage `violencewatch.alerts.muted`), `alerts-button` bell with the unacknowledged count (navigates to /incidents), and a sidebar `sign-out-button`.
- Acknowledging in any tab broadcasts `incident:updated`, which clears the banner in every open dashboard.
- Desktop notifications (opt-in per browser, Settings → Alert channels; localStorage `violencewatch.alerts.desktop`): shown only when the tab is hidden or unfocused. `tag = incident_id`, so several tabs produce one OS notification. Critical severity stays until dismissed. Clicking it focuses the app and opens /incidents. It closes automatically when the incident is acknowledged anywhere. The permission is re-read on focus, and a blocked or unsupported state is shown. Some mobile browsers require a service worker; there the banner still shows.
- Single uvicorn process: in-memory rooms. Scaling to several workers would need a Redis/Mongo Socket.IO manager.

## Dashboard & analytics data (all DB-backed)
- `GET /api/dashboard` adds rolling-window counts: `incidents_last_7d/prev_7d`, `violence_last_7d/prev_7d`, `cameras_added_7d`. Trend labels are computed from them; a rise in violence is shown red.
- `GET /api/analytics`: `daily` = last 7 calendar days, `weekly` = last 8 Monday-start weeks, `monthly` = last 6 months. Buckets are cut in `APP_TZ` (default UTC, `lib/dates.py`). Severity and per-camera counts are all-time Mongo aggregations.
- The Dashboard "Incident activity" chart uses `analytics.daily` (all incidents and violence series), with empty and error states.

## Data model
- `users`: Clerk `user_id`, role, environment, created_at (atomic upsert). Preview fallback role is `admin`.
- `cameras`: id, camera_name, camera_type, location, status, created_at.
- `incidents`: incident_id, camera_id, camera_name, activity, confidence, severity, status, timestamp, evidence_url, human_review_required, source (missing in old docs means `demo`).
- `alerts`: incident_id, message, acknowledged, created_at.

## Roles and security
All `/api` data routes require a verified Clerk session plus `require_admin`. `/api/ai/health` is public. Frames are size-limited (512 KB), type-checked (JPEG/PNG/WebP, signature-checked) and dimension-checked. No facial recognition or identity tracking.

## Intentional boundaries
- No trained weights are shipped; the user will supply them later.
- Evidence capture (frame/clip storage) and email escalation are not built yet.
- The Settings "detection policy" inputs are not persisted yet.
