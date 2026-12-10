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
}

export interface DashboardStats {
  total_cameras: number;
  active_cameras: number;
  total_incidents: number;
  potential_violence_alerts: number;
  resolved_incidents: number;
  open_incidents: number;
}

export interface AnalyticsPoint { label: string; incidents: number; violence: number; non_violence: number }
export interface AnalyticsData {
  daily: AnalyticsPoint[];
  weekly: AnalyticsPoint[];
  monthly: AnalyticsPoint[];
  severity: Array<{ label: string; value: number }>;
  cameras: Array<{ label: string; value: number }>;
}

export interface AIStatus { mode: "demo"; model_name: string; trained_model_loaded: boolean; message: string }
export interface Prediction {
  mode: "demo";
  label: "Violence" | "Non-Violence";
  confidence: number;
  threshold: number;
  should_alert: boolean;
  frame_index: number;
  note: string;
}
export interface Me { user_id: string; email: string; role: string; environment: string }