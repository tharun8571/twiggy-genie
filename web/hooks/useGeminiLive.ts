"use client";

import { useCallback, useRef, useState } from "react";
import { GoogleGenAI, LiveServerMessage } from "@google/genai";
import { apiFetch } from "@/lib/api";
import type { FoodCardGroup } from "@/components/ChatFoodCards";

export type VoiceState = "idle" | "connecting" | "listening" | "processing" | "speaking" | "error";

export interface VoiceTranscriptItem {
  role: "user" | "assistant";
  content: string;
}

export function useGeminiLive(
  token: string | null,
  threadId: string | null,
  onCartMutated?: () => Promise<void>,
  onTranscript?: (role: "user" | "assistant", content: string) => void,
  recentMessages?: VoiceTranscriptItem[],
  onStructuredCard?: (card: FoodCardGroup) => void,
  onHangUp?: () => void
) {
  const [state, setState] = useState<VoiceState>("idle");
  const [muted, setMuted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [transcripts, setTranscripts] = useState<VoiceTranscriptItem[]>([]);
  const [structuredCards, setStructuredCards] = useState<FoodCardGroup[]>([]);

  const sessionIdRef = useRef<string | null>(null);
  const liveSessionRef = useRef<unknown>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const playCtxRef = useRef<AudioContext | null>(null);
  const nextPlayTimeRef = useRef<number>(0);
  const mutedRef = useRef(false);
  const transcriptsRef = useRef<VoiceTranscriptItem[]>([]);
  const structuredCardsRef = useRef<FoodCardGroup[]>([]);
  const recentMessagesRef = useRef(recentMessages);
  recentMessagesRef.current = recentMessages;
  const onCartMutatedRef = useRef(onCartMutated);
  onCartMutatedRef.current = onCartMutated;
  const onTranscriptRef = useRef(onTranscript);
  onTranscriptRef.current = onTranscript;
  const onStructuredCardRef = useRef(onStructuredCard);
  onStructuredCardRef.current = onStructuredCard;
  const onHangUpRef = useRef(onHangUp);
  onHangUpRef.current = onHangUp;

  const playPcmAudio = (b64: string) => {
    try {
      if (!playCtxRef.current || playCtxRef.current.state === "closed") {
        playCtxRef.current = new AudioContext({ sampleRate: 24000 });
        nextPlayTimeRef.current = 0;
      }
      const ctx = playCtxRef.current;
      const bin = atob(b64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const int16 = new Int16Array(bytes.buffer);
      const float32 = new Float32Array(int16.length);
      for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;

      const buffer = ctx.createBuffer(1, float32.length, 24000);
      buffer.copyToChannel(float32, 0);
      const src = ctx.createBufferSource();
      src.buffer = buffer;
      src.connect(ctx.destination);
      const startAt = Math.max(ctx.currentTime, nextPlayTimeRef.current);
      src.start(startAt);
      nextPlayTimeRef.current = startAt + buffer.duration;
    } catch {
      // ignore audio decode error
    }
  };

  const appendTranscript = (role: "user" | "assistant", content: string) => {
    if (!content.trim()) return;
    const list = transcriptsRef.current;
    const last = list[list.length - 1];
    if (last && last.role === role) {
      list[list.length - 1] = { ...last, content: `${last.content} ${content}`.trim() };
      transcriptsRef.current = [...list];
    } else {
      transcriptsRef.current = [...list, { role, content }];
    }
    setTranscripts([...transcriptsRef.current]);
    onTranscriptRef.current?.(role, content);
  };

  const stop = useCallback(async () => {
    try {
      const s = liveSessionRef.current as { close?: () => void } | null;
      s?.close?.();
    } catch {
      // ignore
    }
    liveSessionRef.current = null;

    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;

    if (audioCtxRef.current && audioCtxRef.current.state !== "closed") {
      await audioCtxRef.current.close().catch(() => {});
    }
    audioCtxRef.current = null;

    if (playCtxRef.current && playCtxRef.current.state !== "closed") {
      await playCtxRef.current.close().catch(() => {});
    }
    playCtxRef.current = null;

    if (sessionIdRef.current && token) {
      const sid = sessionIdRef.current;
      sessionIdRef.current = null;
      await apiFetch(`/api/v1/voice/sessions/${sid}/end`, token, {
        method: "POST",
        body: JSON.stringify({
          transcripts: transcriptsRef.current,
          structured_cards: structuredCardsRef.current,
        }),
      }).catch(() => {});
    }
    setState("idle");
  }, [token]);

  const start = useCallback(async () => {
    if (!token) {
      setError("Please sign in first to use Voice Mode.");
      setState("error");
      return;
    }
    setError(null);
    setState("connecting");
    transcriptsRef.current = [];
    setTranscripts([]);
    structuredCardsRef.current = [];
    setStructuredCards([]);

    try {
      const mic = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = mic;

      const sessionData = await apiFetch<{
        session_id: string;
        ephemeral_token: string;
        model: string;
        api_version: string;
        system_instruction: string;
        tools: unknown[];
      }>("/api/v1/voice/sessions", token, {
        method: "POST",
        body: JSON.stringify({ thread_id: threadId, recent_messages: recentMessagesRef.current || [] }),
      });
      sessionIdRef.current = sessionData.session_id;

      const ai = new GoogleGenAI({
        apiKey: sessionData.ephemeral_token,
        httpOptions: { apiVersion: sessionData.api_version },
      });

      const audioCtx = new AudioContext({ sampleRate: 16000 });
      audioCtxRef.current = audioCtx;

      const live = await ai.live.connect({
        model: sessionData.model,
        config: {
          systemInstruction: sessionData.system_instruction,
          tools: [{ functionDeclarations: sessionData.tools as never[] }],
        },
        callbacks: {
          onopen: () => setState("listening"),
          onmessage: async (msg: LiveServerMessage) => {
            const serverContent = msg.serverContent as {
              interrupted?: boolean;
              turnComplete?: boolean;
              inputTranscription?: { text?: string };
              outputTranscription?: { text?: string };
              modelTurn?: { parts?: Array<{ text?: string; inlineData?: { data?: string } }> };
            } | undefined;
            if (serverContent?.interrupted) {
              setState("listening");
            }
            if (serverContent?.inputTranscription?.text) {
              appendTranscript("user", serverContent.inputTranscription.text);
            }
            if (serverContent?.outputTranscription?.text) {
              appendTranscript("assistant", serverContent.outputTranscription.text);
            }
            const modelTurn = serverContent?.modelTurn;
            if (modelTurn?.parts) {
              setState("speaking");
              for (const part of modelTurn.parts) {
                if (part.text) appendTranscript("assistant", part.text);
                if (part.inlineData?.data) playPcmAudio(part.inlineData.data);
              }
            }
            if (serverContent?.turnComplete) {
              setState("listening");
            }
            const toolCall = msg.toolCall as { functionCalls?: Array<{ id: string; name: string; args?: Record<string, unknown> }> } | undefined;
            if (toolCall?.functionCalls && sessionIdRef.current) {
              setState("processing");
              let shouldHangUp = false;
              const responses = [];
              for (const fc of toolCall.functionCalls) {
                const result = await apiFetch<{ structured_card?: FoodCardGroup; hang_up?: boolean } & Record<string, unknown>>(
                  "/api/v1/voice/tools/execute",
                  token,
                  {
                    method: "POST",
                    body: JSON.stringify({
                      session_id: sessionIdRef.current,
                      tool_name: fc.name,
                      arguments: fc.args || {},
                    }),
                  }
                );
                if (fc.name === "end_voice_call" && result?.hang_up) {
                  shouldHangUp = true;
                }
                if (result?.structured_card) {
                  const incoming = result.structured_card;
                  const existing = [...structuredCardsRef.current];
                  const foundIdx = existing.findIndex((c) => c.kind === incoming.kind);
                  if (foundIdx >= 0) {
                    existing[foundIdx] = incoming;
                  } else {
                    existing.push(incoming);
                  }
                  structuredCardsRef.current = existing;
                  setStructuredCards(existing);
                  onStructuredCardRef.current?.(incoming);
                }
                if (["add_to_cart", "clear_cart", "place_order"].includes(fc.name)) {
                  await onCartMutatedRef.current?.();
                }
                responses.push({ id: fc.id, name: fc.name, response: result });
              }
              const s = liveSessionRef.current as { sendToolResponse?: (r: unknown) => void } | null;
              s?.sendToolResponse?.({ functionResponses: responses });
              if (shouldHangUp) {
                window.setTimeout(() => {
                  void stop();
                  onHangUpRef.current?.();
                }, 1800);
              }
            }
          },
          onerror: (err: unknown) => {
            setError(err instanceof Error ? err.message : "Voice connection error");
            setState("error");
          },
          onclose: () => {
            setState("idle");
          },
        },
      });
      liveSessionRef.current = live;

      // Have Genie start the voice conversation first with a warm food-ordering greeting.
      const greetingOptions = [
        "Hey! I'm your Twiggy Genie assistant to help you order food. What are you craving today?",
        "Hi there! I'm your personal food-ordering assistant from Twiggy Genie. What can I get for you?",
        "Welcome! I'm Genie, your assistant to order delicious food fast. What would you like to eat?",
        "Hello! I'm your Twiggy Genie ordering assistant, ready to find something tasty. What are you in the mood for?",
      ];
      const chosenGreeting = greetingOptions[Math.floor(Math.random() * greetingOptions.length)];
      try {
        const s = live as {
          sendClientContent?: (params: {
            turns: Array<{ role: string; parts: Array<{ text: string }> }>;
            turnComplete: boolean;
          }) => void;
        };
        s.sendClientContent?.({
          turns: [
            {
              role: "user",
              parts: [
                {
                  text: `Greet the user right now in voice by saying warmly and naturally: "${chosenGreeting}"`,
                },
              ],
            },
          ],
          turnComplete: true,
        });
      } catch {
        // If proactive greeting fails, user can still speak normally.
      }

      const source = audioCtx.createMediaStreamSource(mic);
      const processor = audioCtx.createScriptProcessor(4096, 1, 1);
      processor.onaudioprocess = (e) => {
        if (mutedRef.current || !liveSessionRef.current) return;
        const input = e.inputBuffer.getChannelData(0);
        const pcm = new Int16Array(input.length);
        for (let i = 0; i < input.length; i++) {
          pcm[i] = Math.max(-1, Math.min(1, input[i])) * 0x7fff;
        }
        const b64 = btoa(String.fromCharCode(...new Uint8Array(pcm.buffer)));
        const s = liveSessionRef.current as { sendRealtimeInput?: (d: unknown) => void } | null;
        s?.sendRealtimeInput?.({ audio: { data: b64, mimeType: "audio/pcm;rate=16000" } });
      };
      source.connect(processor);
      processor.connect(audioCtx.destination);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Microphone or connection failed");
      setState("error");
    }
  }, [token, threadId]);

  const toggleMute = () => {
    mutedRef.current = !mutedRef.current;
    setMuted(mutedRef.current);
  };

  return { state, muted, error, transcripts, structuredCards, start, stop, toggleMute };
}
