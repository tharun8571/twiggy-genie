"use client";

import { useEffect, useRef, useState } from "react";
import { API_BASE } from "@/lib/api";

export interface TrackingEvent {
  event_id: string;
  order_id: string;
  previous_status: string | null;
  new_status: string;
  message: string;
  created_at: string;
  demo_mode?: boolean;
}

export function useOrderTracking(orderId: string | null, token: string | null) {
  const [status, setStatus] = useState<string>("PLACED");
  const [events, setEvents] = useState<TrackingEvent[]>([]);
  const [etaMinutes, setEtaMinutes] = useState<number | null>(null);
  const lastEventIdRef = useRef<string | null>(null);
  const seenIdsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!orderId || !token) return;
    let cancelled = false;
    const controller = new AbortController();

    const connect = async () => {
      try {
        const headers: Record<string, string> = {
          Authorization: `Bearer ${token}`,
        };
        if (lastEventIdRef.current) {
          headers["Last-Event-ID"] = lastEventIdRef.current;
        }
        const res = await fetch(`${API_BASE}/api/v1/orders/${orderId}/events`, {
          headers,
          signal: controller.signal,
        });
        if (!res.ok || !res.body) return;

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!cancelled) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() || "";

          for (const block of blocks) {
            const idMatch = block.match(/^id: (.+)$/m);
            const eventMatch = block.match(/^event: (.+)$/m);
            const dataMatch = block.match(/^data: (.+)$/m);
            if (!eventMatch || !dataMatch) continue;
            const evType = eventMatch[1].trim();
            const data = JSON.parse(dataMatch[1]);

            if (evType === "order.snapshot") {
              setStatus(data.status);
              if (data.estimated_delivery_minutes != null) {
                setEtaMinutes(data.estimated_delivery_minutes);
              }
              const list = (data.events || []) as TrackingEvent[];
              list.forEach((e) => seenIdsRef.current.add(e.event_id));
              if (list.length > 0) lastEventIdRef.current = list[list.length - 1].event_id;
              setEvents(list);
            } else if (evType.startsWith("order.")) {
              const ev = data as TrackingEvent;
              if (!seenIdsRef.current.has(ev.event_id)) {
                seenIdsRef.current.add(ev.event_id);
                lastEventIdRef.current = idMatch ? idMatch[1].trim() : ev.event_id;
                setStatus(ev.new_status);
                setEvents((prev) => [...prev, ev]);
              }
            }
          }
        }
      } catch {
        // aborted or disconnected
      }
    };

    connect();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [orderId, token]);

  return { status, events, etaMinutes };
}
