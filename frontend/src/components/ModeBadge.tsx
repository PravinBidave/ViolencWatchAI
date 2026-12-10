import { BrainCircuit, Cpu } from "lucide-react";
import type { AIStatus } from "@/lib/types";

// Single visual source of truth for DEMO vs MODEL so the two are never confused.
export function ModeBadge({ status, testId, compact = false }: { status: AIStatus | undefined; testId: string; compact?: boolean }) {
  const model = status?.mode === "model";
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 ${model ? "border-emerald-400/30 bg-emerald-400/10 text-emerald-200" : "border-amber-400/30 bg-amber-400/10 text-amber-200"}`}
      data-testid={testId}
      data-mode={model ? "model" : "demo"}
    >
      {model ? <BrainCircuit className="h-3.5 w-3.5 text-emerald-300" /> : <Cpu className="h-3.5 w-3.5 text-amber-300" />}
      <span className="font-mono text-[10px] uppercase tracking-wider">{model ? (compact ? "Model" : "Model active") : "Demo mode"}</span>
    </span>
  );
}

export function SourceBadge({ source, testId }: { source: "model" | "demo" | "manual"; testId: string }) {
  const styles = {
    model: "border-emerald-400/30 text-emerald-300",
    demo: "border-amber-400/30 text-amber-300",
    manual: "border-slate-400/30 text-slate-300",
  }[source];
  return <span className={`inline-flex rounded border px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider ${styles}`} data-testid={testId}>{source}</span>;
}
