"use client";

import { useEffect, useState } from "react";
import { User as UserIcon, X } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface ProfileModalProps {
  open: boolean;
  onClose: () => void;
  token: string | null;
  onSaved?: (msg: string) => void;
}

export function ProfileModal({ open, onClose, token, onSaved }: ProfileModalProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<"veg" | "nonveg" | "jain" | "eggetarian">("veg");
  const [allergens, setAllergens] = useState("");
  const [budget, setBudget] = useState("");

  useEffect(() => {
    if (!open || !token) return;
    setError(null);
    apiFetch<{
      name?: string;
      email: string;
      city?: string;
      address?: string;
      diet?: "veg" | "nonveg" | "jain" | "eggetarian";
      allergens?: string[];
      default_budget?: number | null;
    }>("/api/v1/users/me", token)
      .then((u) => {
        setName(u.name || "");
        setEmail(u.email || "");
        setCity(u.city || "Bengaluru");
        setAddress(u.address || "");
        setDiet(u.diet || "veg");
        setAllergens((u.allergens || []).join(", "));
        setBudget(u.default_budget != null ? String(u.default_budget) : "");
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Failed to load profile"));
  }, [open, token]);

  if (!open) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const allergenList = allergens
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean);
      await apiFetch("/api/v1/users/me", token, {
        method: "PATCH",
        body: JSON.stringify({
          name: name.trim() || null,
          city,
          address: address.trim() || null,
          diet,
          allergens: allergenList,
          default_budget: budget ? Number(budget) : null,
        }),
      });
      onSaved?.("Profile updated!");
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update profile");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-[#303030] bg-[#141414] p-6">
        <div className="flex items-center justify-between border-b border-[#303030] pb-3">
          <div className="flex items-center gap-2">
            <UserIcon className="h-5 w-5 text-[#F5A623]" />
            <h2 className="text-lg font-semibold">Your Profile</h2>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-[#A5A5A5] hover:bg-[#242424] hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSave} className="mt-4 space-y-3">
          {error && <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-2.5 text-xs text-red-300">{error}</div>}
          <input disabled value={email} className="w-full rounded-xl border border-[#303030] bg-[#111111] px-3.5 py-2 text-xs text-[#A5A5A5]" />
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Full Name"
            className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
          />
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
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Delivery Address"
            className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
          />
          <input
            value={allergens}
            onChange={(e) => setAllergens(e.target.value)}
            placeholder="Allergens (e.g. peanut, dairy)"
            className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
          />
          <input
            type="number"
            min={0}
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            placeholder="Default Budget (₹)"
            className="w-full rounded-xl border border-[#303030] bg-[#1B1B1B] px-3.5 py-2.5 text-sm text-white focus:border-[#F5A623] focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-[#F5A623] py-2.5 text-sm font-semibold text-black transition hover:bg-[#e09612] disabled:opacity-50"
          >
            {loading ? "Saving..." : "Save Profile"}
          </button>
        </form>
      </div>
    </div>
  );
}
