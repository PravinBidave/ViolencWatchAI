import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, BrainCircuit, Camera, CircleStop, Gauge, Layers, Play, ScanLine, ShieldAlert, Video, Wifi } from "lucide-react";
import { toast } from "sonner";
import { ApiError, apiErrorMessage, apiGet, apiPatch, apiPost } from "@/lib/api";
import type { Camera as CameraType, FramePrediction, SimulationResult } from "@/lib/types";
import { useAIStatus } from "@/lib/useAIStatus";
import { AppShell, SectionHeading } from "@/components/AppShell";
import { ModeBadge } from "@/components/ModeBadge";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";

const MODEL_INTERVAL_MS = 250; // 4 fps sampling -> 16-frame window covers ~4 s of motion
const DEMO_INTERVAL_MS = 2000; // demo: heartbeat only, frames are validated but never classified
const FRAME_WIDTH = 224;

function cameraErrorMessage(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError") return "Camera permission was denied. Allow camera access in your browser and try again.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "No camera was found on this device.";
  if (name === "NotReadableError") return "The camera is in use by another application.";
  return "The camera stream is unavailable.";
}

const pct = (value: number | null | undefined) => (value == null ? "--" : `${Math.round(value * 100)}%`);

export default function Monitoring() {
  const queryClient = useQueryClient();
  const cameras = useQuery({ queryKey: ["cameras"], queryFn: () => apiGet<CameraType[]>("/cameras"), retry: false });
  const aiStatus = useAIStatus();
  const modelMode = aiStatus.data?.mode === "model";
  const [cameraId, setCameraId] = useState("");
  const [active, setActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [threshold, setThreshold] = useState(0.72);
  const [live, setLive] = useState<FramePrediction | null>(null);
  const [framesSent, setFramesSent] = useState(0);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [simResult, setSimResult] = useState<SimulationResult | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const inFlight = useRef(false);

  const refreshIncidentViews = () => {
    void queryClient.invalidateQueries({ queryKey: ["incidents"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    void queryClient.invalidateQueries({ queryKey: ["evidence"] });
  };

  useEffect(() => { if (!cameraId && cameras.data?.[0]) setCameraId(cameras.data[0].id); }, [cameraId, cameras.data]);
  useEffect(() => () => { streamRef.current?.getTracks().forEach((track) => track.stop()); }, []);

  // Sample frames from the live <video> and send them to the backend while streaming.
  useEffect(() => {
    if (!active || !cameraId) return;
    const sendFrame = async () => {
      const video = videoRef.current;
      if (!video || video.readyState < 2 || !video.videoWidth || inFlight.current) return;
      const canvas = canvasRef.current ?? (canvasRef.current = document.createElement("canvas"));
      canvas.width = FRAME_WIDTH;
      canvas.height = Math.round((video.videoHeight / video.videoWidth) * FRAME_WIDTH);
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const frame = canvas.toDataURL("image/jpeg", 0.7);
      inFlight.current = true;
      const started = performance.now();
      try {
        const result = await apiPost<FramePrediction>("/ai/predict-frame", { camera_id: cameraId, frame, threshold });
        setLatencyMs(Math.round(performance.now() - started));
        setLive(result);
        setFramesSent((n) => n + 1);
        if (result.incident_id) {
          refreshIncidentViews();
          toast.error(`Potential violence detected - ${result.incident_id} queued for human review`);
        }
      } catch (error) {
        if (error instanceof ApiError && error.status === 422) setCameraError(apiErrorMessage(error, "A frame was rejected."));
      } finally {
        inFlight.current = false;
      }
    };
    const timer = window.setInterval(() => void sendFrame(), modelMode ? MODEL_INTERVAL_MS : DEMO_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [active, cameraId, threshold, modelMode]); // eslint-disable-line react-hooks/exhaustive-deps

  const setCameraStatus = async (status: CameraType["status"]) => {
    if (!cameraId) return;
    await apiPatch(`/cameras/${cameraId}`, { status }).catch(() => undefined);
    void queryClient.invalidateQueries({ queryKey: ["cameras"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const stop = async (reason?: string) => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setActive(false);
    setLive(null);
    if (cameraId) await apiPost(`/ai/sessions/${cameraId}/reset`).catch(() => undefined);
    await setCameraStatus("offline");
    if (reason) setCameraError(reason); else toast("Monitoring stopped");
  };

  const start = async () => {
    setCameraError(null);
    if (!cameraId) { setCameraError("Add or select a camera before starting the stream."); return; }
    if (!navigator.mediaDevices?.getUserMedia) { setCameraError("This browser does not support camera access (a secure HTTPS page is required)."); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 } }, audio: false });
      streamRef.current = stream;
      stream.getVideoTracks()[0]?.addEventListener("ended", () => void stop("The camera stream ended unexpectedly."));
      if (videoRef.current) videoRef.current.srcObject = stream;
      setFramesSent(0);
      setLive(null);
      setActive(true);
      await setCameraStatus("active");
      toast.success("Webcam monitoring started");
    } catch (error) {
      const message = cameraErrorMessage(error);
      setCameraError(message);
      toast.error(message);
    }
  };

  const simulate = useMutation({
    mutationFn: (scenario: "violence" | "non_violence") => apiPost<SimulationResult>("/ai/simulate", { camera_id: cameraId, scenario, threshold }),
    onSuccess: (result) => {
      setSimResult(result);
      if (result.incident_id) { refreshIncidentViews(); toast.success(`DEMO alert ${result.incident_id} added to the review queue`); }
      else if (result.alert_suppressed) toast("Duplicate alert suppressed - same continuous event (cooldown active)");
    },
    onError: (error) => toast.error(apiErrorMessage(error, "Simulation failed")),
  });

  const selected = cameras.data?.find((camera) => camera.id === cameraId);
  const violent = live?.status === "predicted" && live.label === "Violence";
  const overlay = !active ? null : !modelMode || live?.status === "no_model"
    ? { text: "DEMO - NOT CLASSIFIED", cls: "bg-amber-500/90 text-black" }
    : live?.status === "predicted"
      ? { text: `MODEL - ${live.label?.toUpperCase()} ${pct(live.confidence)}`, cls: violent ? "bg-red-500 text-white" : "bg-emerald-500 text-white" }
      : { text: `MODEL - BUFFERING ${live?.frames_buffered ?? 0}/${live?.sequence_length || aiStatus.data?.architecture?.sequence_length || "-"}`, cls: "bg-blue-500 text-white" };

  return (
    <AppShell>
      <SectionHeading eyebrow="Live operations" title="Live monitoring" description="Stream the browser webcam to the CNN+LSTM engine and review every signal with a human in the loop." action={<ModeBadge status={aiStatus.data} testId="monitoring-mode-badge" />} />
      {cameraError && (
        <div className="mb-6 flex items-start gap-3 rounded-xl border border-red-400/25 bg-red-500/[0.07] p-4" data-testid="camera-error-banner">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-300" />
          <p className="text-xs leading-5 text-red-100/90" data-testid="camera-error-message">{cameraError}</p>
        </div>
      )}
      <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="overflow-hidden rounded-xl border border-white/10 bg-[#1E293B] lg:col-span-8">
          <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
            <div className="flex items-center gap-3">
              <span className={`flex h-8 w-8 items-center justify-center rounded-lg ${active ? "bg-red-500/15 text-red-300" : "bg-blue-500/15 text-blue-300"}`}><Video className="h-4 w-4" /></span>
              <div>
                <p className="text-sm font-medium text-slate-100" data-testid="webcam-panel-title">Laptop webcam feed</p>
                <p className="text-[11px] text-slate-500" data-testid="webcam-panel-camera">{selected?.camera_name ?? "No camera selected"} · {selected?.location ?? "Connect a camera"}</p>
              </div>
            </div>
            <span className={`flex items-center gap-2 text-[10px] font-mono uppercase ${active ? "text-red-300" : cameraError ? "text-red-400" : "text-slate-500"}`} data-testid="webcam-connection-status">
              <span className={`h-1.5 w-1.5 rounded-full ${active ? "animate-pulse bg-red-400" : cameraError ? "bg-red-500" : "bg-slate-600"}`} />
              {active ? "Connected / live" : cameraError ? "Unavailable" : "Standby"}
            </span>
          </div>
          <div className="relative aspect-video bg-[#080d18]" data-testid="webcam-preview">
            <video ref={videoRef} autoPlay muted playsInline className={`h-full w-full object-cover ${active ? "opacity-100" : "opacity-0"}`} data-testid="webcam-video" />
            {!active && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 text-center">
                <div className="flex h-14 w-14 items-center justify-center rounded-full border border-white/10 bg-white/[0.03] text-slate-600"><Camera className="h-6 w-6" /></div>
                <p className="text-xs text-slate-500" data-testid="webcam-empty-state">Start the webcam to begin monitoring</p>
              </div>
            )}
            {active && overlay && (
              <>
                <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(rgba(6,182,212,0.03)_1px,transparent_1px)] bg-[length:100%_4px]" data-testid="webcam-scanline" />
                <div className={`pointer-events-none absolute inset-0 border-2 transition-colors duration-300 ${violent ? "border-red-500/80 shadow-[inset_0_0_40px_rgba(239,68,68,.25)]" : "border-transparent"}`} data-testid="webcam-alert-frame" />
                <span className={`absolute left-3 top-3 rounded px-2 py-1 font-mono text-[10px] ${overlay.cls}`} data-testid="prediction-overlay-label">{overlay.text}</span>
              </>
            )}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/10 px-5 py-4">
            <div className="flex items-center gap-3">
              <Button onClick={() => void start()} disabled={active} className="gap-2 bg-blue-500 text-white hover:bg-blue-600" data-testid="start-webcam-button"><Play className="h-3.5 w-3.5" />Start stream</Button>
              <Button variant="outline" onClick={() => void stop()} disabled={!active} className="gap-2 border-white/10 bg-transparent text-slate-300 hover:bg-white/10 hover:text-white" data-testid="stop-webcam-button"><CircleStop className="h-3.5 w-3.5" />Stop stream</Button>
            </div>
            <div className="flex items-center gap-4 font-mono text-[10px] text-slate-500">
              <span data-testid="webcam-sample-rate">SAMPLING {active ? `${1000 / (modelMode ? MODEL_INTERVAL_MS : DEMO_INTERVAL_MS)} fps` : "--"}</span>
              <span data-testid="webcam-frames-sent">FRAMES {framesSent}</span>
              <span data-testid="webcam-latency-readout">LATENCY {active && latencyMs != null ? `${latencyMs}ms` : "--"}</span>
            </div>
          </div>
        </div>

        <div className="space-y-6 lg:col-span-4">
          <div className="rounded-xl border border-white/10 bg-[#1E293B] p-5">
            <div className="mb-4 flex items-center justify-between gap-3">
              <div>
                <p className="text-sm font-medium text-slate-100" data-testid="ai-status-title">Classifier status</p>
                <p className="mt-1 text-[11px] text-slate-500" data-testid="ai-status-model">{aiStatus.data?.model_name ?? "Loading engine status..."}</p>
              </div>
              <ModeBadge status={aiStatus.data} testId="ai-status-mode" compact />
            </div>
            <div className={`rounded-lg border p-3 ${modelMode ? "border-emerald-400/15 bg-emerald-400/[0.05]" : "border-amber-400/15 bg-amber-400/[0.06]"}`}>
              <p className={`text-xs leading-5 ${modelMode ? "text-emerald-100/80" : "text-amber-100/80"}`} data-testid="ai-status-message">{aiStatus.isError ? "AI engine status unavailable - treating as DEMO MODE." : aiStatus.data?.message ?? "Checking AI engine..."}</p>
              {!modelMode && aiStatus.data?.load_error && <p className="mt-2 break-all font-mono text-[10px] text-amber-200/60" data-testid="ai-status-load-error">{aiStatus.data.load_error}</p>}
            </div>
            {modelMode && aiStatus.data?.architecture && (
              <div className="mt-4 grid grid-cols-2 gap-2 font-mono text-[10px] text-slate-400" data-testid="ai-status-architecture">
                <span>CNN {aiStatus.data.architecture.backbone}</span>
                <span>WINDOW {aiStatus.data.architecture.sequence_length}f</span>
                <span>DATASET {aiStatus.data.dataset}</span>
                <span>TEST F1 {pct(aiStatus.data.test_metrics?.f1)}</span>
              </div>
            )}
            <div className="mt-5 space-y-4">
              <label className="block">
                <span className="mb-2 block text-[10px] font-mono uppercase tracking-wider text-slate-500" data-testid="camera-selector-label">Camera source</span>
                <select value={cameraId} onChange={(event) => setCameraId(event.target.value)} disabled={active} className="h-9 w-full rounded-lg border border-white/10 bg-[#0B1120] px-3 text-xs text-slate-200 outline-none focus:border-blue-400 disabled:opacity-60" data-testid="monitoring-camera-select">
                  <option value="">Select camera</option>
                  {(cameras.data ?? []).map((camera) => <option key={camera.id} value={camera.id}>{camera.camera_name}</option>)}
                </select>
              </label>
              <label className="block">
                <span className="mb-2 flex justify-between text-[10px] font-mono uppercase tracking-wider text-slate-500"><span data-testid="threshold-label">Alert threshold</span><span className="text-blue-300" data-testid="threshold-value">{Math.round(threshold * 100)}%</span></span>
                <Input type="range" min="0.5" max="0.99" step="0.01" value={threshold} onChange={(event) => setThreshold(Number(event.target.value))} className="h-2 cursor-pointer border-0 p-0 accent-blue-500" data-testid="threshold-slider" />
                {aiStatus.data?.recommended_threshold != null && <span className="mt-1 block text-[10px] text-slate-500" data-testid="threshold-recommended">Model's F1-optimal threshold: {pct(aiStatus.data.recommended_threshold)}</span>}
              </label>
            </div>
          </div>

          {!modelMode && (
            <div className="rounded-xl border border-amber-400/20 bg-[#1E293B] p-5" data-testid="simulation-panel">
              <div className="mb-3 flex items-center gap-2"><ScanLine className="h-4 w-4 text-amber-300" /><p className="text-sm font-medium text-slate-100" data-testid="simulation-controls-title">Demo simulation</p></div>
              <p className="mb-4 text-xs leading-5 text-slate-500" data-testid="simulation-controls-description">Deterministic test signals for exercising the alert and review workflow. They are never derived from the camera and are tagged DEMO everywhere.</p>
              <div className="grid grid-cols-1 gap-2">
                <Button variant="outline" onClick={() => simulate.mutate("violence")} disabled={!cameraId || simulate.isPending} className="justify-start gap-2 border-red-400/20 bg-red-400/[0.04] text-red-200 hover:bg-red-500/15 hover:text-red-100" data-testid="simulate-violence-button"><ShieldAlert className="h-4 w-4" />Simulate violence signal</Button>
                <Button variant="outline" onClick={() => simulate.mutate("non_violence")} disabled={!cameraId || simulate.isPending} className="justify-start gap-2 border-emerald-400/20 bg-emerald-400/[0.04] text-emerald-200 hover:bg-emerald-500/15 hover:text-emerald-100" data-testid="simulate-safe-button"><Wifi className="h-4 w-4" />Simulate non-violence signal</Button>
              </div>
              {simResult && (
                <div className="mt-4 rounded-lg border border-amber-400/15 bg-black/10 p-3" data-testid="simulation-result">
                  <p className="font-mono text-[10px] uppercase text-amber-300" data-testid="simulation-result-label">DEMO · {simResult.label} · {pct(simResult.confidence)}</p>
                  <p className="mt-1 text-[11px] text-slate-400" data-testid="simulation-result-outcome">{simResult.incident_id ? `Alert ${simResult.incident_id} queued for review` : simResult.alert_suppressed ? "Duplicate suppressed (same continuous event)" : "No alert raised"}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-white/10 bg-[#1E293B] p-5 lg:col-span-2">
          <div className="mb-4 flex items-center gap-2"><Gauge className="h-4 w-4 text-blue-300" /><p className="text-sm font-medium text-slate-100" data-testid="prediction-output-title">Live model output</p></div>
          {!active && <p className="text-xs text-slate-500" data-testid="prediction-empty">Start the stream to send sampled frames to the AI engine.</p>}
          {active && (!live || live.status === "no_model") && (
            <div className="flex items-start gap-3 rounded-lg border border-amber-400/15 bg-amber-400/[0.05] p-4" data-testid="prediction-demo-state">
              <Layers className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
              <div>
                <p className="text-sm font-medium text-amber-100" data-testid="prediction-demo-title">Frames received - not classified</p>
                <p className="mt-1 text-xs leading-5 text-amber-100/60" data-testid="prediction-demo-copy">{framesSent} frame(s) validated by the backend. No trained CNN+LSTM weights are loaded, so no label is produced. Upload a checkpoint in Settings to enable real detection.</p>
              </div>
            </div>
          )}
          {active && live?.status === "buffering" && (
            <div data-testid="prediction-buffering">
              <p className="text-xs text-slate-300" data-testid="prediction-buffering-copy">{live.message}</p>
              <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/5"><div className="h-full rounded-full bg-blue-500 transition-[width] duration-200" style={{ width: `${(live.frames_buffered / Math.max(live.sequence_length, 1)) * 100}%` }} /></div>
            </div>
          )}
          {active && live?.status === "predicted" && (
            <div className="flex flex-wrap items-center gap-4">
              <div className={`rounded-lg px-4 py-3 ${violent ? "bg-red-500/10 text-red-200" : "bg-emerald-500/10 text-emerald-200"}`} data-testid="prediction-result">
                <p className="flex items-center gap-2 text-lg font-semibold" data-testid="prediction-label"><BrainCircuit className="h-4 w-4" />{live.label}</p>
                <p className="mt-1 font-mono text-xs" data-testid="prediction-confidence">{pct(live.confidence)} confidence · P(violence) {pct(live.violence_probability)}</p>
              </div>
              <div className="space-y-1 text-xs text-slate-400">
                <p data-testid="prediction-event-state">Event: {live.event_active ? <span className="text-red-300">active</span> : "none"}</p>
                <p data-testid="prediction-message">{live.message}</p>
              </div>
            </div>
          )}
        </div>
        <div className="rounded-xl border border-white/10 bg-[#1E293B] p-5">
          <p className="text-sm font-medium text-slate-100" data-testid="monitoring-safety-title">Safety gate</p>
          <p className="mt-2 text-xs leading-5 text-slate-500" data-testid="monitoring-safety-copy">One alert per continuous event; repeats are suppressed during the cooldown. Every alert is marked for human review and nothing is confirmed automatically. No facial recognition or identity tracking.</p>
          <div className="mt-4 flex items-center gap-2" data-testid="monitoring-safety-status"><Badge variant="outline" className="border-emerald-400/25 text-emerald-300">Review required</Badge></div>
        </div>
      </div>
    </AppShell>
  );
}
