"use client";

import { useEffect, useState } from "react";
import { Maximize2, Mic, MicOff, Minimize2, PhoneOff, Sparkles, X } from "lucide-react";
import { useGeminiLive } from "@/hooks/useGeminiLive";
import { ChatFoodCards, FoodCardGroup } from "@/components/ChatFoodCards";

interface VoicePanelProps {
  open: boolean;
  onClose: () => void;
  token: string | null;
  threadId: string | null;
  onCartMutated?: () => Promise<void>;
  onTranscript?: (role: "user" | "assistant", content: string) => void;
  onStructuredCard?: (card: FoodCardGroup) => void;
  recentMessages?: Array<{ role: "user" | "assistant"; content: string }>;
}

export function VoicePanel({
  open,
  onClose,
  token,
  threadId,
  onCartMutated,
  onTranscript,
  onStructuredCard,
  recentMessages,
}: VoicePanelProps) {
  const [minimized, setMinimized] = useState(false);
  const { state, muted, error, transcripts, structuredCards, start, stop, toggleMute } = useGeminiLive(
    token,
    threadId,
    onCartMutated,
    onTranscript,
    recentMessages,
    onStructuredCard,
    onClose
  );

  useEffect(() => {
    if (open) {
      start();
    }
    return () => {
      stop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  if (!open) return null;

  const statusLabel: Record<string, string> = {
    idle: "Ready",
    connecting: "Connecting to Genie Live...",
    listening: "Listening... speak naturally",
    processing: "Running Twiggy tools...",
    speaking: "Genie is speaking...",
    error: "Connection error",
  };

  if (minimized) {
    return (
      <div className="fixed bottom-5 right-5 z-50 flex items-center gap-3 rounded-full border border-[#F5A623]/50 bg-[#1B1B1B] px-4 py-2.5 shadow-2xl">
        <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[#F5A623]" />
        <span className="text-xs font-medium text-white">{statusLabel[state]}</span>
        <button onClick={toggleMute} className="rounded-full bg-[#242424] p-1.5 text-white hover:bg-[#303030]">
          {muted ? <MicOff className="h-3.5 w-3.5 text-amber-300" /> : <Mic className="h-3.5 w-3.5" />}
        </button>
        <button onClick={() => setMinimized(false)} title="Expand" className="rounded-full bg-[#242424] p-1.5 text-white hover:bg-[#303030]">
          <Maximize2 className="h-3.5 w-3.5" />
        </button>
        <button
          onClick={() => {
            stop();
            onClose();
          }}
          title="End Voice"
          className="rounded-full bg-red-500 p-1.5 text-white hover:bg-red-600"
        >
          <PhoneOff className="h-3.5 w-3.5" />
        </button>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-2 backdrop-blur-sm sm:p-4">
      <div className="flex max-h-[92dvh] w-full max-w-lg flex-col overflow-hidden rounded-2xl border border-[#303030] bg-[#141414] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#303030] bg-[#1B1B1B] px-5 py-4">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-[#F5A623]" />
            <h3 className="text-base font-semibold">Genie Live Voice</h3>
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={() => setMinimized(true)}
              title="Minimize"
              className="rounded-lg p-1 text-[#A5A5A5] hover:bg-[#242424] hover:text-white"
            >
              <Minimize2 className="h-4 w-4" />
            </button>
            <button
              onClick={() => {
                stop();
                onClose();
              }}
              className="rounded-lg p-1 text-[#A5A5A5] hover:bg-[#242424] hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="flex flex-col items-center justify-center px-6 py-8">
          <div
            className={`relative flex h-28 w-28 items-center justify-center overflow-hidden rounded-full border-2 transition ${
              state === "listening"
                ? "border-[#8B5CF6] bg-[#7C3AED]/15 shadow-[0_0_24px_rgba(139,92,246,0.35)]"
                : state === "speaking"
                ? "border-[#60A5FA] bg-[#6366F1]/20 shadow-[0_0_28px_rgba(99,102,241,0.45)]"
                : "border-[#8B5CF6]/40 bg-[#7C3AED]/10"
            }`}
          >
            <video
              src="/chat-bot-loader.webm"
              autoPlay
              loop
              muted
              playsInline
              className="h-full w-full object-cover"
            />
          </div>
          <p className="mt-4 text-sm font-medium text-white">{statusLabel[state]}</p>
          {error && <p className="mt-2 text-center text-xs text-red-400">{error}</p>}
        </div>

        {structuredCards.length > 0 && (
          <div className="max-h-64 space-y-2 overflow-y-auto border-t border-[#262626] bg-[#0D0D0D] px-3 py-3 [&_.ml-9]:ml-0">
            {structuredCards.map((card, i) => (
              <ChatFoodCards
                key={`${card.kind}-${i}`}
                group={card}
                token={token}
                onCartMutated={onCartMutated}
              />
            ))}
          </div>
        )}

        {transcripts.length > 0 && (
          <div className="max-h-40 space-y-2 overflow-y-auto border-t border-[#303030] bg-[#111111] p-4 text-xs">
            {transcripts.map((t, i) => (
              <div key={i} className={t.role === "user" ? "text-[#F5A623]" : "text-white"}>
                <span className="font-semibold">{t.role === "user" ? "You: " : "Genie: "}</span>
                {t.content}
              </div>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-center gap-3 border-t border-[#303030] bg-[#1B1B1B] p-3 sm:gap-4 sm:p-4">
          <button
            onClick={toggleMute}
            className={`flex items-center gap-2 rounded-full px-4 py-2.5 text-xs font-semibold ${
              muted ? "bg-amber-500/20 text-amber-300" : "bg-[#242424] text-white hover:bg-[#303030]"
            }`}
          >
            {muted ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            {muted ? "Unmute" : "Mute"}
          </button>
          <button
            onClick={() => {
              stop();
              onClose();
            }}
            className="flex items-center gap-2 rounded-full bg-red-500 px-5 py-2.5 text-xs font-semibold text-white hover:bg-red-600"
          >
            <PhoneOff className="h-4 w-4" />
            End Voice
          </button>
        </div>
      </div>
    </div>
  );
}
