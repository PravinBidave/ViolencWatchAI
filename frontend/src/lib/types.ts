export interface Camera {
  id: string;
  camera_name: string;
  camera_type: "webcam" | "cctv";
  location: string;
  status: "active" | "offline" | "maintenance";
  created_at: string;
}

export interface Incident {
  id: string;
  incident_id: string;
  camera_id: string;
  camera_name: string;
  activity: "Violence" | "Non-Violence";
  confidence: number;
  severity: "low" | "medium" | "high" | "critical";
  status: "new" | "acknowledged" | "resolved";
  timestamp: string;
  evidence_url: string | null;
  human_review_required: boolean;
  source: "model" | "demo" | "manual";
}

export interface DashboardStats {
  total_cameras: number;
  active_cameras: number;
  total_incidents: number;
  potential_violence_alerts: number;
  resolved_incidents: number;
  open_incidents: number;
  incidents_last_7d: number;
  incidents_prev_7d: number;
  violence_last_7d: number;
  violence_prev_7d: number;
  cameras_added_7d: number;
}

export interface AnalyticsPoint { label: string; incidents: number; violence: number; non_violence: number }
export interface AnalyticsData {
  daily: AnalyticsPoint[];
  weekly: AnalyticsPoint[];
  monthly: AnalyticsPoint[];
  severity: Array<{ label: string; value: number }>;
  cameras: Array<{ label: string; value: number }>;
}

export interface ModelArchitecture {
  backbone: string;
  sequence_length: number;
  frame_size: number;
  hidden_size: number;
  lstm_layers: number;
  bidirectional: boolean;
}
export interface ModelMetrics {
  threshold: number | null;
  samples: number | null;
  accuracy: number | null;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  roc_auc: number | null;
  confusion_matrix: number[][] | null;
}
export interface AIStatus {
  mode: "model" | "demo";
  engine_available: boolean;
  trained_model_loaded: boolean;
  model_name: string;
  model_path: string;
  message: string;
  load_error: string | null;
  architecture: ModelArchitecture | null;
  dataset: string | null;
  validation_metrics: ModelMetrics | null;
  test_metrics: ModelMetrics | null;
  recommended_threshold: number | null;
  trained_at: string | null;
  loaded_at: string | null;
  active_streams: number;
}
export interface FramePrediction {
  mode: "model" | "demo";
  status: "no_model" | "buffering" | "predicted";
  frames_buffered: number;
  sequence_length: number;
  label: "Violence" | "Non-Violence" | null;
  confidence: number | null;
  violence_probability: number | null;
  threshold: number;
  should_alert: boolean;
  alert_suppressed: boolean;
  event_active: boolean;
  incident_id: string | null;
  message: string;
}
export interface SimulationResult {
  mode: "demo";
  label: "Violence" | "Non-Violence";
  confidence: number;
  threshold: number;
  should_alert: boolean;
  alert_suppressed: boolean;
  event_active: boolean;
  incident_id: string | null;
  note: string;
}
export interface Me { user_id: string; email: string; role: string; environment: string }