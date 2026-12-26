"use client";

import { useState } from "react";
import { Minus, Plus, ShoppingBag, Trash2, X, CheckCircle2 } from "lucide-react";
import { apiFetch, CartData, splitDishVariant } from "@/lib/api";
import { OrderTrackingCard } from "@/components/OrderTrackingCard";

interface CartDrawerProps {
  open: boolean;
  onClose: () => void;
  cart: CartData | null;
  token: string | null;
  onRefreshCart: () => Promise<void>;
}

export function CartDrawer({ open, onClose, cart, token, onRefreshCart }: CartDrawerProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ confirmation_id: string; total_amount: number; delivery_estimate: { estimated_delivery_minutes: number } } | null>(null);
  const [placedOrder, setPlacedOrder] = useState<{ order_id: string; status: string; total_amount: number } | null>(null);

  if (!open) return null;

  const updateQty = async (itemId: string, qty: number) => {
    if (!token) return;
    setLoading(true);
    setError(null);
    setPreview(null);
    try {
      if (qty <= 0) {
        await apiFetch(`/api/v1/cart/items/${itemId}`, token, { method: "DELETE" });
      } else {
        await apiFetch(`/api/v1/cart/items/${itemId}`, token, {
          method: "PATCH",
          body: JSON.stringify({ quantity: qty }),
        });
      }
      await onRefreshCart();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to update cart");
    } finally {
      setLoading(false);
    }
  };

  const handleClearCart = async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    setPreview(null);
    try {
      await apiFetch("/api/v1/cart", token, { method: "DELETE" });
      await onRefreshCart();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to clear cart");
    } finally {
      setLoading(false);
    }
  };

  const handlePreview = async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ confirmation_id: string; total_amount: number; delivery_estimate: { estimated_delivery_minutes: number } }>(
        "/api/v1/orders/preview",
        token,
        { method: "POST", body: JSON.stringify({ high_value_approved: true }) }
      );
      setPreview(res);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Preview failed");
    } finally {
      setLoading(false);
    }
  };

  const handlePlace = async () => {
    if (!token || !preview) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ order_id: string; status: string; total_amount: number }>(
        "/api/v1/orders/place",
        token,
        { method: "POST", body: JSON.stringify({ confirmation_id: preview.confirmation_id }) }
      );
      setPlacedOrder(res);
      setPreview(null);
      await onRefreshCart();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Order placement failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-md flex-col border-l border-[#303030] bg-[#141414] p-5">
        <div className="flex items-center justify-between border-b border-[#303030] pb-4">
          <div className="flex items-center gap-2">
            <ShoppingBag className="h-5 w-5 text-[#F5A623]" />
            <h2 className="text-lg font-semibold">Your Cart</h2>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 text-[#A5A5A5] hover:bg-[#242424] hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto py-4">
          {error && <div className="mb-3 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}

          {placedOrder && (
            <div className="mb-4 space-y-3">
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm">
                <div className="flex items-center gap-2 font-semibold text-emerald-300">
                  <CheckCircle2 className="h-4 w-4" /> Order Placed!
                </div>
                <p className="mt-1 text-[#A5A5A5]">Order ID: {placedOrder.order_id.slice(0, 8)}... · ₹{placedOrder.total_amount}</p>
              </div>
              <OrderTrackingCard orderId={placedOrder.order_id} token={token} />
            </div>
          )}

          {!cart || cart.items.length === 0 ? (
            <div className="flex h-48 flex-col items-center justify-center text-center text-[#A5A5A5]">
              <ShoppingBag className="mb-2 h-10 w-10 opacity-40" />
              <p className="text-sm">Your cart is empty.</p>
              <p className="text-xs">Add dishes from the menu or ask Genie!</p>
            </div>
          ) : (
            <div className="space-y-3">
              {cart.restaurant && (
                <div className="rounded-lg bg-[#1B1B1B] px-3 py-2 text-xs text-[#A5A5A5]">
                  From <span className="font-medium text-white">{cart.restaurant.name}</span> · {cart.restaurant.city}
                </div>
              )}
              {cart.items.map((item) => {
                const { baseName, variant } = splitDishVariant(item.dish_name);
                const isMulti = new Set(cart.items.map((x) => x.restaurant_name).filter(Boolean)).size > 1;
                return (
                <div key={item.id} className="flex items-center justify-between rounded-xl border border-[#303030] bg-[#1B1B1B] p-3">
                  <div className="min-w-0 pr-2">
                    <div className="flex items-center gap-1.5">
                      <p className="truncate text-sm font-medium">{baseName}</p>
                      {variant && (
                        <span className="shrink-0 rounded bg-[#242424] px-1.5 py-0.5 text-[10px] font-semibold text-[#F5A623]">
                          {variant}
                        </span>
                      )}
                    </div>
                    {isMulti && item.restaurant_name && (
                      <p className="truncate text-[10px] text-[#F5A623]/90">{item.restaurant_name}</p>
                    )}
                    <p className="text-xs text-[#A5A5A5]">₹{item.unit_price} × {item.quantity}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button disabled={loading} onClick={() => updateQty(item.id, item.quantity - 1)} className="rounded-md bg-[#242424] p-1 hover:bg-[#303030]">
                      {item.quantity === 1 ? <Trash2 className="h-3.5 w-3.5 text-red-400" /> : <Minus className="h-3.5 w-3.5" />}
                    </button>
                    <span className="w-5 text-center text-sm">{item.quantity}</span>
                    <button disabled={loading} onClick={() => updateQty(item.id, item.quantity + 1)} className="rounded-md bg-[#242424] p-1 hover:bg-[#303030]">
                      <Plus className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                );
              })}
            </div>
          )}
        </div>

        {cart && cart.items.length > 0 && (
          <div className="border-t border-[#303030] pt-4">
            <div className="mb-3 flex items-center justify-between text-sm">
              <span className="text-[#A5A5A5]">Total</span>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  disabled={loading}
                  onClick={handleClearCart}
                  className="text-xs text-red-400 hover:underline disabled:opacity-50"
                >
                  Clear Cart
                </button>
                <span className="text-base font-semibold text-white">₹{cart.total_amount}</span>
              </div>
            </div>
            {preview ? (
              <div className="space-y-2">
                <p className="text-xs text-[#A5A5A5]">
                  Estimated delivery: <span className="text-white">{preview.delivery_estimate.estimated_delivery_minutes} mins</span>
                </p>
                <button
                  disabled={loading}
                  onClick={handlePlace}
                  className="w-full rounded-xl bg-emerald-500 py-3 text-sm font-semibold text-black transition hover:bg-emerald-400 disabled:opacity-50"
                >
                  {loading ? "Placing Order..." : `Confirm & Place Order (₹${preview.total_amount})`}
                </button>
              </div>
            ) : (
              <button
                disabled={loading}
                onClick={handlePreview}
                className="w-full rounded-xl bg-[#F5A623] py-3 text-sm font-semibold text-black transition hover:bg-[#e09612] disabled:opacity-50"
              >
                {loading ? "Validating..." : "Preview Order"}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
