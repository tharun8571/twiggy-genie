"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowUp, Brain, MessageSquare, Mic, Plug, Plus, Sparkles, Trash2, Wrench, X } from "lucide-react";
import { API_BASE, apiFetch, tryRefreshToken } from "@/lib/api";
import { VoicePanel } from "@/components/voice/VoicePanel";
import { ChatFoodCards, FoodCardGroup } from "@/components/ChatFoodCards";
import { McpConnectModal } from "@/components/McpConnectModal";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  tools?: string[];
  toolMode?: "native" | "mcp";
  structuredCards?: FoodCardGroup[];
}

function renderInlineMarkdown(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={i} className="rounded bg-[#222222] px-1.5 py-0.5 font-mono text-[12px] text-[#F5A623]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

function FormattedText({ text }: { text: string }) {
  const lines = text.split("\n");
  return (
    <div className="space-y-1">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="h-1" />;
        const bullet = trimmed.match(/^[-*]\s+(.+)$/);
        if (bullet) {
          return (
            <div key={i} className="flex items-start gap-2 pl-1">
              <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-[#F5A623]" />
              <span>{renderInlineMarkdown(bullet[1])}</span>
            </div>
          );
        }
        return <p key={i}>{renderInlineMarkdown(line)}</p>;
      })}
    </div>
  );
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
  userEmail?: string | null;
  userCity?: string | null;
  userDiet?: string | null;
  userBudget?: number | null;
  onCartMutated: () => Promise<void>;
  inline?: boolean;
  sidebarOpen?: boolean;
  onSidebarOpenChange?: (open: boolean) => void;
  toolMode?: "native" | "mcp";
  onToolModeChange?: (mode: "native" | "mcp") => void;
}

function buildSuggestedPrompts(city?: string | null, diet?: string | null, budget?: number | null): string[] {
  const cleanCity = city?.trim();
  const d = diet?.toLowerCase();
  const dietLabel = d === "jain" ? "Jain" : d === "veg" ? "vegetarian" : d === "eggetarian" ? "eggetarian" : d === "nonveg" ? "popular" : "veg";
  const maxBudget = budget && budget > 0 ? Math.round(budget) : 250;
  return [
    `Find ${dietLabel} food under ₹${maxBudget}`,
    cleanCity
      ? d === "jain" || d === "veg"
        ? `Show ${dietLabel}-friendly restaurants in ${cleanCity}`
        : `Show top-rated restaurants in ${cleanCity}`
      : "Show Jain-friendly restaurants",
    cleanCity ? `Find something spicy in ${cleanCity}` : "Find something spicy nearby",
  ];
}

export function GenieChat({
  token,
  userEmail = null,
  userCity = null,
  userDiet = null,
  userBudget = null,
  onCartMutated,
  inline = false,
  sidebarOpen: controlledSidebarOpen,
  onSidebarOpenChange,
  toolMode = "native",
  onToolModeChange,
}: GenieChatProps) {
  const suggestedPrompts = buildSuggestedPrompts(userCity, userDiet, userBudget);
  const [open, setOpen] = useState(inline);
  const [internalSidebarOpen, setInternalSidebarOpen] = useState(false);
  const [mcpGuideOpen, setMcpGuideOpen] = useState(false);
  const sidebarOpen = controlledSidebarOpen ?? internalSidebarOpen;
  const setSidebarOpen = useCallback(
    (next: boolean) => {
      if (onSidebarOpenChange) {
        onSidebarOpenChange(next);
      } else {
        setInternalSidebarOpen(next);
      }
    },
    [onSidebarOpenChange]
  );

  const [input, setInput] = useState("");
  const [threads, setThreads] = useState<ThreadItem[]>([]);
  const [threadsLoading, setThreadsLoading] = useState(false);
  const [threadsError, setThreadsError] = useState<string | null>(null);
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
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken) return;
    setThreadsLoading(true);
    setThreadsError(null);
    try {
      const rows = await apiFetch<ThreadItem[]>("/api/v1/threads", activeToken);
      setThreads(rows);
    } catch (err) {
      setThreadsError(err instanceof Error ? err.message : "Could not load past chats.");
    } finally {
      setThreadsLoading(false);
    }
  }, [token]);

  const loadMemories = useCallback(async () => {
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken) return;
    try {
      const rows = await apiFetch<MemoryItem[]>("/api/v1/memories", activeToken);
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
      setThreadsError(null);
      setActiveThreadId(null);
      setMemories([]);
    }
  }, [token, loadThreads, loadMemories]);

  // Always refresh past threads when the user opens the drawer
  useEffect(() => {
    if (sidebarOpen && token) {
      loadThreads();
      loadMemories();
    }
  }, [sidebarOpen, token, loadThreads, loadMemories]);

  const selectThread = async (threadId: string) => {
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken) return;
    setActiveThreadId(threadId);
    setSidebarOpen(false);
    try {
      const rows = await apiFetch<
        {
          role: "user" | "assistant";
          content: string;
          metadata?: {
            tools?: string[];
            tool_mode?: "native" | "mcp";
            food_cards?: FoodCardGroup;
            structured_cards?: FoodCardGroup[];
          };
        }[]
      >(`/api/v1/threads/${threadId}/messages`, activeToken);
      if (rows.length === 0) {
        setMessages([{ role: "assistant", content: "Hey! I'm Genie. What are you craving today?" }]);
      } else {
        setMessages(
          rows.map((r) => ({
            role: r.role,
            content: r.content,
            tools: r.metadata?.tools,
            toolMode: r.metadata?.tool_mode,
            structuredCards:
              r.metadata?.structured_cards || (r.metadata?.food_cards ? [r.metadata.food_cards] : undefined),
          }))
        );
      }
    } catch {
      setMessages([{ role: "assistant", content: "Could not load messages for this chat." }]);
    }
  };

  const createNewChat = async () => {
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken) return;
    try {
      const t = await apiFetch<ThreadItem>("/api/v1/threads", activeToken, {
        method: "POST",
        body: JSON.stringify({ title: "New Chat" }),
      });
      setThreads((prev) => [t, ...prev]);
      setActiveThreadId(t.id);
      setMessages([{ role: "assistant", content: "Hey! I'm Genie. What are you craving today?" }]);
      setSidebarOpen(false);
    } catch (err) {
      setThreadsError(err instanceof Error ? err.message : "Could not create chat.");
    }
  };

  const deleteThread = async (e: React.MouseEvent, threadId: string) => {
    e.stopPropagation();
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken) return;
    try {
      await apiFetch(`/api/v1/threads/${threadId}`, activeToken, { method: "DELETE" });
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
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken) return;
    await apiFetch(`/api/v1/memories/${memoryId}`, activeToken, { method: "DELETE" });
    setMemories((prev) => prev.filter((m) => m.id !== memoryId));
  };

  const sendMessage = async (text: string) => {
    if (!text.trim() || loading) return;
    const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token;
    if (!activeToken) {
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
      try {
        const created = await apiFetch<ThreadItem>("/api/v1/threads", activeToken, {
          method: "POST",
          body: JSON.stringify({ title: "New Chat" }),
        });
        threadId = created.id;
        setActiveThreadId(threadId);
        setThreads((prev) => [created, ...prev]);
      } catch (err) {
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: err instanceof Error ? err.message : "Failed to create chat." },
        ]);
        return;
      }
    }

    const userMsg = text.trim();
    setInput("");
    setMessages((prev) => [
      ...prev,
      { role: "user", content: userMsg },
      { role: "assistant", content: "", tools: [], toolMode },
    ]);
    setLoading(true);

    try {
      const currentToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || activeToken;
      let res = await fetch(`${API_BASE}/api/v1/threads/${threadId}/messages`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${currentToken}`,
        },
        body: JSON.stringify({ message: userMsg, tool_mode: toolMode }),
      });
      if (res.status === 401) {
        const fresh = await tryRefreshToken();
        if (fresh) {
          res = await fetch(`${API_BASE}/api/v1/threads/${threadId}/messages`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Authorization: `Bearer ${fresh}`,
            },
            body: JSON.stringify({ message: userMsg, tool_mode: toolMode }),
          });
        }
      }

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
            if (["add_to_cart", "clear_cart", "place_order"].includes(data.tool)) mutatedCart = true;
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                copy[copy.length - 1] = {
                  ...last,
                  tools: Array.from(new Set([...(last.tools || []), data.tool])),
                };
              }
              return copy;
            });
          } else if (eventType === "tool_completed") {
            setActiveTool(null);
          } else if (eventType === "food_items") {
            const incoming = data as FoodCardGroup;
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                const existing = last.structuredCards ? [...last.structuredCards] : [];
                const foundIdx = existing.findIndex((c) => c.kind === incoming.kind);
                if (foundIdx >= 0) {
                  existing[foundIdx] = incoming;
                } else {
                  existing.push(incoming);
                }
                copy[copy.length - 1] = { ...last, structuredCards: existing };
              }
              return copy;
            });
          } else if (eventType === "text") {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                copy[copy.length - 1] = { ...last, content: last.content + data.delta };
              }
              return copy;
            });
          } else if (eventType === "done" && typeof data.text === "string" && data.text.trim()) {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                copy[copy.length - 1] = { ...last, content: data.text };
              }
              return copy;
            });
          } else if (eventType === "error") {
            setMessages((prev) => {
              const copy = [...prev];
              const last = copy[copy.length - 1];
              if (last && last.role === "assistant") {
                copy[copy.length - 1] = { ...last, content: data.message || "Something went wrong." };
              }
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
        const last = copy[copy.length - 1];
        if (last) {
          copy[copy.length - 1] = {
            ...last,
            content: e instanceof Error ? e.message : "Failed to reach Genie.",
          };
        }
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
              ? "relative flex h-full w-full overflow-hidden bg-[#000000]"
              : "fixed bottom-5 right-5 z-50 flex h-[540px] w-[380px] max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-[#303030] bg-[#141414] shadow-2xl"
          }
        >
          {/* Hidden-by-default slide-over chat threads drawer */}
          {inline && token && sidebarOpen && (
            <>
              <div
                onClick={() => setSidebarOpen(false)}
                className="fixed inset-0 z-40 bg-black/60 backdrop-blur-[1px]"
                aria-hidden="true"
              />
              <aside className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col border-r border-[#242424] bg-[#0B0B0B] shadow-2xl">
                <div className="flex items-center justify-between border-b border-[#1f1f1f] px-4 py-3.5">
                  <span className="text-sm font-semibold text-white">Chats</span>
                  <button
                    onClick={() => setSidebarOpen(false)}
                    aria-label="Close chat history"
                    className="rounded-lg p-1 text-[#A5A5A5] transition hover:bg-[#1A1A1A] hover:text-white"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="p-3">
                  <button
                    onClick={createNewChat}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#F5A623] py-2.5 text-xs font-semibold text-black transition hover:bg-[#e09612]"
                  >
                    <Plus className="h-4 w-4" /> New Chat
                  </button>
                </div>

                <div className="px-4 pb-1.5 text-[11px] font-medium uppercase tracking-wider text-[#7A7A7A]">
                  Recent Chats
                </div>

                <div className="flex-1 space-y-1 overflow-y-auto px-2 pb-2">
                  {threadsLoading && threads.length === 0 ? (
                    <p className="px-2.5 py-3 text-xs text-[#7A7A7A]">Loading chats...</p>
                  ) : threadsError ? (
                    <div className="space-y-2 rounded-lg bg-[#1A1A1A] p-3 text-xs text-red-400">
                      <p>{threadsError}</p>
                      <button
                        onClick={loadThreads}
                        className="rounded-md bg-[#2A2A2A] px-2.5 py-1 text-white hover:bg-[#3A3A3A]"
                      >
                        Retry
                      </button>
                    </div>
                  ) : threads.length === 0 ? (
                    <p className="px-2.5 py-3 text-xs text-[#7A7A7A]">No past chats yet. Start a conversation!</p>
                  ) : (
                    threads.map((t) => (
                      <div
                        key={t.id}
                        onClick={() => selectThread(t.id)}
                        className={`group flex cursor-pointer items-center justify-between rounded-lg px-2.5 py-2 text-xs transition ${activeThreadId === t.id
                          ? "bg-[#1F1F1F] text-white"
                          : "text-[#A5A5A5] hover:bg-[#161616] hover:text-white"
                          }`}
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[#F5A623]" />
                          <span className="truncate">{t.title}</span>
                        </span>
                        <button
                          onClick={(e) => deleteThread(e, t.id)}
                          aria-label={`Delete ${t.title}`}
                          className="ml-2 shrink-0 text-red-400 opacity-0 transition group-hover:opacity-100 hover:text-red-300"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))
                  )}
                </div>

                <div className="space-y-2 border-t border-[#1f1f1f] p-3">
                  {onToolModeChange && (
                    <div className="flex items-center justify-between rounded-lg bg-[#161616] px-3 py-2 text-xs text-[#A5A5A5]">
                      <span>Tools</span>
                      <div className="flex items-center rounded-full border border-[#2A2A2A] bg-[#0D0D0D] p-0.5 text-[10px]">
                        <button
                          type="button"
                          onClick={() => onToolModeChange("native")}
                          className={`rounded-full px-2 py-0.5 transition ${
                            toolMode === "native" ? "bg-[#F5A623] font-semibold text-black" : "text-[#A5A5A5]"
                          }`}
                        >
                          Native
                        </button>
                        <button
                          type="button"
                          onClick={() => onToolModeChange("mcp")}
                          className={`rounded-full px-2 py-0.5 transition ${
                            toolMode === "mcp" ? "bg-[#F5A623] font-semibold text-black" : "text-[#A5A5A5]"
                          }`}
                        >
                          MCP
                        </button>
                      </div>
                    </div>
                  )}
                  <button
                    onClick={() => setShowMemories(!showMemories)}
                    className="flex w-full items-center justify-between rounded-lg bg-[#161616] px-3 py-2 text-xs text-[#A5A5A5] transition hover:text-white"
                  >
                    <span className="flex items-center gap-2">
                      <Brain className="h-3.5 w-3.5 text-[#F5A623]" /> Saved Memory
                    </span>
                    <span>{memories.length}</span>
                  </button>
                  {userEmail && (
                    <div className="break-all px-1 pt-1 text-[11px] text-[#A5A5A5]">
                      {userEmail}
                    </div>
                  )}
                </div>
              </aside>
            </>
          )}

          {/* Main full-screen chat column */}
          <div className="flex flex-1 flex-col overflow-hidden">
            {!inline && (
              <div className="flex items-center justify-between border-b border-[#303030] bg-[#1B1B1B] px-4 py-3">
                <div className="flex items-center gap-2">
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F5A623]/20 text-[#F5A623]">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold">Twiggy Genie</p>
                    <p className="text-[11px] text-[#A5A5A5]">
                      {activeTool ? `Calling ${activeTool}...` : "Ready to order"}
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => setOpen(false)}
                  className="rounded-lg p-1 text-[#A5A5A5] hover:bg-[#242424] hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            )}

            {showMemories && (
              <div className="border-b border-[#1f1f1f] bg-[#0D0D0D] px-4 py-3 text-xs">
                <div className="mx-auto max-w-3xl">
                  <div className="mb-2 flex items-center justify-between font-semibold">
                    <span>Saved Food Preferences</span>
                    <button onClick={() => setShowMemories(false)} className="text-[#A5A5A5] hover:text-white">
                      Close
                    </button>
                  </div>
                  {memories.length === 0 ? (
                    <p className="text-[#A5A5A5]">No saved preferences yet. Tell Genie what you like!</p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {memories.map((m) => (
                        <span
                          key={m.id}
                          className="inline-flex items-center gap-1.5 rounded-full border border-[#303030] bg-[#1A1A1A] px-2.5 py-1"
                        >
                          <span className="text-[#F5A623]">{m.memory_key}:</span> {String(m.memory_value)}
                          <button onClick={() => deleteMemory(m.id)} className="text-red-400 hover:text-red-300">
                            ×
                          </button>
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            <div className="flex-1 overflow-y-auto px-3 py-4 sm:px-4 sm:py-6">
              <div className="mx-auto w-full max-w-3xl space-y-5">
                {messages.map((m, idx) => (
                  <div
                    key={idx}
                    className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
                  >
                    {m.role === "assistant" && (
                      <div className="mb-1.5 flex items-center gap-2">
                        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#F5A623]/15 text-[#F5A623]">
                          <Sparkles className="h-3.5 w-3.5" />
                        </span>
                        <span className="text-xs font-semibold text-white">Twiggy Genie</span>
                        {activeTool && idx === messages.length - 1 && (
                          <span className="text-[11px] text-[#F5A623]">Calling {activeTool}...</span>
                        )}
                      </div>
                    )}
                    {((m.tools && m.tools.length > 0) || (m.role === "assistant" && m.toolMode)) && (
                      <div className="mb-1.5 ml-0 flex flex-wrap gap-1 sm:ml-9">
                        {m.role === "assistant" && m.toolMode && (
                          <span className="inline-flex items-center rounded-full border border-[#2A2A2A] bg-[#141414] px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-[#A5A5A5]">
                            {m.toolMode === "mcp" ? "MCP" : "Native"}
                          </span>
                        )}
                        {m.tools?.map((t) => (
                          <span
                            key={t}
                            className="inline-flex items-center gap-1 rounded-full bg-[#1A1A1A] px-2 py-0.5 text-[10px] text-[#F5A623]"
                          >
                            <Wrench className="h-2.5 w-2.5" /> {t}
                          </span>
                        ))}
                      </div>
                    )}
                    <div
                      className={`max-w-[95%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed sm:max-w-[85%] sm:px-4 ${m.role === "user"
                        ? "whitespace-pre-wrap bg-[#F5A623] font-medium text-black"
                        : "ml-0 bg-[#141414] text-white sm:ml-9"
                        }`}
                    >
                      {m.role === "assistant" && m.content ? (
                        <FormattedText text={m.content} />
                      ) : (
                        m.content || (loading && idx === messages.length - 1 ? "Thinking..." : "")
                      )}
                    </div>
                    {m.role === "assistant" &&
                      m.structuredCards &&
                      m.structuredCards.map((group, gi) => (
                        <ChatFoodCards
                          key={`${group.kind}-${gi}`}
                          group={group}
                          token={token}
                          onCartMutated={onCartMutated}
                          onSendPrompt={sendMessage}
                        />
                      ))}
                  </div>
                ))}
              </div>
            </div>

            <div className="px-3 pb-[max(1rem,env(safe-area-inset-bottom))] pt-2 sm:px-4 sm:pb-5">
              <div className="mx-auto w-full max-w-3xl space-y-3">
                <div className="hidden flex-wrap items-center justify-center gap-x-4 gap-y-1.5 text-xs text-[#A5A5A5] sm:flex">
                  {suggestedPrompts.map((p, i) => (
                    <span key={p} className="inline-flex items-center gap-4">
                      {i > 0 && <span className="hidden text-[#333333] sm:inline">|</span>}
                      <button
                        onClick={() => sendMessage(p)}
                        className="transition hover:text-white"
                      >
                        {p}
                      </button>
                    </span>
                  ))}
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    sendMessage(input);
                  }}
                  className="flex items-center gap-2 rounded-full border border-[#2A2A2A] bg-[#141414] px-3 py-2 shadow-lg transition focus-within:border-[#444444]"
                >
                  <button
                    type="button"
                    onClick={() => setSidebarOpen(true)}
                    disabled={!token}
                    title="Open chats"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[#A5A5A5] transition hover:bg-[#222222] hover:text-white disabled:opacity-40"
                  >
                    <Plus className="h-5 w-5" />
                  </button>
                  <input
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    placeholder="Ask Genie to order food..."
                    className="min-w-0 flex-1 bg-transparent px-1 text-sm text-white placeholder-[#7A7A7A] focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setMcpGuideOpen(true)}
                    title="How to connect Twiggy Genie MCP Server"
                    className="inline-flex h-8 shrink-0 items-center gap-1 rounded-full border border-[#303030] bg-[#1E1E1E] px-2.5 text-[11px] font-medium text-[#E0E0E0] transition hover:border-[#F5A623] hover:text-[#F5A623]"
                  >
                    <Plug className="h-3 w-3 text-[#F5A623]" />
                    <span className="hidden sm:inline">MCP Server</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setVoiceOpen(true)}
                    title="Start Genie Live Voice"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[#F5A623] transition hover:bg-[#222222]"
                  >
                    <Mic className="h-4 w-4" />
                  </button>
                  <button
                    type="submit"
                    disabled={loading || !input.trim()}
                    aria-label="Send message"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#F5A623] text-black transition hover:bg-[#e09612] disabled:bg-[#3A3A3A] disabled:text-[#8A8A8A]"
                  >
                    <ArrowUp className="h-4 w-4" />
                  </button>
                </form>
              </div>
            </div>
          </div>
        </div>
      )}

      <McpConnectModal open={mcpGuideOpen} onClose={() => setMcpGuideOpen(false)} token={token} />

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
        onStructuredCard={(card) =>
          setMessages((prev) => {
            const copy = [...prev];
            let targetIdx = copy.length - 1;
            if (targetIdx < 0 || copy[targetIdx].role !== "assistant") {
              copy.push({ role: "assistant", content: "", structuredCards: [card] });
              return copy;
            }
            const existing = copy[targetIdx].structuredCards ? [...copy[targetIdx].structuredCards!] : [];
            const foundIdx = existing.findIndex((c) => c.kind === card.kind);
            if (foundIdx >= 0) {
              existing[foundIdx] = card;
            } else {
              existing.push(card);
            }
            copy[targetIdx] = { ...copy[targetIdx], structuredCards: existing };
            return copy;
          })
        }
      />
    </>
  );
}
