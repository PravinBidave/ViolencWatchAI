# ViolenceWatch AI — CNN+LSTM engine

Python module that trains, evaluates and serves the violence classifier. The web backend
embeds it under `/api/ai/*`; `service.py` runs the same engine as a standalone FastAPI app.

> **No trained weights ship with this project.** Until a valid checkpoint is loaded, the app
> runs in **DEMO MODE**: webcam frames are validated but never classified, and only the
> explicit "Simulate" buttons produce results. Those results are tagged `demo` everywhere.

## Architecture

```
webcam frames (4 fps) ─► centre-crop + resize (frame_size, default 112px) ─► rolling window of
sequence_length frames (default 16 ≈ 4 s) ─► CNN backbone per frame (MobileNetV3-Small 576-d or
ResNet-18 512-d, ImageNet-initialised) ─► LSTM (hidden 256) over the frame embeddings ─►
last hidden state ─► dropout + linear ─► softmax(Non-Violence, Violence)
```

- **Spatial**: the 2D CNN encodes the appearance of each frame.
- **Temporal**: the LSTM models how those embeddings change across the window. Motion and
  interaction patterns are what separate a fight from, say, a hug.
- **Live smoothing**: P(violence) is averaged over the last 3 windows. Inference runs every 4
  new frames once the window is full.
- **Duplicate suppression** (`alerting.py`): one alert per continuous event. An event ends
  after 2 non-violent windows, and a 30 s cooldown (`AI_ALERT_COOLDOWN_SECONDS`) blocks
  re-alerts from a flickering detection.
- **Per-camera sessions**: every camera has its own frame window and event state.

## Recommended datasets

| Dataset | Size | Notes |
|---|---|---|
| **RWF-2000** (Cheng et al., ICPR 2020) | 2,000 clips, 5 s, CCTV footage | Closest to surveillance use. Layout `train/Fight`, `train/NonFight`, `val/...` works as is. Request access from the authors; academic use only. |
| **Real Life Violence Situations** (Soliman et al., 2019) | 2,000 clips | Folders `Violence/`, `NonViolence/` work as is. Available on Kaggle. |
| **Hockey Fights** (Bermejo Nievas et al., 2011) | 1,000 clips | Move `fi*` into `Fight/` and `no*` into `NonFight/`. |

Check each dataset's licence before use, and record the dataset you used. Its name is
stored inside the checkpoint and shown in the app.

## Workflow (run from `/app/backend`)

```bash
pip install -r ai_engine/requirements.txt   # already installed in this environment

# 1. Preprocess: uniform frame sampling, resize, stratified 70/15/15 split -> .npy clips + manifest.json
python -m ai_engine.prepare_dataset --raw ai_engine/data/raw --out ai_engine/data/processed \
    --dataset-name "RWF-2000" --sequence-length 16 --frame-size 112

# 2. Train: AdamW + cosine LR, class-weighted loss, backbone frozen for the first 2 epochs,
#    early stopping on validation F1. Saves the best epoch, its metrics and an F1-optimal threshold.
python -m ai_engine.train --manifest ai_engine/data/processed/manifest.json \
    --backbone mobilenet_v3_small --epochs 25 --batch-size 8

# 3. Evaluate on the held-out test split (accuracy, precision, recall, F1, ROC-AUC, confusion matrix)
python -m ai_engine.evaluate --checkpoint ai_engine/checkpoints/violence_cnn_lstm.pt \
    --manifest ai_engine/data/processed/manifest.json --split test --output test_report.json
```

Training writes `ai_engine/checkpoints/violence_cnn_lstm.pt` plus a `.report.json` with the
per-epoch history. A GPU is strongly recommended. On CPU, use `--backbone mobilenet_v3_small`
and a small batch size.

## Activating a model

Do one of the following:

- **Settings → AI model → Upload checkpoint** in the app. The file is validated before it
  replaces anything.
- Copy the file to `ai_engine/checkpoints/violence_cnn_lstm.pt`, then press **Reload**
  (or `POST /api/ai/model/reload`).

A checkpoint is accepted only if it:

1. uses the ViolenceWatch format with class order `[Non-Violence, Violence]`;
2. documents its dataset and includes validation metrics;
3. loads strictly into the stored architecture; and
4. passes a forward-pass self-test.

Loading uses `torch.load(weights_only=True)`, so it never unpickles arbitrary code. Any
failure leaves the app in DEMO MODE and shows the reason.

**Weights trained elsewhere** (a raw `state_dict` from this `CNNLSTM` class) must be wrapped first:

```bash
python -m ai_engine.package_checkpoint --weights my.pth --dataset-name "RWF-2000" \
    --metrics my_metrics.json --backbone mobilenet_v3_small --sequence-length 16 --frame-size 112
```

## API

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /api/ai/health` | public | liveness + current mode |
| `GET /api/ai/model/status` | admin | mode, load error, architecture, dataset, val/test metrics |
| `POST /api/ai/model/reload` | admin | reload weights from disk |
| `POST /api/ai/model/upload` | admin | validate and install a checkpoint (≤ 300 MB) |
| `POST /api/ai/predict-frame` | admin | `{camera_id, frame: data-URL (JPEG/PNG/WebP ≤ 512 KB), threshold}` |
| `POST /api/ai/sessions/{camera_id}/reset` | admin | clear a camera's window and event state |
| `POST /api/ai/simulate` | admin | DEMO-only deterministic test signal |

The standalone service (`uvicorn ai_engine.service:app --port 8002`) exposes `/health`,
`/model/status`, `/model/reload` and `/predict-frame`. All of them except `/health` require
the `X-API-Key` header (`AI_ENGINE_API_KEY`).

Environment: `AI_MODEL_PATH` (checkpoint path), `AI_DEVICE` (`cpu`/`cuda`), `AI_ALERT_COOLDOWN_SECONDS`.

## Tests

`backend/tests/test_ai_engine.py` runs the full pipeline (prepare → train → evaluate → load →
stream inference) on tiny synthetic videos written to a temp folder. The tests prove the code
works, not that a model is accurate.

```bash
cd /app/backend && python -m pytest tests/test_ai_engine.py -n 0
```

## Ethics and safety

The model only classifies activity. It does no facial recognition and no identity tracking.
Every alert requires human review before an incident is confirmed. Report precision and recall
on held-out data, and test on footage that represents your own cameras before relying on the
model in a deployment.
