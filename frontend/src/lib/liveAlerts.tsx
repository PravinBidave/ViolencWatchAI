import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useAuth } from "@clerk/react";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { io } from "socket.io-client";
import { toast } from "sonner";
import { apiErrorMessage, apiPatch } from "@/lib/api";
import { playAlarm, primeAudio } from "@/lib/alarm";
import type { Incident } from "@/lib/types";

const MUTE_KEY = "violencewatch.alerts.muted";
const MAX_PENDING = 20;

interface LiveAlertsValue {
  alerts: Incident[]; // unacknowledged alerts received in this tab, newest first
  connected: boolean;
  muted: boolean;
  alarmCount: number; // how many times the tone has fired (exposed for UI/testing)
  toggleMute: () => void;
  dismiss: (incidentId: string) => void;
  acknowledge: (incident: Incident) => Promise<void>;
}

const LiveAlertsContext = createContext<LiveAlertsValue | null>(null);

function refreshIncidentViews(queryClient: QueryClient) {
  for (const key of ["incidents", "dashboard", "evidence", "analytics"]) void queryClient.invalidateQueries({ queryKey: [key] });
}

export function LiveAlertsProvider({ children }: { children: ReactNode }) {
  const { isSignedIn, getToken } = useAuth();
  const queryClient = useQueryClient();
  const [alerts, setAlerts] = useState<Incident[]>([]);
  const [connected, setConnected] = useState(false);
  const [muted, setMuted] = useState(() => localStorage.getItem(MUTE_KEY) === "1");
  const [alarmCount, setAlarmCount] = useState(0);
  const mutedRef = useRef(muted);
  const getTokenRef = useRef(getToken);
  getTokenRef.current = getToken;
  mutedRef.current = muted;

  useEffect(() => {
    window.addEventListener("pointerdown", primeAudio, { once: true });
    window.addEventListener("keydown", primeAudio, { once: true });
    return () => { window.removeEventListener("pointerdown", primeAudio); window.removeEventListener("keydown", primeAudio); };
  }, []);

  useEffect(() => {
    if (!isSignedIn) return;
    // A fresh Clerk token is fetched on every (re)connect attempt.
    const socket = io({ path: "/api/socket.io", auth: (cb) => { void getTokenRef.current().then((token) => cb({ token })); } });
    let retry: number | undefined;
    socket.on("connect", () => setConnected(true));
    socket.on("disconnect", () => setConnected(false));
    socket.on("connect_error", () => {
      setConnected(false);
      // a server-side refusal stops auto-reconnect; try again with a new token shortly
      if (!socket.active) retry = window.setTimeout(() => socket.connect(), 5000);
    });
    socket.on("incident:new", (incident: Incident) => {
      refreshIncidentViews(queryClient);
      if (incident.status !== "new") return;
      setAlerts((prev) => (prev.some((a) => a.incident_id === incident.incident_id) ? prev : [incident, ...prev].slice(0, MAX_PENDING)));
      if (!mutedRef.current) { playAlarm(); setAlarmCount((n) => n + 1); }
    });
    socket.on("incident:updated", (incident: Incident) => {
      refreshIncidentViews(queryClient);
      if (incident.status !== "new") setAlerts((prev) => prev.filter((a) => a.incident_id !== incident.incident_id));
    });
    return () => {
      window.clearTimeout(retry);
      socket.removeAllListeners();
      socket.disconnect();
      setConnected(false);
      setAlerts([]);
    };
  }, [isSignedIn, queryClient]);

  const toggleMute = useCallback(() => {
    setMuted((prev) => {
      const next = !prev;
      localStorage.setItem(MUTE_KEY, next ? "1" : "0");
      if (!next) primeAudio();
      return next;
    });
  }, []);

  const dismiss = useCallback((incidentId: string) => setAlerts((prev) => prev.filter((a) => a.incident_id !== incidentId)), []);

  const acknowledge = useCallback(async (incident: Incident) => {
    try {
      await apiPatch<Incident>(`/incidents/${incident.incident_id}`, { status: "acknowledged" });
      setAlerts((prev) => prev.filter((a) => a.incident_id !== incident.incident_id));
      refreshIncidentViews(queryClient);
      toast.success(`${incident.incident_id} acknowledged`);
    } catch (error) {
      toast.error(apiErrorMessage(error, "Could not acknowledge the incident"));
    }
  }, [queryClient]);

  const value = useMemo(() => ({ alerts, connected, muted, alarmCount, toggleMute, dismiss, acknowledge }),
    [alerts, connected, muted, alarmCount, toggleMute, dismiss, acknowledge]);
  return <LiveAlertsContext.Provider value={value}>{children}</LiveAlertsContext.Provider>;
}

export function useLiveAlerts(): LiveAlertsValue {
  const value = useContext(LiveAlertsContext);
  if (!value) throw new Error("useLiveAlerts must be used inside LiveAlertsProvider");
  return value;
}
