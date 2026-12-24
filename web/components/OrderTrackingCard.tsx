"use client";

import { CheckCircle2, Clock, Radio } from "lucide-react";
import { useOrderTracking } from "@/hooks/useOrderTracking";

interface OrderTrackingCardProps {
  orderId: string;
  token: string | null;
}

export function OrderTrackingCard({ orderId, token }: OrderTrackingCardProps) {
  const { status, events, etaMinutes } = useOrderTracking(orderId, token);
  const isDemo = events.some((e) => e.demo_mode);

  return (
    <div className="rounded-xl border border-[#303030] bg-[#1B1B1B] p-4 text-xs">
      <div className="flex items-center justify-between border-b border-[#303030] pb-2.5">
        <div className="flex items-center gap-2">
          <Radio className="h-3.5 w-3.5 animate-pulse text-[#F5A623]" />
          <span className="font-semibold text-white">Live Order Tracking</span>
        </div>
        <span className="rounded-full bg-[#F5A623]/20 px-2.5 py-0.5 text-[11px] font-semibold text-[#F5A623]">
          {status}
        </span>
      </div>

      <div className="mt-2.5 flex items-center justify-between text-[#A5A5A5]">
        <span>Order #{orderId.slice(0, 8)}</span>
        {etaMinutes != null && (
          <span className="flex items-center gap-1">
            <Clock className="h-3 w-3" /> ~{etaMinutes} mins
          </span>
        )}
      </div>

      {isDemo && (
        <p className="mt-1.5 text-[10px] text-amber-300/80">Simulated tracking (demo mode)</p>
      )}

      <div className="mt-3 space-y-2">
        {events.map((ev) => (
          <div key={ev.event_id} className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
            <div>
              <p className="font-medium text-white">{ev.new_status}</p>
              <p className="text-[#A5A5A5]">{ev.message}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
