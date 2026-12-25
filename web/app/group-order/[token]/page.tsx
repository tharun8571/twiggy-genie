"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Copy,
  Lock,
  Minus,
  Plus,
  RefreshCw,
  Share2,
  ShoppingBag,
  Trash2,
  Users,
  XCircle,
} from "lucide-react";
import { API_BASE, apiFetch, Dish, getFoodImage } from "@/lib/api";
import { AuthModal } from "@/components/AuthModal";

interface GroupItem {
  id: string;
  participant_id: string;
  dish_id: string;
  dish_name: string;
  veg_type?: string | null;
  quantity: number;
  unit_price: number;
  item_total: number;
  special_instructions?: string | null;
}

interface GroupParticipant {
  id: string;
  display_name: string;
  role: "ORGANIZER" | "PARTICIPANT";
  is_me: boolean;
  subtotal: number;
  items: GroupItem[];
}

interface GroupSnapshot {
  id: string;
  group_name: string;
  status: "OPEN" | "LOCKED" | "PLACED" | "CANCELLED" | "EXPIRED";
  version: number;
  is_organizer: boolean;
  restaurant: { id: string; name: string; city?: string; cuisine?: string; is_open: boolean };
  expires_at: string;
  placed_order_id?: string | null;
  participants: GroupParticipant[];
  participant_count: number;
  total_amount: number;
  requires_high_value_approval: boolean;
  high_value_threshold: number;
}

interface InvitePreview {
  group_name: string;
  status: string;
  expires_at: string;
  organizer_name: string;
  participant_count: number;
  restaurant: { id: string; name: string; city?: string; cuisine?: string; is_open: boolean };
  can_join: boolean;
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export default function GroupOrderDetailPage() {
  const params = useParams<{ token: string }>();
  const paramValue = params?.token || "";
  const isUuid = UUID_RE.test(paramValue);

  const [token, setToken] = useState<string | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [group, setGroup] = useState<GroupSnapshot | null>(null);
  const [invite, setInvite] = useState<InvitePreview | null>(null);
  const [shareUrl, setShareUrl] = useState<string | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [displayName, setDisplayName] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [highValueAck, setHighValueAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const esAbortRef = useRef<AbortController | null>(null);

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 2600);
  };

  const loadMenu = useCallback(async (restId: string) => {
    try {
      const dishes = await apiFetch<Dish[]>(`/api/v1/restaurants/${restId}/menu?limit=40`);
      setMenu(dishes);
    } catch {
      // ignore
    }
  }, []);

  const loadByParam = useCallback(
    async (authTok: string | null) => {
      if (!paramValue) return;
      setLoading(true);
      setError(null);
      try {
        if (isUuid) {
          if (!authTok) {
            setAuthOpen(true);
            setLoading(false);
            return;
          }
          const snap = await apiFetch<GroupSnapshot>(`/api/group-orders/${paramValue}`, authTok);
          setGroup(snap);
          await loadMenu(snap.restaurant.id);
          const storedTok = typeof window !== "undefined" ? sessionStorage.getItem(`twiggy_group_invite_${snap.id}`) : null;
          if (storedTok && typeof window !== "undefined") {
            setShareUrl(`${window.location.origin}/group-order/${storedTok}`);
          }
        } else {
          if (typeof window !== "undefined") {
            setShareUrl(`${window.location.origin}/group-order/${paramValue}`);
          }
          if (authTok) {
            try {
              const joined = await apiFetch<GroupSnapshot>("/api/group-orders/join", authTok, {
                method: "POST",
                body: JSON.stringify({ invite_token: paramValue }),
              });
              setGroup(joined);
              setInvite(null);
              await loadMenu(joined.restaurant.id);
              setLoading(false);
              return;
            } catch {
              // Fall back to invite preview if closed/expired
            }
          }
          const prev = await apiFetch<InvitePreview>(`/api/group-orders/invite/${encodeURIComponent(paramValue)}`);
          setInvite(prev);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load group order.");
      } finally {
        setLoading(false);
      }
    },
    [paramValue, isUuid, loadMenu]
  );

  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("twiggy_token") : null;
    setToken(saved);
    loadByParam(saved);
  }, [loadByParam]);

  // Live SSE updates with bearer auth and automatic reconnect
  useEffect(() => {
    if (!group || !token || !["OPEN", "LOCKED"].includes(group.status)) return;
    const ctrl = new AbortController();
    esAbortRef.current = ctrl;

    const connect = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/group-orders/${group.id}/events`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: ctrl.signal,
        });
        if (!res.ok || !res.body) return;
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() || "";
          for (const b of blocks) {
            const ev = b.match(/^event: (.+)$/m)?.[1]?.trim();
            const dt = b.match(/^data: (.+)$/m)?.[1];
            if ((ev === "group.snapshot" || ev === "group.updated") && dt) {
              setGroup(JSON.parse(dt) as GroupSnapshot);
            }
          }
        }
      } catch {
        // aborted or disconnected
      }
    };
    connect();
    return () => ctrl.abort();
  }, [group?.id, group?.status, token]);

  const handleJoin = async () => {
    if (!token) {
      setAuthOpen(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const snap = await apiFetch<GroupSnapshot>("/api/group-orders/join", token, {
        method: "POST",
        body: JSON.stringify({ invite_token: paramValue, display_name: displayName.trim() || undefined }),
      });
      setGroup(snap);
      setInvite(null);
      await loadMenu(snap.restaurant.id);
      notify("Joined group order!");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not join group order.");
    } finally {
      setBusy(false);
    }
  };

  const handleAddItem = async (dishId: string) => {
    if (!token || !group) return;
    setError(null);
    try {
      const snap = await apiFetch<GroupSnapshot>(`/api/group-orders/${group.id}/items`, token, {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      });
      setGroup(snap);
      notify("Added to shared cart");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add dish.");
    }
  };

  const handleUpdateQty = async (itemId: string, qty: number) => {
    if (!token || !group) return;
    setError(null);
    try {
      if (qty <= 0) {
        const snap = await apiFetch<GroupSnapshot>(`/api/group-orders/${group.id}/items/${itemId}`, token, {
          method: "DELETE",
        });
        setGroup(snap);
      } else {
        const snap = await apiFetch<GroupSnapshot>(`/api/group-orders/${group.id}/items/${itemId}`, token, {
          method: "PATCH",
          body: JSON.stringify({ quantity: qty }),
        });
        setGroup(snap);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update item.");
    }
  };

  const handleAction = async (path: string, body?: object, successMsg?: string) => {
    if (!token || !group) return;
    setBusy(true);
    setError(null);
    try {
      const data = await apiFetch<Record<string, unknown>>(path, token, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      });
      if (data.group) setGroup(data.group as GroupSnapshot);
      else if (data.id) setGroup(data as unknown as GroupSnapshot);
      if (typeof data.invite_url === "string") setShareUrl(data.invite_url);
      if (typeof data.invite_token === "string" && typeof window !== "undefined") {
        sessionStorage.setItem(`twiggy_group_invite_${group.id}`, data.invite_token);
      }
      if (successMsg) notify(successMsg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  const copyInvite = async () => {
    if (!shareUrl) return;
    await navigator.clipboard.writeText(shareUrl);
    setCopied(true);
    notify("Invite link copied!");
    setTimeout(() => setCopied(false), 2000);
  };

  const whatsappUrl = shareUrl
    ? `https://wa.me/?text=${encodeURIComponent(`Join my Twiggy Genie group order "${group?.group_name || ""}" from ${group?.restaurant.name || ""}: ${shareUrl}`)}`
    : null;

  return (
    <div className="min-h-[100dvh] bg-[#000000] text-white">
      <header className="sticky top-0 z-20 border-b border-[#1f1f1f] bg-[#000000]/95 px-4 py-3 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <Link
              href="/group-order"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[#A5A5A5] hover:bg-[#1A1A1A] hover:text-white"
            >
              <ArrowLeft className="h-5 w-5" />
            </Link>
            <div className="min-w-0">
              <p className="truncate text-sm font-bold">{group?.group_name || invite?.group_name || "Group Order"}</p>
              <p className="truncate text-[11px] text-[#A5A5A5]">{group?.restaurant.name || invite?.restaurant.name || ""}</p>
            </div>
          </div>
          {group && (
            <span className="shrink-0 rounded-full bg-[#F5A623]/15 px-2.5 py-1 text-[10px] font-semibold text-[#F5A623]">
              {group.status}
            </span>
          )}
        </div>
      </header>

      {toast && (
        <div className="fixed left-1/2 top-16 z-50 -translate-x-1/2 rounded-full border border-[#F5A623]/40 bg-[#1B1B1B] px-4 py-2 text-xs text-white shadow-lg">
          {toast}
        </div>
      )}

      <main className="mx-auto max-w-5xl space-y-5 px-4 py-5">
        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-xs text-red-300">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <p className="text-sm text-[#A5A5A5]">Loading group order...</p>
        ) : !group && invite ? (
          <section className="mx-auto max-w-md space-y-4 rounded-2xl border border-[#242424] bg-[#111111] p-6 text-center">
            <Users className="mx-auto h-10 w-10 text-[#F5A623]" />
            <div>
              <h1 className="text-lg font-bold">{invite.group_name}</h1>
              <p className="mt-1 text-xs text-[#A5A5A5]">
                Hosted by <span className="text-white">{invite.organizer_name}</span> · {invite.restaurant.name}
              </p>
              <p className="mt-1 text-xs text-[#A5A5A5]">
                {invite.participant_count} joined · Status: <span className="text-[#F5A623]">{invite.status}</span>
              </p>
            </div>

            {invite.can_join ? (
              <div className="space-y-3 text-left">
                <input
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Your display name (optional)"
                  maxLength={80}
                  className="w-full rounded-xl border border-[#2A2A2A] bg-[#181818] px-3 py-2 text-sm text-white placeholder-[#666] focus:border-[#F5A623] focus:outline-none"
                />
                <button
                  onClick={handleJoin}
                  disabled={busy}
                  className="w-full rounded-xl bg-[#F5A623] py-2.5 text-sm font-semibold text-black hover:bg-[#e09612] disabled:opacity-50"
                >
                  {token ? (busy ? "Joining..." : "Join Group Order") : "Sign In to Join"}
                </button>
              </div>
            ) : (
              <p className="rounded-lg bg-[#1A1A1A] p-3 text-xs text-red-300">
                This group order is {invite.status.toLowerCase()} and no longer accepting new participants.
              </p>
            )}
          </section>
        ) : group ? (
          <div className="grid gap-5 lg:grid-cols-3">
            {/* Left: Menu (only while OPEN) */}
            <section className="space-y-3 lg:col-span-2">
              {group.is_organizer && shareUrl && (
                <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#242424] bg-[#111111] p-3 text-xs">
                  <span className="min-w-0 flex-1 truncate text-[#A5A5A5]">{shareUrl}</span>
                  <button
                    onClick={copyInvite}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#F5A623] px-3 py-1.5 font-semibold text-black hover:bg-[#e09612]"
                  >
                    {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                    {copied ? "Copied" : "Copy Link"}
                  </button>
                  {whatsappUrl && (
                    <a
                      href={whatsappUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 font-medium text-emerald-300 hover:bg-emerald-500/25"
                    >
                      <Share2 className="h-3.5 w-3.5" /> WhatsApp
                    </a>
                  )}
                  {group.status === "OPEN" && (
                    <button
                      onClick={() => handleAction(`/api/group-orders/${group.id}/invite-link/regenerate`, undefined, "New invite link generated (old link revoked).")}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#303030] bg-[#1B1B1B] px-2.5 py-1.5 text-[#A5A5A5] hover:text-white"
                      title="Revoke old link and generate a new one"
                    >
                      <RefreshCw className="h-3 w-3" /> Regenerate
                    </button>
                  )}
                </div>
              )}

              {group.status === "PLACED" && group.placed_order_id && (
                <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-300">
                  <CheckCircle2 className="h-5 w-5 shrink-0" />
                  <span>
                    Group order placed! Final Order ID: <strong className="text-white">#{group.placed_order_id.slice(0, 8)}</strong>
                  </span>
                </div>
              )}

              <h2 className="text-sm font-semibold">Menu · {group.restaurant.name}</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {menu.map((d) => (
                  <div key={d.id} className="flex items-center gap-3 rounded-xl border border-[#242424] bg-[#141414] p-2.5">
                    <img
                      src={getFoodImage(group.restaurant.cuisine, group.restaurant.id, d.id, d.name)}
                      alt={d.name}
                      loading="lazy"
                      className="h-16 w-16 shrink-0 rounded-lg bg-[#1F1F1F] object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-semibold text-white">{d.name}</p>
                      <p className="text-[11px] text-[#A5A5A5]">
                        ₹{Math.round(d.price)} · {d.veg_type}
                        {d.jain_friendly ? " · Jain" : ""}
                      </p>
                      <button
                        onClick={() => handleAddItem(d.id)}
                        disabled={group.status !== "OPEN"}
                        className="mt-1.5 inline-flex items-center gap-1 rounded-full bg-[#F5A623] px-2.5 py-1 text-[10px] font-semibold text-black hover:bg-[#e09612] disabled:bg-[#2A2A2A] disabled:text-[#7A7A7A]"
                      >
                        <Plus className="h-2.5 w-2.5" /> Add
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Right: Live Shared Cart & Controls */}
            <aside className="space-y-3">
              <div className="overflow-hidden rounded-2xl border border-[#242424] bg-[#111111]">
                <div className="flex items-center justify-between border-b border-[#222] bg-[#161616] px-4 py-3 text-xs font-semibold">
                  <span className="flex items-center gap-1.5">
                    <ShoppingBag className="h-4 w-4 text-[#F5A623]" /> Shared Cart ({group.participant_count})
                  </span>
                  <span className="text-[#F5A623]">₹{Math.round(group.total_amount)}</span>
                </div>

                <div className="divide-y divide-[#1f1f1f]">
                  {group.participants.map((p) => (
                    <div key={p.id} className="space-y-2 p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-white">
                          {p.display_name} {p.is_me ? "(You)" : ""}
                          {p.role === "ORGANIZER" && (
                            <span className="ml-1.5 rounded bg-[#F5A623]/15 px-1.5 py-0.5 text-[9px] text-[#F5A623]">
                              Organizer
                            </span>
                          )}
                        </span>
                        <span className="text-[#A5A5A5]">₹{Math.round(p.subtotal)}</span>
                      </div>

                      {p.items.length === 0 ? (
                        <p className="text-[11px] text-[#666]">No items yet</p>
                      ) : (
                        p.items.map((it) => (
                          <div key={it.id} className="flex items-center justify-between gap-2 pl-2">
                            <span className="min-w-0 flex-1 truncate text-[#CCC]">
                              {it.dish_name} <span className="text-[#777]">×{it.quantity}</span>
                            </span>
                            {p.is_me && group.status === "OPEN" ? (
                              <div className="flex shrink-0 items-center gap-1">
                                <button
                                  onClick={() => handleUpdateQty(it.id, it.quantity - 1)}
                                  className="rounded bg-[#222] p-0.5 text-white hover:bg-[#333]"
                                >
                                  <Minus className="h-3 w-3" />
                                </button>
                                <button
                                  onClick={() => handleUpdateQty(it.id, it.quantity + 1)}
                                  className="rounded bg-[#222] p-0.5 text-white hover:bg-[#333]"
                                >
                                  <Plus className="h-3 w-3" />
                                </button>
                                <button
                                  onClick={() => handleUpdateQty(it.id, 0)}
                                  className="rounded p-0.5 text-red-400 hover:bg-red-500/10"
                                >
                                  <Trash2 className="h-3 w-3" />
                                </button>
                              </div>
                            ) : (
                              <span className="shrink-0 text-[11px] text-[#A5A5A5]">₹{Math.round(it.item_total)}</span>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  ))}
                </div>

                <div className="space-y-2 border-t border-[#222] bg-[#161616] p-3">
                  {group.is_organizer && (group.status === "OPEN" || group.status === "LOCKED") && (
                    <>
                      {group.requires_high_value_approval && (
                        <label className="flex items-start gap-2 rounded-lg bg-amber-500/10 p-2 text-[11px] text-amber-300">
                          <input
                            type="checkbox"
                            checked={highValueAck}
                            onChange={(e) => setHighValueAck(e.target.checked)}
                            className="mt-0.5"
                          />
                          <span>
                            Total exceeds ₹{Math.round(group.high_value_threshold)}. I confirm placing this high-value group order.
                          </span>
                        </label>
                      )}
                      <button
                        onClick={() =>
                          handleAction(
                            `/api/group-orders/${group.id}/place-order`,
                            { confirmed: true, high_value_approved: highValueAck },
                            "Final group order placed!"
                          )
                        }
                        disabled={busy || group.total_amount <= 0 || (group.requires_high_value_approval && !highValueAck)}
                        className="w-full rounded-xl bg-[#F5A623] py-2.5 text-xs font-semibold text-black hover:bg-[#e09612] disabled:opacity-40"
                      >
                        Place Final Order · ₹{Math.round(group.total_amount)}
                      </button>
                      <div className="flex gap-2">
                        {group.status === "OPEN" && (
                          <button
                            onClick={() => handleAction(`/api/group-orders/${group.id}/lock`, undefined, "Group cart locked.")}
                            disabled={busy}
                            className="flex flex-1 items-center justify-center gap-1 rounded-lg border border-[#303030] bg-[#1B1B1B] py-1.5 text-[11px] text-white hover:border-[#F5A623]"
                          >
                            <Lock className="h-3 w-3" /> Lock
                          </button>
                        )}
                        <button
                          onClick={() => handleAction(`/api/group-orders/${group.id}/cancel`, undefined, "Group order cancelled.")}
                          disabled={busy}
                          className="flex flex-1 items-center justify-center gap-1 rounded-lg border border-red-500/30 bg-red-500/10 py-1.5 text-[11px] text-red-300 hover:bg-red-500/20"
                        >
                          <XCircle className="h-3 w-3" /> Cancel
                        </button>
                      </div>
                    </>
                  )}
                  {!group.is_organizer && group.status === "OPEN" && (
                    <button
                      onClick={() => handleAction(`/api/group-orders/${group.id}/leave`, undefined, "Left group order.")}
                      className="w-full rounded-lg border border-[#303030] bg-[#1B1B1B] py-1.5 text-[11px] text-[#A5A5A5] hover:text-white"
                    >
                      Leave Group
                    </button>
                  )}
                </div>
              </div>
            </aside>
          </div>
        ) : null}
      </main>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={(tok, _usr, rt) => {
          localStorage.setItem("twiggy_token", tok);
          if (rt) localStorage.setItem("twiggy_refresh_token", rt);
          setToken(tok);
          loadByParam(tok);
        }}
      />
    </div>
  );
}
