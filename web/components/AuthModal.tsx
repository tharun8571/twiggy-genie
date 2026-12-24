"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (token: string, user: { name?: string; email: string; diet?: string }, refreshToken?: string | null) => void;
}

export function AuthModal({ open, onClose, onSuccess }: AuthModalProps) {
  const [mode, setMode] = useState<"login" | "register" | "reset">("login");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState<"veg" | "nonveg" | "jain" | "eggetarian">("veg");
  const [allergens, setAllergens] = useState("");

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setInfo(null);
    try {
      if (mode === "reset") {
        await apiFetch("/api/v1/auth/reset-password", null, {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        setInfo("Password reset link sent! Check your email.");
        return;
      }
      if (mode === "login") {
        const res = await apiFetch<{ access_token: string; refresh_token?: string | null; user: { name?: string; email: string; diet?: string } }>(
          "/api/v1/auth/login",
          null,
          { method: "POST", body: JSON.stringify({ email, password }) }
        );
        onSuccess(res.access_token, res.user, res.refresh_token);
        onClose();
      } else {
        const allergenList = allergens
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean);
        const res = await apiFetch<{
          access_token: string | null;
          refresh_token?: string | null;
          email_confirmation_required?: boolean;
          user: { name?: string; email: string; diet?: string };
        }>("/api/v1/auth/register", null, {
          method: "POST",
          body: JSON.stringify({ name, email, password, city, diet, allergens: allergenList }),
        });
        if (res.access_token) {
          onSuccess(res.access_token, res.user, res.refresh_token);
          onClose();
        } else {
          setError("Account created! Please check your email to confirm, then sign in.");
          setMode("login");
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-[#303030] bg-[#141414] p-6">
        <div className="flex items-center justify-between border-b border-[#303030] pb-3">
          <h2 className="text-lg font-semibold">
            {mode === "login" ? "Sign In" : mode === "register" ? "Create Account" : "Reset Password"}
          </h2>
          <button onClick={onClose} className="rounded-lg p-1 text-[#A5A5A5] hover:bg-[#242424] hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          {error && <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-2.5 text-xs text-red-300">{error}</div>}
          {info && <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-2.5 text-xs text-emerald-300">{info}</div>}

          {mode === "register" && (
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

          {mode !== "reset" && (
            <input
              required
              type="password"
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password (min 6 chars)"
              className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
            />
          )}

          {mode === "register" && (
            <>
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="rounded-xl border border-[#303030] bg-[#1B1B1B] px-3 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
                >
                  {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((c) => (
                    <option key={c} value={c}>{c}</option>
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
            disabled={loading}
            className="w-full rounded-xl bg-[#F5A623] py-2.5 text-sm font-semibold text-black transition hover:bg-[#e09612] disabled:opacity-50"
          >
            {loading ? "Please wait..." : mode === "login" ? "Sign In" : mode === "register" ? "Create Account" : "Send Reset Link"}
          </button>
        </form>

        <div className="mt-4 flex items-center justify-between text-xs text-[#A5A5A5]">
          <button
            type="button"
            onClick={() => {
              setMode(mode === "login" ? "register" : "login");
              setError(null);
              setInfo(null);
            }}
            className="font-medium text-[#F5A623] hover:underline"
          >
            {mode === "login" ? "Create Account" : "Back to Sign In"}
          </button>
          {mode === "login" && (
            <button
              type="button"
              onClick={() => {
                setMode("reset");
                setError(null);
                setInfo(null);
              }}
              className="text-[#A5A5A5] hover:text-white hover:underline"
            >
              Forgot password?
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
