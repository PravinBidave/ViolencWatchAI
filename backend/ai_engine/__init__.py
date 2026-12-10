"""ViolenceWatch AI engine: CNN (spatial) + LSTM (temporal) violence classifier.

Modules
-------
config            ModelConfig + class names (single source of truth for the architecture)
model             CNNLSTM network (torchvision backbone -> LSTM -> linear head)
preprocessing     OpenCV frame/video decoding, validation and normalisation (no torch)
prepare_dataset   raw videos -> fixed-length clip arrays + stratified split manifest
dataset           torch Dataset over the prepared manifest
train             training CLI (writes a self-describing checkpoint)
evaluate          scikit-learn metrics + evaluation CLI
checkpoint        save/load/validate checkpoints (load always runs a self-test)
package_checkpoint  wrap externally trained weights into a valid checkpoint
alerting          duplicate-alert suppression for continuous events (pure python)
inference         ViolenceDetector + per-camera StreamManager
engine            EngineState: model loading, DEMO/MODEL mode decision, status
service           optional standalone FastAPI service (/health, /predict-frame, /model/status)

Torch is imported lazily so the web backend keeps running (in DEMO MODE) when it is absent.
"""
