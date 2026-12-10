import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useAuth } from "@clerk/react";
import { useNavigate } from "react-router-dom";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { io } from "socket.io-client";
import { toast } from "sonner";
import { apiErrorMessage, apiPatch } from "@/lib/api";
import { playAlarm, primeAudio } from "@/lib/alarm";
import type { Incident } from "@/lib/types";

const MUTE_KEY = "violencewatch.alerts.muted";
const DESKTOP_KEY = "violencewatch.alerts.desktop";
const MAX_PENDING = 20;

export type DesktopPermission = NotificationPermission | "unsupported";
const desktopSupported = () => typeof window !== "undefined" && "Notification" in window;
const currentPermission = (): DesktopPermission => (desktopSupported() ? Notification.permission : "unsupported");

interface LiveAlertsValue {
  alerts: Incident[]; // unacknowledged alerts received in this tab, newest first
  connected: boolean;
  muted: boolean;
  alarmCount: number; // how many times the tone has fired (exposed for UI/testing)
  desktopEnabled: boolean; // user opted in AND the browser granted permission
  desktopPermission: DesktopPermission;
  toggleMute: () => void;
  enableDesktop: () => Promise<void>;
  disableDesktop: () => void;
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
  const [desktopOptIn, setDesktopOptIn] = useState(() => localStorage.getItem(DESKTOP_KEY) === "1");
  const [desktopPermission, setDesktopPermission] = useState<DesktopPermission>(currentPermission);
  const desktopEnabled = desktopOptIn && desktopPermission === "granted";
  const navigate = useNavigate();
  const navigateRef = useRef(navigate);
  navigateRef.current = navigate;
  const desktopRef = useRef(desktopEnabled);
  desktopRef.current = desktopEnabled;
  const openNotifications = useRef(new Map<string, Notification>());
  const mutedRef = useRef(muted);
  const getTokenRef = useRef(getToken);
  getTokenRef.current = getToken;
  mutedRef.current = muted;

  // The user can change the permission in browser settings at any time; re-read it on focus.
  useEffect(() => {
    const sync = () => setDesktopPermission(currentPermission());
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", sync);
    return () => { window.removeEventListener("focus", sync); document.removeEventListener("visibilitychange", sync); };
  }, []);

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
      // System notification only when this tab is in the background (hidden or not focused).
      if (desktopRef.current && (document.hidden || !document.hasFocus())) {
        try {
          const notification = new Notification(incident.source === "demo" ? "DEMO alert - simulated violence signal" : "Potential violence detected", {
            body: `${incident.camera_name} · ${Math.round(incident.confidence * 100)}% · ${incident.severity}\n${incident.incident_id} - human review required`,
            tag: incident.incident_id, // several open tabs -> the OS shows a single notification
            requireInteraction: incident.severity === "critical",
            icon: "/favicon-32x32.png",
            silent: mutedRef.current,
          });
          notification.onclick = () => { window.focus(); navigateRef.current("/incidents"); notification.close(); };
          notification.onclose = () => openNotifications.current.delete(incident.incident_id);
          openNotifications.current.set(incident.incident_id, notification);
        } catch {
          // Some platforms (e.g. Android Chrome) only allow notifications from a service worker; the banner still shows.
        }
      }
    });
    socket.on("incident:updated", (incident: Incident) => {
      refreshIncidentViews(queryClient);
      if (incident.status !== "new") {
        setAlerts((prev) => prev.filter((a) => a.incident_id !== incident.incident_id));
        openNotifications.current.get(incident.incident_id)?.close(); // acknowledged elsewhere -> clear it here too
      }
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

  // Must run from a click: browsers only show the permission prompt for a user gesture.
  const enableDesktop = useCallback(async () => {
    if (!desktopSupported()) { toast.error("This browser does not support desktop notifications."); return; }
    const permission = Notification.permission === "default" ? await Notification.requestPermission() : Notification.permission;
    setDesktopPermission(permission);
    if (permission !== "granted") {
      toast.error("Notifications are blocked for this site. Allow them in your browser's site settings, then try again.");
      return;
    }
    localStorage.setItem(DESKTOP_KEY, "1");
    setDesktopOptIn(true);
    toast.success("Desktop notifications on - you'll be alerted while this tab is in the background");
  }, []);

  const disableDesktop = useCallback(() => {
    localStorage.setItem(DESKTOP_KEY, "0");
    setDesktopOptIn(false);
  }, []);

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

  const value = useMemo(() => ({ alerts, connected, muted, alarmCount, desktopEnabled, desktopPermission, toggleMute, enableDesktop, disableDesktop, dismiss, acknowledge }),
    [alerts, connected, muted, alarmCount, desktopEnabled, desktopPermission, toggleMute, enableDesktop, disableDesktop, dismiss, acknowledge]);
  return <LiveAlertsContext.Provider value={value}>{children}</LiveAlertsContext.Provider>;
}

export function useLiveAlerts(): LiveAlertsValue {
  const value = useContext(LiveAlertsContext);
  if (!value) throw new Error("useLiveAlerts must be used inside LiveAlertsProvider");
  return value;
}
