"use client";

import { useCallback, useEffect, useState } from "react";
import { Bot, Brain, MessageSquare, Mic, Plus, Send, Sparkles, Trash2, Wrench, X } from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";
import { VoicePanel } from "@/components/voice/VoicePanel";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  tools?: string[];
}

interface ThreadItem {
  id: string;
  title: string;
  updated_at: string;
}

interface MemoryItem {
  id: string;
  memory_key: string;
  memory_value: string;
}

interface GenieChatProps {
  token: string | null;
  onCartMutated: () => Promise<void>;
  inline?: boolean;
}

const SUGGESTED_PROMPTS = [
  "Find vegetarian food under ₹250",
  "Show Jain-friendly restaurants",
  "Find something spicy in Bengaluru",
  "Show my cart",
];

export function GenieChat({ token, onCartMutated, inline = false }: GenieChatProps) {
  const [open, setOpen] = useState(inline);
  const [input, setInput] = useState("");
  const [threads, setThreads] = useState<ThreadItem[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [showMemories, setShowMemories] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [activeTool, setActiveTool] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([
    { role: "assistant", content: "Hey! I'm Genie. What are you craving today?" },
  ]);

  const loadThreads = useCallback(async () => {
    if (!token) return;
    try {
      const rows = await apiFetch<ThreadItem[]>("/api/v1/threads", token);
      setThreads(rows);
    } catch {
      // ignore
    }
  }, [token]);

  const loadMemories = useCallback(async () => {
    if (!token) return;
    try {
      const rows = await apiFetch<MemoryItem[]>("/api/v1/memories", token);
      setMemories(rows);
    } catch {
      // ignore
    }
  }, [token]);

  useEffect(() => {
    if (token) {
      loadThreads();
      loadMemories();
    } else {
      setThreads([]);
      setActiveThreadId(null);
      setMemories([]);
    }
  }, [token, loadThreads, loadMemories]);

  const selectThread = async (threadId: string) => {
    if (!token) return;
    setActiveThreadId(threadId);
    try {
      const rows = await apiFetch<{ role: "user" | "assistant"; content: string; metadata?: { tools?: string[] } }[]>(
        `/api/v1/threads/${threadId}/messages`,
        token
      );
      if (rows.length === 0) {
        setMessages([{ role: "assistant", content: "Hey! I'm Genie. What are you craving today?" }]);
      } else {
        setMessages(rows.map((r) => ({ role: r.role, content: r.content, tools: r.metadata?.tools })));
      }
    } catch {
      // ignore
    }
  };

  const createNewChat = async () => {
    if (!token) return;
    const t = await apiFetch<ThreadItem>("/api/v1/threads", token, {
      method: "POST",
      body: JSON.stringify({ title: "New Chat" }),
    });
    setThreads((prev) => [t, ...prev]);
    setActiveThreadId(t.id);
    setMessages([{ role: "assistant", content: "Hey! I'm Genie. What are you craving today?" }]);
  };

  const deleteThread = async (e: React.MouseEvent, threadId: string) => {
    e.stopPropagation();
    if (!token) return;
    try {
      await apiFetch(`/api/v1/threads/${threadId}`, token, { method: "DELETE" });
    } catch {
      // already deleted
    }
    setThreads((prev) => prev.filter((t) => t.id !== threadId));
    if (activeThreadId === threadId) {
      setActiveThreadId(null);
      setMessages([{ role: "assistant", content: "Hey! I'm Genie. What are you craving today?" }]);
    }
  };

  const deleteMemory = async (memoryId: string) => {
    if (!token) return;
    await apiFetch(`/api/v1/memories/${memoryId}`, token, { method: "DELETE" });
    setMemories((prev) => prev.filter((m) => m.id !== memoryId));
  };

  const sendMessage = async (text: string) => {
    if (!text.trim() || loading) return;
    if (!token) {
      setMessages((prev) => [
        ...prev,
        { role: "user", content: text },
        { role: "assistant", content: "Please Sign In in the top bar first so I can save your chat & access your cart." },
      ]);
      setInput("");
      return;
    }

    let threadId = activeThreadId;
    if (!threadId) {
      const created = await apiFetch<ThreadItem>("/api/v1/threads", token, {
        method: "POST",
        body: JSON.stringify({ title: "New Chat" }),
      });
      threadId = created.id;
      setActiveThreadId(threadId);
      setThreads((prev) => [created, ...prev]);
    }

    const userMsg = text.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: userMsg }, { role: "assistant", content: "", tools: [] }]);
    setLoading(true);

    try {
      const res = await fetch(`${API_BASE}/api/v1/threads/${threadId}/messages`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ message: userMsg }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.error?.message || errData?.detail || `Request failed (${res.status})`);
      }
      if (!res.body) throw new Error("No stream body");
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let mutatedCart = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const block of lines) {
          const eventMatch = block.match(/^event: (.+)$/m);
          const dataMatch = block.match(/^data: (.+)$/m);
          if (!eventMatch || !dataMatch) continue;
          const eventType = eventMatch[1].trim();
          const data = JSON.parse(dataMatch[1]);

          if (eventType === "tool_started") {
            setActiveTool(data.tool);
            if (["add_to_cart", "place_order"].includes(data.tool)) mutatedCart = true;
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last.role === "assistant") {
                last.tools = Array.from(new Set([...(last.tools || []), data.tool]));
              }
              return copy;
            });
          } else if (eventType === "tool_completed") {
            setActiveTool(null);
          } else if (eventType === "text") {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last.role === "assistant") last.content += data.delta;
              return copy;
            });
          } else if (eventType === "error") {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last.role === "assistant") last.content = data.message || "Something went wrong.";
              return copy;
            });
          }
        }
      }

      await loadThreads();
      await loadMemories();
      if (mutatedCart) await onCartMutated();
    } catch (e: unknown) {
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1].content = e instanceof Error ? e.message : "Failed to reach Genie.";
        return copy;
      });
    } finally {
      setActiveTool(null);
      setLoading(false);
    }
  };

  return (
    <>
      {!inline && !open && (
        <button
          onClick={() => setOpen(true)}
          className="fixed bottom-6 right-6 z-40 flex items-center gap-2 rounded-full bg-[#F5A623] px-5 py-3.5 text-sm font-semibold text-black shadow-lg shadow-[#F5A623]/20 transition hover:scale-105"
        >
          <Sparkles className="h-4 w-4" />
          Ask Genie
        </button>
      )}

      {(inline || open) && (
        <div
          className={
            inline
              ? "flex h-full w-full overflow-hidden rounded-2xl border border-[#303030] bg-[#141414] shadow-xl"
              : "fixed bottom-5 right-5 z-50 flex h-[540px] w-[380px] max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-[#303030] bg-[#141414] shadow-2xl"
          }
        >
          {inline && token && (
            <aside className="hidden w-64 shrink-0 flex-col border-r border-[#303030] bg-[#111111] md:flex">
              <div className="p-3">
                <button
                  onClick={createNewChat}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#F5A623] py-2 text-xs font-semibold text-black hover:bg-[#e09612]"
                >
                  <Plus className="h-4 w-4" /> New Chat
                </button>
              </div>
              <div className="flex-1 space-y-1 overflow-y-auto px-2">
                {threads.map((t) => (
                  <div
                    key={t.id}
                    onClick={() => selectThread(t.id)}
                    className={`group flex cursor-pointer items-center justify-between rounded-lg px-2.5 py-2 text-xs ${
                      activeThreadId === t.id ? "bg-[#242424] text-white" : "text-[#A5A5A5] hover:bg-[#1B1B1B] hover:text-white"
                    }`}
                  >
                    <span className="flex items-center gap-2 truncate">
                      <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[#F5A623]" />
                      <span className="truncate">{t.title}</span>
                    </span>
                    <button onClick={(e) => deleteThread(e, t.id)} className="opacity-0 group-hover:opacity-100 text-red-400">
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <div className="border-t border-[#303030] p-3">
                <button
                  onClick={() => setShowMemories(!showMemories)}
                  className="flex w-full items-center justify-between rounded-lg bg-[#1B1B1B] px-3 py-2 text-xs text-[#A5A5A5] hover:text-white"
                >
                  <span className="flex items-center gap-2">
                    <Brain className="h-3.5 w-3.5 text-[#F5A623]" /> Saved Memory
                  </span>
                  <span>{memories.length}</span>
                </button>
              </div>
            </aside>
          )}

          <div className="flex flex-1 flex-col overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#303030] bg-[#1B1B1B] px-4 py-3">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F5A623]/20 text-[#F5A623]">
                  <Bot className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold">Twiggy Genie</p>
                  <p className="text-[11px] text-[#A5A5A5]">
                    {activeTool ? `Calling ${activeTool}...` : "Persistent Memory + FastMCP"}
                  </p>
                </div>
              </div>
              {!inline && (
                <button onClick={() => setOpen(false)} className="rounded-lg p-1 text-[#A5A5A5] hover:bg-[#242424] hover:text-white">
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>

            {showMemories && (
              <div className="border-b border-[#303030] bg-[#181818] p-3 text-xs">
                <div className="mb-2 flex items-center justify-between font-semibold">
                  <span>Saved Food Preferences</span>
                  <button onClick={() => setShowMemories(false)} className="text-[#A5A5A5] hover:text-white">Close</button>
                </div>
                {memories.length === 0 ? (
                  <p className="text-[#A5A5A5]">No saved preferences yet. Tell Genie what you like!</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {memories.map((m) => (
                      <span key={m.id} className="inline-flex items-center gap-1.5 rounded-full border border-[#303030] bg-[#242424] px-2.5 py-1">
                        <span className="text-[#F5A623]">{m.memory_key}:</span> {String(m.memory_value)}
                        <button onClick={() => deleteMemory(m.id)} className="text-red-400 hover:text-red-300">×</button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="flex-1 space-y-3 overflow-y-auto p-4">
              {messages.map((m, idx) => (
                <div key={idx} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                  {m.tools && m.tools.length > 0 && (
                    <div className="mb-1 flex flex-wrap gap-1">
                      {m.tools.map((t) => (
                        <span key={t} className="inline-flex items-center gap-1 rounded-full bg-[#242424] px-2 py-0.5 text-[10px] text-[#F5A623]">
                          <Wrench className="h-2.5 w-2.5" /> {t}
                        </span>
                      ))}
                    </div>
                  )}
                  <div
                    className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-sm ${
                      m.role === "user" ? "bg-[#F5A623] text-black font-medium" : "bg-[#1B1B1B] text-white border border-[#303030]"
                    }`}
                  >
                    {m.content || (loading && idx === messages.length - 1 ? "Thinking..." : "")}
                  </div>
                </div>
              ))}
            </div>

            <div className="flex gap-1.5 overflow-x-auto border-t border-[#303030] px-3 py-2">
              {SUGGESTED_PROMPTS.map((p) => (
                <button
                  key={p}
                  onClick={() => sendMessage(p)}
                  className="shrink-0 rounded-full border border-[#303030] bg-[#1B1B1B] px-2.5 py-1 text-[11px] text-[#A5A5A5] hover:border-[#F5A623] hover:text-white"
                >
                  {p}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(input);
              }}
              className="flex items-center gap-2 border-t border-[#303030] bg-[#1B1B1B] p-3"
            >
              <button
                type="button"
                onClick={() => setVoiceOpen(true)}
                title="Start Gemini Live Voice"
                className="rounded-lg p-2 text-[#F5A623] hover:bg-[#242424]"
              >
                <Mic className="h-4 w-4" />
              </button>
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask Genie to order food..."
                className="flex-1 bg-transparent text-sm text-white placeholder-[#A5A5A5] focus:outline-none"
              />
              <button
                type="submit"
                disabled={loading || !input.trim()}
                className="rounded-lg bg-[#F5A623] p-2 text-black transition hover:bg-[#e09612] disabled:opacity-40"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>
      )}
      <VoicePanel
        open={voiceOpen}
        onClose={() => {
          setVoiceOpen(false);
          setTimeout(() => {
            loadThreads();
          }, 500);
        }}
        token={token}
        threadId={activeThreadId}
        onCartMutated={onCartMutated}
        recentMessages={messages.slice(-12).map((m) => ({ role: m.role, content: m.content }))}
        onTranscript={(role, content) =>
          setMessages((prev) => {
            const last = prev[prev.length - 1];
            if (last && last.role === role) {
              const copy = [...prev];
              copy[copy.length - 1] = { ...last, content: `${last.content} ${content}`.trim() };
              return copy;
            }
            return [...prev, { role, content }];
          })
        }
      />
    </>
  );
}
