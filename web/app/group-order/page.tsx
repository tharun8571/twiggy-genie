"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Plus, Sparkles, Users } from "lucide-react";
import { apiFetch, Restaurant } from "@/lib/api";
import { AuthModal } from "@/components/AuthModal";

interface GroupSummary {
  id: string;
  group_name: string;
  status: string;
  is_organizer: boolean;
  participant_count: number;
  total_amount: number;
  restaurant: { id: string; name: string; city?: string };
}

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function GroupOrdersPage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [groups, setGroups] = useState<GroupSummary[]>([]);
  const [city, setCity] = useState("Bengaluru");
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [restaurantId, setRestaurantId] = useState("");
  const [groupName, setGroupName] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadGroups = useCallback(async (tok: string) => {
    try {
      const data = await apiFetch<GroupSummary[]>("/api/group-orders", tok);
      setGroups(data);
    } catch {
      // ignore
    }
  }, []);

  const loadRestaurants = useCallback(async (selectedCity: string) => {
    try {
      const data = await apiFetch<Restaurant[]>(
        `/api/v1/restaurants?city=${encodeURIComponent(selectedCity)}&open_only=true&limit=30`
      );
      setRestaurants(data);
      setRestaurantId(data[0]?.id || "");
    } catch {
      setRestaurants([]);
    }
  }, []);

  useEffect(() => {
    const saved = localStorage.getItem("twiggy_token");
    if (saved) {
      setToken(saved);
      loadGroups(saved);
    }
    loadRestaurants(city);
  }, [city, loadGroups, loadRestaurants]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) {
      setAuthOpen(true);
      return;
    }
    if (!restaurantId || !groupName.trim()) {
      setError("Please enter a group name and choose an open restaurant.");
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const created = await apiFetch<{ id: string; invite_token: string }>("/api/group-orders", token, {
        method: "POST",
        body: JSON.stringify({
          restaurant_id: restaurantId,
          group_name: groupName.trim(),
          expires_in_minutes: 120,
        }),
      });
      if (typeof window !== "undefined") {
        sessionStorage.setItem(`twiggy_group_invite_${created.id}`, created.invite_token);
      }
      router.push(`/group-order/${created.invite_token}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create group order.");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="min-h-[100dvh] bg-[#000000] text-white">
      <header className="sticky top-0 z-20 border-b border-[#1f1f1f] bg-[#000000]/95 px-4 py-3 backdrop-blur">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="flex h-9 w-9 items-center justify-center rounded-lg text-[#A5A5A5] transition hover:bg-[#1A1A1A] hover:text-white"
              aria-label="Back to chat"
            >
              <ArrowLeft className="h-5 w-5" />
            </Link>
            <div className="flex items-center gap-2 text-base font-bold">
              <Users className="h-5 w-5 text-[#F5A623]" />
              <span>Group Orders</span>
            </div>
          </div>
          {!token && (
            <button
              onClick={() => setAuthOpen(true)}
              className="rounded-full bg-[#F5A623] px-3.5 py-1.5 text-xs font-semibold text-black hover:bg-[#e09612]"
            >
              Sign In
            </button>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-4xl space-y-6 px-4 py-6">
        <section className="rounded-2xl border border-[#242424] bg-[#111111] p-5">
          <div className="mb-4 flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#F5A623]" />
            <h1 className="text-base font-semibold">Start a Group Order</h1>
          </div>
          <p className="mb-4 text-xs text-[#A5A5A5]">
            Pick one restaurant, share the link with friends on WhatsApp or copy link, and place one combined order.
          </p>

          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-[#A5A5A5]">Group Name</label>
              <input
                value={groupName}
                onChange={(e) => setGroupName(e.target.value)}
                maxLength={120}
                placeholder="e.g., Office Biryani Lunch"
                className="w-full rounded-xl border border-[#2A2A2A] bg-[#181818] px-3 py-2 text-sm text-white placeholder-[#666] focus:border-[#F5A623] focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-[#A5A5A5]">City</label>
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full rounded-xl border border-[#2A2A2A] bg-[#181818] px-3 py-2 text-sm text-white focus:border-[#F5A623] focus:outline-none"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs text-[#A5A5A5]">Restaurant</label>
              <select
                value={restaurantId}
                onChange={(e) => setRestaurantId(e.target.value)}
                className="w-full rounded-xl border border-[#2A2A2A] bg-[#181818] px-3 py-2 text-sm text-white focus:border-[#F5A623] focus:outline-none"
              >
                {restaurants.length === 0 && <option value="">No open restaurants found</option>}
                {restaurants.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} — {r.cuisine || "Multi-cuisine"} {r.rating ? `(★ ${r.rating.toFixed(1)})` : ""}
                  </option>
                ))}
              </select>
            </div>

            {error && <p className="text-xs text-red-400 sm:col-span-2">{error}</p>}

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={creating || !restaurantId}
                className="inline-flex items-center gap-2 rounded-xl bg-[#F5A623] px-5 py-2.5 text-sm font-semibold text-black transition hover:bg-[#e09612] disabled:opacity-50"
              >
                <Plus className="h-4 w-4" />
                {creating ? "Creating..." : "Create Group & Get Share Link"}
              </button>
            </div>
          </form>
        </section>

        <section className="space-y-3">
          <h2 className="text-sm font-semibold text-white">Your Group Orders</h2>
          {!token ? (
            <p className="rounded-xl border border-[#242424] bg-[#111111] p-4 text-xs text-[#A5A5A5]">
              Sign in to view or create group orders.
            </p>
          ) : groups.length === 0 ? (
            <p className="rounded-xl border border-[#242424] bg-[#111111] p-4 text-xs text-[#A5A5A5]">
              No group orders yet. Start one above and invite your friends!
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {groups.map((g) => (
                <Link
                  key={g.id}
                  href={`/group-order/${g.id}`}
                  className="flex flex-col justify-between gap-2 rounded-xl border border-[#242424] bg-[#141414] p-4 transition hover:border-[#F5A623]"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-white">{g.group_name}</p>
                      <p className="text-xs text-[#A5A5A5]">{g.restaurant?.name}</p>
                    </div>
                    <span className="rounded-full bg-[#F5A623]/15 px-2 py-0.5 text-[10px] font-semibold text-[#F5A623]">
                      {g.status}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-xs text-[#A5A5A5]">
                    <span>
                      {g.participant_count} joined · {g.is_organizer ? "Organizer" : "Participant"}
                    </span>
                    <span className="font-semibold text-white">₹{Math.round(g.total_amount)}</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </section>
      </main>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={(tok, _usr, rt) => {
          localStorage.setItem("twiggy_token", tok);
          if (rt) localStorage.setItem("twiggy_refresh_token", rt);
          setToken(tok);
          loadGroups(tok);
        }}
      />
    </div>
  );
}
