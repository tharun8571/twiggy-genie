"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  CloudSun,
  MapPin,
  Plus,
  ShoppingBag,
  Star,
  Store,
  UtensilsCrossed,
  XCircle,
} from "lucide-react";
import { apiFetch, getFoodImage, splitDishVariant } from "@/lib/api";

export interface RestaurantCardItem {
  id: string;
  name: string;
  city?: string | null;
  cuisine?: string | null;
  rating?: number | null;
  price_band?: number | null;
  is_open?: boolean;
}

export interface FoodCardItem {
  dish_id?: string;
  id?: string;
  name: string;
  price?: number;
  veg_type?: string | null;
  jain_friendly?: boolean;
  spice_level?: number | null;
  allergens?: string[];
  prep_minutes?: number | null;
  rating?: number | null;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  quantity?: number;
  item_total?: number;
  eligible?: boolean;
  ineligible_reason?: string | null;
  city?: string | null;
  cuisine?: string | null;
  price_band?: number | null;
  is_open?: boolean;
}

export interface OrderSummaryItem {
  order_id: string;
  status: string;
  total_amount: number;
  eta_minutes?: number | null;
  created_at?: string;
}

export interface TimelineEventItem {
  event_id?: string;
  status: string;
  message: string;
  created_at?: string;
  demo_mode?: boolean;
}

export interface FoodCardGroup {
  kind:
    | "restaurants"
    | "menu"
    | "cart"
    | "order_preview"
    | "order_confirmation"
    | "order_tracking"
    | "order_timeline"
    | "order_cancelled"
    | "weather";
  title: string;
  order_id?: string;
  confirmation_id?: string;
  expires_at?: string;
  requires_high_value_approval?: boolean;
  budget_exceeded?: boolean;
  user_budget?: number | null;
  status?: string;
  reason?: string | null;
  location?: string | null;
  temperature_celsius?: number | null;
  humidity?: number | null;
  weather_code?: number | null;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  total_amount?: number;
  eta_minutes?: number | null;
  delivery_address?: string | null;
  address_missing?: boolean;
  requires_address_confirmation?: boolean;
  orders?: OrderSummaryItem[];
  events?: TimelineEventItem[];
  items: FoodCardItem[];
}

interface ChatFoodCardsProps {
  group: FoodCardGroup;
  token: string | null;
  onCartMutated?: () => Promise<void>;
  onSendPrompt?: (text: string) => void;
}

const ORDER_STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

function FoodImg({
  dishId,
  dishName,
  restaurantId,
  cuisine,
  className,
}: {
  dishId?: string;
  dishName: string;
  restaurantId?: string | null;
  cuisine?: string | null;
  className: string;
}) {
  const [failed, setFailed] = useState(false);
  const src = getFoodImage(cuisine ?? undefined, restaurantId ?? undefined, dishId, dishName);

  if (failed || !src) {
    return (
      <div className={`flex items-center justify-center bg-[#1F1F1F] text-[#555555] ${className}`}>
        <UtensilsCrossed className="h-4 w-4" />
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={dishName}
      loading="lazy"
      onError={() => setFailed(true)}
      className={`bg-[#1F1F1F] object-cover ${className}`}
    />
  );
}

function VegDot({ vegType }: { vegType?: string | null }) {
  if (!vegType) return null;
  const isVeg = vegType === "veg";
  const color = isVeg
    ? "border-emerald-500 text-emerald-500"
    : vegType === "egg"
    ? "border-amber-400 text-amber-400"
    : "border-red-500 text-red-500";
  const bg = isVeg ? "bg-emerald-500" : vegType === "egg" ? "bg-amber-400" : "bg-red-500";
  return (
    <span className={`inline-flex h-3 w-3 shrink-0 items-center justify-center rounded-[2px] border ${color}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${bg}`} />
    </span>
  );
}

function StatusBadge({ status }: { status?: string }) {
  if (!status) return null;
  const s = status.toUpperCase();
  const cls =
    s === "DELIVERED"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : s === "CANCELLED"
      ? "bg-red-500/15 text-red-400 border-red-500/30"
      : "bg-[#F5A623]/15 text-[#F5A623] border-[#F5A623]/30";
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold ${cls}`}>
      {s.replaceAll("_", " ")}
    </span>
  );
}

function OrderStepper({ status }: { status?: string }) {
  const s = (status || "PLACED").toUpperCase();
  const currentIdx = ORDER_STEPS.indexOf(s);
  if (s === "CANCELLED") return null;
  return (
    <div className="flex items-center justify-between gap-1 px-3 py-2.5">
      {ORDER_STEPS.map((step, i) => {
        const done = currentIdx >= i;
        return (
          <div key={step} className="flex flex-1 flex-col items-center gap-1">
            <div className="flex w-full items-center">
              <div className={`h-0.5 flex-1 ${i === 0 ? "bg-transparent" : done ? "bg-[#F5A623]" : "bg-[#2A2A2A]"}`} />
              <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${done ? "bg-[#F5A623]" : "bg-[#2A2A2A]"}`} />
              <div
                className={`h-0.5 flex-1 ${
                  i === ORDER_STEPS.length - 1 ? "bg-transparent" : currentIdx > i ? "bg-[#F5A623]" : "bg-[#2A2A2A]"
                }`}
              />
            </div>
            <span className={`text-center text-[9px] leading-tight ${done ? "text-white" : "text-[#666666]"}`}>
              {step === "OUT_FOR_DELIVERY" ? "On way" : step.charAt(0) + step.slice(1).toLowerCase()}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function ChatFoodCards({ group, token, onCartMutated, onSendPrompt }: ChatFoodCardsProps) {
  const [addingId, setAddingId] = useState<string | null>(null);
  const [addedIds, setAddedIds] = useState<Record<string, boolean>>({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleAdd = async (dishId: string) => {
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken || addingId) return;
    setAddingId(dishId);
    setErrorMsg(null);
    try {
      await apiFetch("/api/v1/cart/items", activeToken, {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      });
      setAddedIds((prev) => ({ ...prev, [dishId]: true }));
      if (onCartMutated) await onCartMutated();
      setTimeout(() => setAddedIds((prev) => ({ ...prev, [dishId]: false })), 1800);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not add item.");
    } finally {
      setAddingId(null);
    }
  };

  if (group.kind === "restaurants") {
    if (!group.items?.length) return null;
    return (
      <div className="mt-2.5 ml-0 w-full max-w-full sm:ml-9 sm:max-w-[92%]">
        <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-[#A5A5A5]">
          <Store className="h-3 w-3 text-[#F5A623]" />
          <span>{group.title}</span>
        </div>
        <div className="flex gap-2.5 overflow-x-auto pb-1.5">
          {group.items.map((r) => {
            const rid = r.id || "";
            const priceLabel = r.price_band ? "₹".repeat(Math.min(Math.max(r.price_band, 1), 4)) : null;
            const isOpen = r.is_open !== false;
            return (
              <div
                key={rid}
                className="group flex w-56 shrink-0 flex-col overflow-hidden rounded-xl border border-[#2A2A2A] bg-[#1B1B1B] transition hover:border-[#F5A623]/60"
              >
                <div className="relative flex h-24 w-full items-center justify-center bg-[#F5A623] p-3 text-center">
                  <span
                    className={`absolute right-2 top-2 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                      isOpen ? "bg-black/70 text-emerald-300" : "bg-black/70 text-red-300"
                    }`}
                  >
                    {isOpen ? "Open" : "Closed"}
                  </span>
                  <p className="line-clamp-2 text-sm font-extrabold uppercase tracking-wide text-black transition group-hover:scale-105">
                    {r.name}
                  </p>
                </div>
                <div className="flex flex-1 flex-col justify-between gap-2 p-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-[11px] text-[#A5A5A5]">
                      {[r.cuisine || "Multi-cuisine", r.city, priceLabel].filter(Boolean).join(" · ")}
                    </p>
                    {r.rating != null && (
                      <span className="inline-flex shrink-0 items-center gap-0.5 rounded-md bg-[#242424] px-1.5 py-0.5 text-[10px] font-semibold text-[#F5A623]">
                        <Star className="h-2.5 w-2.5 fill-[#F5A623]" /> {r.rating.toFixed(1)}
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => onSendPrompt?.(`Show me the menu for ${r.name} (${rid})`)}
                    className="w-full rounded-lg border border-[#303030] bg-[#141414] py-1.5 text-[11px] font-medium text-white transition hover:border-[#F5A623] hover:text-[#F5A623]"
                  >
                    View Menu
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  if (group.kind === "menu") {
    if (!group.items?.length) return null;
    return (
      <div className="mt-2.5 ml-0 w-full max-w-full sm:ml-9 sm:max-w-[92%]">
        <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-[#A5A5A5]">
          <UtensilsCrossed className="h-3 w-3 text-[#F5A623]" />
          <span>{group.title}</span>
        </div>
        <div className="flex gap-2.5 overflow-x-auto pb-1.5">
          {group.items.map((item) => {
            const dishId = item.dish_id || item.id || "";
            const price = item.price ?? 0;
            const { baseName, variant } = splitDishVariant(item.name);
            return (
              <div
                key={dishId}
                className="flex w-44 shrink-0 flex-col overflow-hidden rounded-xl border border-[#242424] bg-[#141414]"
              >
                <div className="relative">
                  <FoodImg
                    dishId={dishId}
                    dishName={item.name}
                    restaurantId={item.restaurant_id ?? group.restaurant_id}
                    className="h-24 w-full"
                  />
                  {variant && (
                    <span className="absolute left-1.5 top-1.5 rounded-md bg-black/75 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-[#F5A623] backdrop-blur-sm">
                      {variant}
                    </span>
                  )}
                </div>
                <div className="flex flex-1 flex-col justify-between gap-2 p-2.5">
                  <div>
                    <div className="flex items-start gap-1.5">
                      <VegDot vegType={item.veg_type} />
                      <p className="line-clamp-2 text-xs font-medium leading-snug text-white">{baseName}</p>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1 text-[10px] text-[#8A8A8A]">
                      {variant && (
                        <span className="rounded bg-[#242424] px-1.5 py-0.5 font-medium text-[#F5A623]">
                          {variant}
                        </span>
                      )}
                      {item.jain_friendly && (
                        <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-emerald-400">Jain</span>
                      )}
                      {item.prep_minutes ? <span>{item.prep_minutes}m</span> : null}
                      {item.rating != null ? <span>★ {item.rating.toFixed(1)}</span> : null}
                    </div>
                    {item.eligible === false && item.ineligible_reason && (
                      <p className="mt-1 line-clamp-1 text-[10px] text-red-400">{item.ineligible_reason}</p>
                    )}
                  </div>
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-xs font-semibold text-white">₹{Math.round(price)}</span>
                    <button
                      onClick={() => handleAdd(dishId)}
                      disabled={addingId === dishId || !token || item.eligible === false}
                      className="inline-flex items-center gap-1 rounded-full bg-[#F5A623] px-2.5 py-1 text-[10px] font-semibold text-black transition hover:bg-[#e09612] disabled:bg-[#2A2A2A] disabled:text-[#7A7A7A]"
                    >
                      {addedIds[dishId] ? (
                        <>
                          <Check className="h-2.5 w-2.5" /> Added
                        </>
                      ) : (
                        <>
                          <Plus className="h-2.5 w-2.5" /> Add
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        {errorMsg && <p className="mt-1 text-[11px] text-red-400">{errorMsg}</p>}
      </div>
    );
  }

  if (group.kind === "weather") {
    return (
      <div className="mt-2.5 ml-0 flex w-fit max-w-full items-center gap-3 rounded-xl border border-[#242424] bg-[#141414] px-3.5 py-2.5 text-xs sm:ml-9 sm:max-w-sm">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#F5A623]/15 text-[#F5A623]">
          <CloudSun className="h-5 w-5" />
        </span>
        <div>
          <p className="font-semibold text-white">{group.location || "Weather"}</p>
          <p className="text-[11px] text-[#A5A5A5]">
            {group.temperature_celsius != null ? `${group.temperature_celsius}°C` : "—"}
            {group.humidity != null ? ` · Humidity ${group.humidity}%` : ""}
          </p>
        </div>
      </div>
    );
  }

  if (group.kind === "order_cancelled") {
    return (
      <div className="mt-2.5 ml-0 w-full max-w-full rounded-xl border border-red-500/30 bg-red-500/10 px-3.5 py-2.5 text-xs sm:ml-9 sm:max-w-md">
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5 font-semibold text-red-300">
            <XCircle className="h-4 w-4 text-red-400" />
            {group.title}
          </span>
          <StatusBadge status={group.status || "CANCELLED"} />
        </div>
        {group.reason && <p className="mt-1 text-[11px] text-red-200/80">Reason: {group.reason}</p>}
      </div>
    );
  }

  if (group.kind === "order_timeline") {
    if (!group.events?.length) return null;
    const isDemo = group.events.some((e) => e.demo_mode);
    return (
      <div className="mt-2.5 ml-0 w-full max-w-full overflow-hidden rounded-xl border border-[#242424] bg-[#141414] sm:ml-9 sm:max-w-md">
        <div className="flex items-center justify-between border-b border-[#222222] bg-[#181818] px-3 py-2 text-xs">
          <span className="font-semibold text-white">{group.title}</span>
          <div className="flex items-center gap-1.5">
            {isDemo && (
              <span className="rounded-full bg-[#242424] px-2 py-0.5 text-[10px] text-[#A5A5A5]">Simulated</span>
            )}
            <StatusBadge status={group.status} />
          </div>
        </div>
        <div className="space-y-2.5 p-3">
          {group.events.map((ev, i) => (
            <div key={ev.event_id || i} className="flex items-start gap-2.5 text-xs">
              <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-[#F5A623]" />
              <div className="min-w-0 flex-1">
                <p className="font-medium text-white">{ev.message}</p>
                <p className="text-[10px] text-[#7A7A7A]">
                  {ev.status}
                  {ev.created_at ? ` · ${new Date(ev.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (group.kind === "order_tracking") {
    if (group.orders && group.orders.length > 0) {
      return (
        <div className="mt-2.5 ml-0 w-full max-w-full overflow-hidden rounded-xl border border-[#242424] bg-[#141414] sm:ml-9 sm:max-w-md">
          <div className="border-b border-[#222222] bg-[#181818] px-3 py-2 text-xs font-semibold text-white">
            {group.title}
          </div>
          <div className="divide-y divide-[#1f1f1f]">
            {group.orders.map((o) => (
              <button
                key={o.order_id}
                type="button"
                onClick={() => onSendPrompt?.(`Track order ${o.order_id}`)}
                className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-xs transition hover:bg-[#1B1B1B]"
              >
                <div>
                  <p className="font-medium text-white">#{o.order_id.slice(0, 8)}</p>
                  <p className="text-[10px] text-[#8A8A8A]">
                    ₹{Math.round(o.total_amount)}
                    {o.eta_minutes ? ` · ETA ${o.eta_minutes} min` : ""}
                  </p>
                </div>
                <StatusBadge status={o.status} />
              </button>
            ))}
          </div>
        </div>
      );
    }

    return (
      <div className="mt-2.5 ml-0 w-full max-w-full overflow-hidden rounded-xl border border-[#242424] bg-[#141414] sm:ml-9 sm:max-w-md">
        <div className="flex items-center justify-between border-b border-[#222222] bg-[#181818] px-3 py-2 text-xs">
          <span className="font-semibold text-white">{group.title}</span>
          <StatusBadge status={group.status} />
        </div>
        <OrderStepper status={group.status} />
        <div className="flex items-center justify-between border-t border-[#1f1f1f] px-3 py-2 text-[11px] text-[#A5A5A5]">
          <span>{group.eta_minutes ? `ETA ${group.eta_minutes} min` : "Live status"}</span>
          {typeof group.total_amount === "number" && (
            <span className="font-semibold text-[#F5A623]">₹{Math.round(group.total_amount)}</span>
          )}
        </div>
      </div>
    );
  }

  // Cart, Order Preview, Order Confirmation
  if (!group.items?.length) return null;
  const isConfirmation = group.kind === "order_confirmation";
  const isPreview = group.kind === "order_preview";

  return (
    <div className="mt-2.5 ml-0 w-full max-w-full overflow-hidden rounded-xl border border-[#242424] bg-[#141414] sm:ml-9 sm:max-w-md">
      <div className="flex items-center justify-between border-b border-[#222222] bg-[#181818] px-3 py-2 text-xs">
        <span className="flex items-center gap-1.5 font-semibold text-white">
          {isConfirmation ? (
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
          ) : (
            <ShoppingBag className="h-3.5 w-3.5 text-[#F5A623]" />
          )}
          {group.title}
        </span>
        {group.eta_minutes ? (
          <span className="flex items-center gap-1 text-[11px] text-[#A5A5A5]">
            <Clock className="h-3 w-3 text-[#F5A623]" /> {group.eta_minutes} min
          </span>
        ) : null}
      </div>

      {(isPreview || isConfirmation) && (
        <div
          className={`flex items-start gap-2 border-b border-[#222222] px-3 py-2 text-[11px] ${
            isPreview && group.address_missing ? "bg-amber-500/10 text-amber-300" : "bg-[#161616] text-[#CFCFCF]"
          }`}
        >
          <MapPin
            className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${
              isPreview && group.address_missing ? "text-amber-400" : "text-[#F5A623]"
            }`}
          />
          <div className="min-w-0 flex-1">
            <span className="font-medium text-white">
              {isConfirmation ? "Delivering to: " : "Confirm delivery address: "}
            </span>
            {group.delivery_address ? (
              <span>{group.delivery_address}</span>
            ) : (
              <span>No saved address — please reply with your delivery address before placing the order.</span>
            )}
          </div>
        </div>
      )}

      {isPreview && (group.requires_high_value_approval || group.budget_exceeded) && (
        <div className="flex flex-col gap-1 border-b border-[#222222] bg-amber-500/10 px-3 py-2 text-[11px] text-amber-300">
          {group.requires_high_value_approval && (
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              High-value order (&gt; ₹2,000) — explicit confirmation required.
            </span>
          )}
          {group.budget_exceeded && (
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              Exceeds your saved budget{group.user_budget != null ? ` (₹${Math.round(group.user_budget)})` : ""}.
            </span>
          )}
        </div>
      )}

      <div className="divide-y divide-[#1f1f1f]">
        {group.items.map((item) => {
          const dishId = item.dish_id || item.id || "";
          const price = item.price ?? 0;
          const { baseName, variant } = splitDishVariant(item.name);
          return (
            <div key={dishId} className="flex items-center gap-2.5 px-3 py-2">
              <FoodImg
                dishId={dishId}
                dishName={item.name}
                restaurantId={item.restaurant_id ?? group.restaurant_id}
                className="h-11 w-11 shrink-0 rounded-lg"
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <p className="truncate text-xs font-medium text-white">{baseName}</p>
                  {variant && (
                    <span className="shrink-0 rounded bg-[#242424] px-1.5 py-0.5 text-[9px] font-semibold text-[#F5A623]">
                      {variant}
                    </span>
                  )}
                </div>
                {item.restaurant_name && new Set(group.items.map((x) => x.restaurant_name).filter(Boolean)).size > 1 && (
                  <p className="truncate text-[10px] text-[#F5A623]/90">{item.restaurant_name}</p>
                )}
                <p className="text-[11px] text-[#A5A5A5]">
                  {item.quantity ?? 1} × ₹{Math.round(price)}
                </p>
              </div>
              <span className="text-xs font-semibold text-white">
                ₹{Math.round(item.item_total ?? price * (item.quantity ?? 1))}
              </span>
            </div>
          );
        })}
      </div>

      {typeof group.total_amount === "number" && (
        <div className="flex items-center justify-between border-t border-[#222222] bg-[#181818] px-3 py-2 text-xs">
          <span className="text-[#A5A5A5]">
            {isConfirmation && group.order_id ? `Order #${group.order_id.slice(0, 8)}` : "Total"}
          </span>
          <span className="font-semibold text-[#F5A623]">₹{Math.round(group.total_amount)}</span>
        </div>
      )}

      {isPreview && group.confirmation_id && onSendPrompt && (
        <div className="border-t border-[#222222] bg-[#141414] p-2.5">
          <button
            type="button"
            disabled={Boolean(group.address_missing)}
            onClick={() => {
              const addrClause = group.delivery_address
                ? ` delivery_address="${group.delivery_address}", address_confirmed=true`
                : "";
              onSendPrompt(
                group.requires_high_value_approval
                  ? `Yes, I confirm this high-value order and delivery address (confirmation_id=${group.confirmation_id}, high_value_approved=true,${addrClause}).`
                  : `Yes, I confirm this order and delivery address (confirmation_id=${group.confirmation_id},${addrClause}).`
              );
            }}
            className="w-full rounded-lg bg-[#F5A623] py-2 text-xs font-semibold text-black transition hover:bg-[#e09612] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {group.address_missing
              ? "Add Delivery Address to Place Order"
              : group.requires_high_value_approval
                ? "Confirm Address & Place High-Value Order"
                : "Confirm Address & Place Order"}
          </button>
        </div>
      )}
    </div>
  );
}
