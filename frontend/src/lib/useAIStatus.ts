import { useQuery } from "@tanstack/react-query";
import { apiGet } from "@/lib/api";
import type { AIStatus } from "@/lib/types";

export const AI_STATUS_KEY = ["ai-status"] as const;

// One cached status for every screen; refreshes so a newly loaded model shows up without a reload.
export function useAIStatus() {
  return useQuery({
    queryKey: AI_STATUS_KEY,
    queryFn: () => apiGet<AIStatus>("/ai/model/status"),
    retry: false,
    refetchInterval: 30_000,
  });
}
