import { useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { ClerkProvider, useAuth } from "@clerk/react";
import { dark } from "@clerk/ui/themes";
import { setAuthTokenProvider } from "@/lib/api";

const appearance = {
  theme: dark,
  variables: {
    colorPrimary: "#3B82F6",
    colorPrimaryForeground: "#F8FAFC",
    colorBackground: "#111827",
    colorForeground: "#F8FAFC",
    colorInput: "#0B1120",
    colorInputForeground: "#F8FAFC",
    colorBorder: "rgba(148, 163, 184, 0.24)",
    fontFamily: "Geist Variable, sans-serif",
    borderRadius: "0.75rem",
  },
  captcha: { theme: "dark" as const },
};

function AuthTokenBridge({ children }: { children: ReactNode }) {
  const { getToken } = useAuth();
  useEffect(() => {
    setAuthTokenProvider(() => getToken());
    return () => setAuthTokenProvider(null);
  }, [getToken]);
  return <>{children}</>;
}

export default function ClerkAuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const [config, setConfig] = useState<{ publishable_key: string; proxy_url?: string } | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async (attempt = 0): Promise<void> => {
      try {
        const response = await fetch("/api/clerk/config");
        const cfg = await response.json() as { enabled: boolean; publishable_key: string; proxy_url?: string };
        if (cfg.enabled) {
          if (!cancelled) setConfig(cfg);
          return;
        }
      } catch { /* keep retrying while the backend starts */ }
      if (cancelled) return;
      if (attempt >= 20) { setUnavailable(true); return; }
      window.setTimeout(() => void load(attempt + 1), 1500);
    };
    void load();
    return () => { cancelled = true; };
  }, []);

  if (unavailable) {
    return <div className="flex min-h-svh items-center justify-center bg-[#0B1120] p-6 text-slate-200" data-testid="auth-unavailable-state">Sign-in is unavailable right now. Refresh to try again.</div>;
  }
  if (!config) return <div className="min-h-svh bg-[#0B1120]" data-testid="auth-loading-state" />;

  return (
    <ClerkProvider
      publishableKey={config.publishable_key}
      proxyUrl={config.proxy_url || undefined}
      appearance={appearance}
      routerPush={(to) => navigate(to)}
      routerReplace={(to) => navigate(to, { replace: true })}
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
      signInFallbackRedirectUrl="/"
      signUpFallbackRedirectUrl="/"
      afterSignOutUrl="/sign-in"
    >
      <AuthTokenBridge>{children}</AuthTokenBridge>
    </ClerkProvider>
  );
}