import { useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BrainCircuit, Loader2, RefreshCw, Upload } from "lucide-react";
import { toast } from "sonner";
import { apiErrorMessage, apiPost, apiUpload } from "@/lib/api";
import type { AIStatus, ModelMetrics } from "@/lib/types";
import { AI_STATUS_KEY, useAIStatus } from "@/lib/useAIStatus";
import { ModeBadge } from "@/components/ModeBadge";
import { Button } from "@/components/ui/button";

const pct = (value: number | null | undefined) => (value == null ? "--" : `${(value * 100).toFixed(1)}%`);

function MetricsBlock({ title, metrics, testId }: { title: string; metrics: ModelMetrics | null; testId: string }) {
  if (!metrics) return null;
  return (
    <div className="rounded-lg border border-white/10 bg-[#0B1120]/50 p-3" data-testid={testId}>
      <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-slate-500">{title} · n={metrics.samples ?? "--"}</p>
      <div className="grid grid-cols-2 gap-1 font-mono text-[11px] text-slate-300">
        <span>ACC {pct(metrics.accuracy)}</span><span>F1 {pct(metrics.f1)}</span>
        <span>PREC {pct(metrics.precision)}</span><span>REC {pct(metrics.recall)}</span>
        <span>AUC {pct(metrics.roc_auc)}</span><span>THR {pct(metrics.threshold)}</span>
      </div>
    </div>
  );
}

export function ModelPanel() {
  const queryClient = useQueryClient();
  const status = useAIStatus();
  const fileRef = useRef<HTMLInputElement>(null);
  const onStatus = (next: AIStatus) => {
    queryClient.setQueryData(AI_STATUS_KEY, next);
    if (next.mode === "model") toast.success("Trained model loaded - real detection is active");
    else toast.warning(next.load_error ?? "No valid model loaded - still in DEMO MODE");
  };
  const reload = useMutation({ mutationFn: () => apiPost<AIStatus>("/ai/model/reload"), onSuccess: onStatus,
    onError: (e) => toast.error(apiErrorMessage(e, "Reload failed")) });
  const upload = useMutation({
    mutationFn: (file: File) => { const form = new FormData(); form.append("file", file); return apiUpload<AIStatus>("/ai/model/upload", form); },
    onSuccess: onStatus,
    onError: (e) => toast.error(apiErrorMessage(e, "Checkpoint rejected")),
    onSettled: () => { if (fileRef.current) fileRef.current.value = ""; },
  });
  const data = status.data;
  const busy = reload.isPending || upload.isPending;

  return (
    <div className="rounded-xl border border-white/10 bg-[#1E293B] p-5" data-testid="model-panel">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <BrainCircuit className="h-4 w-4 text-cyan-300" />
          <div>
            <p className="text-sm font-medium text-slate-100" data-testid="settings-model-title">AI model</p>
            <p className="text-[11px] text-slate-500" data-testid="settings-model-name">{data?.model_name ?? "Checking engine..."}</p>
          </div>
        </div>
        <ModeBadge status={data} testId="settings-model-status" compact />
      </div>
      <p className="text-xs leading-5 text-slate-400" data-testid="settings-model-copy">{status.isError ? "AI engine status unavailable." : data?.message}</p>
      {data?.load_error && <p className="mt-2 break-all rounded border border-amber-400/15 bg-amber-400/[0.05] p-2 font-mono text-[10px] text-amber-200/80" data-testid="settings-model-error">{data.load_error}</p>}
      {data?.mode === "model" && (
        <div className="mt-4 space-y-3">
          <div className="grid grid-cols-2 gap-1 font-mono text-[10px] text-slate-400" data-testid="settings-model-architecture">
            <span>CNN {data.architecture?.backbone}</span><span>LSTM {data.architecture?.hidden_size}×{data.architecture?.lstm_layers}</span>
            <span>WINDOW {data.architecture?.sequence_length} frames</span><span>INPUT {data.architecture?.frame_size}px</span>
            <span className="col-span-2">DATASET {data.dataset}</span>
          </div>
          <MetricsBlock title="Validation" metrics={data.validation_metrics} testId="settings-model-val-metrics" />
          <MetricsBlock title="Held-out test" metrics={data.test_metrics} testId="settings-model-test-metrics" />
        </div>
      )}
      <input ref={fileRef} type="file" accept=".pt,.pth" className="hidden" data-testid="model-upload-input"
        onChange={(event) => { const file = event.target.files?.[0]; if (file) upload.mutate(file); }} />
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => fileRef.current?.click()} disabled={busy} className="gap-2 bg-blue-500 text-white hover:bg-blue-600" data-testid="model-upload-button">
          {upload.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}Upload checkpoint
        </Button>
        <Button variant="outline" onClick={() => reload.mutate()} disabled={busy} className="gap-2 border-white/10 bg-transparent text-slate-300 hover:bg-white/10 hover:text-white" data-testid="model-reload-button">
          <RefreshCw className={`h-3.5 w-3.5 ${reload.isPending ? "animate-spin" : ""}`} />Reload
        </Button>
      </div>
      <p className="mt-3 text-[10px] leading-4 text-slate-600" data-testid="settings-model-help">Checkpoints from <span className="font-mono">python -m ai_engine.train</span> (max 300 MB). Files are fully validated and self-tested before they replace anything; an invalid file keeps the current mode.</p>
    </div>
  );
}
