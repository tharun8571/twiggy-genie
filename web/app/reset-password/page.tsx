"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function ResetPasswordPage() {
  const [token, setToken] = useState<string | null>(null);
  const [tokenHash, setTokenHash] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const queryParams = new URLSearchParams(window.location.search);

    const errDesc = hashParams.get("error_description") || queryParams.get("error_description");
    if (errDesc) {
      setError(errDesc.replace(/\+/g, " "));
      return;
    }

    const accessToken = hashParams.get("access_token") || queryParams.get("access_token");
    if (accessToken) {
      setToken(accessToken);
      return;
    }

    const th = queryParams.get("token_hash") || hashParams.get("token_hash");
    if (th) {
      setTokenHash(th);
      return;
    }

    if (queryParams.get("code")) {
      setError("This reset link used an older format. Please request a new password reset email.");
      return;
    }
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token && !tokenHash) {
      setError("Missing or expired reset token. Please request a new reset link.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      await apiFetch("/api/v1/auth/update-password", null, {
        method: "POST",
        body: JSON.stringify({
          access_token: token,
          token_hash: tokenHash,
          new_password: password,
        }),
      });
      setDone(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update password");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#101010] p-4 text-white">
      <div className="w-full max-w-md rounded-2xl border border-[#303030] bg-[#141414] p-6">
        <div className="mb-4 flex items-center gap-2 text-lg font-bold">
          <Sparkles className="h-5 w-5 text-[#F5A623]" />
          Twiggy <span className="text-[#F5A623]">Genie</span>
        </div>
        <h1 className="text-base font-semibold">Set New Password</h1>

        {done ? (
          <div className="mt-4 space-y-4">
            <p className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
              Password updated successfully! You can now sign in.
            </p>
            <Link href="/" className="block w-full rounded-xl bg-[#F5A623] py-2.5 text-center text-sm font-semibold text-black">
              Go to Sign In
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-4 space-y-3">
            {error && <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-2.5 text-xs text-red-300">{error}</div>}
            <input
              required
              type="password"
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="New password (min 6 chars)"
              className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
            />
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-[#F5A623] py-2.5 text-sm font-semibold text-black hover:bg-[#e09612] disabled:opacity-50"
            >
              {loading ? "Updating..." : "Update Password"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
