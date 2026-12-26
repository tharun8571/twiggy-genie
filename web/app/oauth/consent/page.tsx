"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ShieldCheck, Sparkles, AlertCircle, CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { API_BASE, apiFetch, tryRefreshToken } from "@/lib/api";

interface AuthorizationDetails {
  authorization_id?: string;
  client?: {
    id?: string;
    name?: string;
    uri?: string;
    redirect_uris?: string[];
  };
  client_name?: string;
  redirect_url?: string;
  redirect_uri?: string;
  scope?: string;
  scopes?: string[];
  user_email?: string;
}

function isSafeRedirectUrl(url: string | undefined): url is string {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function ConsentContent() {
  const searchParams = useSearchParams();
  const authorizationId = searchParams.get("authorization_id") || "";

  const [token, setToken] = useState<string | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState<"veg" | "nonveg" | "jain" | "eggetarian">("veg");
  const [allergens, setAllergens] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);

  const [details, setDetails] = useState<AuthorizationDetails | null>(null);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState<"approve" | "deny" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  useEffect(() => {
    const stored = typeof window !== "undefined" ? localStorage.getItem("twiggy_token") : null;
    setToken(stored);
    setAuthChecked(true);
  }, []);

  const loadDetails = useCallback(
    async (activeToken: string) => {
      if (!authorizationId) {
        setError("Missing authorization_id in URL.");
        return;
      }
      setDetailsLoading(true);
      setError(null);
      try {
        const res = await fetch(`${API_BASE}/api/v1/oauth/authorizations/${encodeURIComponent(authorizationId)}`, {
          headers: { Authorization: `Bearer ${activeToken}` },
        });
        if (res.status === 401) {
          const refreshed = await tryRefreshToken();
          if (refreshed) {
            setToken(refreshed);
            return loadDetails(refreshed);
          }
          localStorage.removeItem("twiggy_token");
          setToken(null);
          return;
        }
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(data.detail || "Could not load authorization request.");
        }
        if (isSafeRedirectUrl(data.redirect_url)) {
          setStatusMessage("Already authorized — redirecting back to client...");
          window.location.href = data.redirect_url;
          return;
        }
        setDetails(data as AuthorizationDetails);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Failed to load authorization details.");
      } finally {
        setDetailsLoading(false);
      }
    },
    [authorizationId]
  );

  useEffect(() => {
    if (authChecked && token && authorizationId) {
      void loadDetails(token);
    }
  }, [authChecked, token, authorizationId, loadDetails]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginLoading(true);
    setError(null);
    setStatusMessage(null);
    try {
      if (authMode === "login") {
        const res = await apiFetch<{
          access_token: string;
          refresh_token?: string | null;
        }>("/api/v1/auth/login", null, {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        localStorage.setItem("twiggy_token", res.access_token);
        if (res.refresh_token) {
          localStorage.setItem("twiggy_refresh_token", res.refresh_token);
        }
        setToken(res.access_token);
      } else {
        const allergenList = allergens
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean);
        const res = await apiFetch<{
          access_token: string | null;
          refresh_token?: string | null;
        }>("/api/v1/auth/register", null, {
          method: "POST",
          body: JSON.stringify({ name, email, password, city, diet, allergens: allergenList }),
        });
        if (res.access_token) {
          localStorage.setItem("twiggy_token", res.access_token);
          if (res.refresh_token) {
            localStorage.setItem("twiggy_refresh_token", res.refresh_token);
          }
          setToken(res.access_token);
        } else {
          setStatusMessage("Account created! Confirm your email, then sign in here to finish connecting.");
          setAuthMode("login");
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : authMode === "login" ? "Sign in failed." : "Account creation failed.");
    } finally {
      setLoginLoading(false);
    }
  };

  const handleConsent = async (action: "approve" | "deny") => {
    if (!token || !authorizationId) return;
    setActionLoading(action);
    setError(null);
    try {
      const res = await apiFetch<{ redirect_url?: string }>(
        `/api/v1/oauth/authorizations/${encodeURIComponent(authorizationId)}/consent`,
        token,
        {
          method: "POST",
          body: JSON.stringify({ action }),
        }
      );
      if (isSafeRedirectUrl(res.redirect_url)) {
        setStatusMessage(
          action === "approve" ? "Access granted — redirecting back to client..." : "Access denied — redirecting..."
        );
        window.location.href = res.redirect_url;
      } else {
        setStatusMessage(action === "approve" ? "Access granted. You can close this window." : "Access denied.");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to submit decision.");
    } finally {
      setActionLoading(null);
    }
  };

  const clientName = details?.client?.name || details?.client_name || "External AI Assistant (MCP)";
  const scopeList =
    details?.scopes && details.scopes.length > 0
      ? details.scopes
      : details?.scope
        ? details.scope.split(/\s+/).filter(Boolean)
        : ["openid", "email", "profile"];

  let redirectHost: string | null = null;
  if (details?.redirect_uri) {
    try {
      redirectHost = new URL(details.redirect_uri).origin;
    } catch {
      redirectHost = details.redirect_uri;
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#0A0A0A] px-4 py-10 text-white">
      <div className="w-full max-w-md rounded-2xl border border-[#2A2A2A] bg-[#141414] p-6 shadow-2xl">
        <div className="mb-5 flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#F5A623]/15 text-[#F5A623]">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold leading-tight">Twiggy Genie MCP</h1>
            <p className="text-xs text-[#9A9A9A]">Authorize AI Assistant Access</p>
          </div>
        </div>

        {!authorizationId && (
          <div className="flex items-start gap-2 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>Missing authorization_id parameter. Start the connection from your MCP client.</span>
          </div>
        )}

        {error && (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {statusMessage && (
          <div className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
            <Loader2 className="h-4 w-4 animate-spin shrink-0" />
            <span>{statusMessage}</span>
          </div>
        )}

        {authorizationId && !token && authChecked && (
          <form onSubmit={handleLogin} className="space-y-3">
            <p className="text-sm text-[#CFCFCF]">
              {authMode === "login"
                ? "Sign in with your Twiggy Genie account to continue."
                : "Create a Twiggy Genie account to authorize this MCP client."}
            </p>
            {authMode === "register" && (
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Full Name"
                className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
              />
            )}
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Email address"
              className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
            />
            <input
              required
              type="password"
              minLength={authMode === "register" ? 6 : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={authMode === "register" ? "Password (min 6 chars)" : "Password"}
              className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
            />
            {authMode === "register" && (
              <>
                <div className="grid grid-cols-2 gap-2.5">
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="rounded-xl border border-[#303030] bg-[#1B1B1B] px-3 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
                  >
                    {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  <select
                    value={diet}
                    onChange={(e) => setDiet(e.target.value as "veg" | "nonveg" | "jain" | "eggetarian")}
                    className="rounded-xl border border-[#303030] bg-[#1B1B1B] px-3 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
                  >
                    <option value="veg">Veg</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-Veg</option>
                  </select>
                </div>
                <input
                  value={allergens}
                  onChange={(e) => setAllergens(e.target.value)}
                  placeholder="Allergens (comma-separated, e.g. peanut, dairy)"
                  className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
                />
              </>
            )}
            <button
              type="submit"
              disabled={loginLoading}
              className="w-full rounded-xl bg-[#F5A623] px-4 py-2.5 text-sm font-semibold text-black transition hover:bg-[#ffba42] disabled:opacity-60"
            >
              {loginLoading
                ? "Please wait..."
                : authMode === "login"
                  ? "Sign In & Continue"
                  : "Create Account & Continue"}
            </button>
            <button
              type="button"
              onClick={() => {
                setError(null);
                setStatusMessage(null);
                setAuthMode((prev) => (prev === "login" ? "register" : "login"));
              }}
              className="w-full pt-1 text-center text-xs font-medium text-[#F5A623] hover:underline"
            >
              {authMode === "login" ? "Don't have an account? Create Account" : "Already have an account? Back to Sign In"}
            </button>
          </form>
        )}

        {authorizationId && token && detailsLoading && (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-[#A5A5A5]">
            <Loader2 className="h-4 w-4 animate-spin text-[#F5A623]" />
            <span>Loading authorization request...</span>
          </div>
        )}

        {authorizationId && token && !detailsLoading && details && (
          <div className="space-y-4">
            <div className="rounded-xl border border-[#2A2A2A] bg-[#1A1A1A] p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-white">
                <ShieldCheck className="h-4 w-4 text-[#F5A623]" />
                <span>{clientName}</span>
              </div>
              <p className="mt-1.5 text-xs text-[#A5A5A5]">
                wants to access your Twiggy Genie account to browse menus, manage your cart, and place orders under your
                dietary & allergen guardrails.
              </p>
              {redirectHost && (
                <p className="mt-2 truncate text-[11px] text-[#7F7F7F]">Redirect to: {redirectHost}</p>
              )}
              {details.user_email && (
                <p className="mt-1 text-[11px] text-[#F5A623]">Signed in as {details.user_email}</p>
              )}
            </div>

            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-[#8A8A8A]">Requested permissions</p>
              <div className="flex flex-wrap gap-1.5">
                {scopeList.map((scope) => (
                  <span
                    key={scope}
                    className="rounded-full border border-[#303030] bg-[#1E1E1E] px-2.5 py-1 text-xs text-[#E0E0E0]"
                  >
                    {scope}
                  </span>
                ))}
              </div>
            </div>

            <div className="flex gap-2.5 pt-2">
              <button
                type="button"
                disabled={actionLoading !== null}
                onClick={() => void handleConsent("deny")}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#303030] bg-[#1B1B1B] px-4 py-2.5 text-sm font-medium text-[#CFCFCF] transition hover:bg-[#252525] disabled:opacity-60"
              >
                <XCircle className="h-4 w-4" />
                {actionLoading === "deny" ? "Denying..." : "Deny"}
              </button>
              <button
                type="button"
                disabled={actionLoading !== null}
                onClick={() => void handleConsent("approve")}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#F5A623] px-4 py-2.5 text-sm font-semibold text-black transition hover:bg-[#ffba42] disabled:opacity-60"
              >
                <CheckCircle2 className="h-4 w-4" />
                {actionLoading === "approve" ? "Allowing..." : "Allow Access"}
              </button>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}

export default function OAuthConsentPage() {
  return (
    <Suspense
      fallback={
        <main className="flex min-h-screen items-center justify-center bg-[#0A0A0A] text-[#A5A5A5]">
          <Loader2 className="h-5 w-5 animate-spin text-[#F5A623]" />
        </main>
      }
    >
      <ConsentContent />
    </Suspense>
  );
}
