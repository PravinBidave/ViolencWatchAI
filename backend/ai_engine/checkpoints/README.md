# Model checkpoints

Place the trained checkpoint here as `violence_cnn_lstm.pt` (or upload it from **Settings → AI model**).

The backend only leaves DEMO MODE when this file:

1. is a ViolenceWatch checkpoint (`format_version`, `config`, `class_names`, `state_dict`),
2. documents its training dataset and carries validation metrics,
3. loads strictly into the configured CNN+LSTM architecture, and
4. passes a forward-pass self-test.

No checkpoint is shipped: until you provide one, live webcam frames are never classified.
