"use client";

import { useState } from "react";
import { Check, Copy, Plug, ShieldCheck, Terminal, X } from "lucide-react";

interface McpConnectModalProps {
  open: boolean;
  onClose: () => void;
  token: string | null;
}

const CORE_TOOLS = [
  "search_restaurants",
  "get_menu",
  "add_to_cart",
  "view_cart",
  "preview_order",
  "place_order",
  "track_order",
  "cancel_order",
];

const EXTRA_TOOLS = [
  "update_cart_item",
  "remove_from_cart",
  "clear_cart",
  "get_order_timeline",
  "get_weather",
  "get_user_profile",
  "update_user_profile",
];

function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard blocked
    }
  };

  return (
    <button
      type="button"
      onClick={() => void handleCopy()}
      className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#303030] bg-[#1F1F1F] px-2.5 py-1 text-[11px] font-medium text-[#E0E0E0] transition hover:border-[#F5A623] hover:text-[#F5A623]"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
      {copied ? "Copied" : label}
    </button>
  );
}

export function McpConnectModal({ open, onClose, token }: McpConnectModalProps) {
  const [authTab, setAuthTab] = useState<"oauth" | "bearer">("oauth");
  const [clientTab, setClientTab] = useState<"cursor" | "claude" | "inspector">("cursor");

  if (!open) return null;

  const baseUrl = "https://twiggy-genie-backend-production-f258a11b.up.railway.app";
  const mcpUrl = `${baseUrl}/mcp/`;
  const activeToken = (typeof window !== "undefined" && localStorage.getItem("twiggy_token")) || token || "";
  const tokenPlaceholder = activeToken || "<YOUR_BEARER_TOKEN>";

  const evalCurl = `curl -X POST ${baseUrl}/api/eval/token \\
  -H "Content-Type: application/json" \\
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`;

  const cursorConfig =
    authTab === "oauth"
      ? JSON.stringify(
          {
            mcpServers: {
              "twiggy-genie": {
                url: mcpUrl,
              },
            },
          },
          null,
          2
        )
      : JSON.stringify(
          {
            mcpServers: {
              "twiggy-genie": {
                url: mcpUrl,
                headers: {
                  Authorization: `Bearer ${tokenPlaceholder}`,
                },
              },
            },
          },
          null,
          2
        );

  const claudeConfig = JSON.stringify(
    {
      mcpServers: {
        "twiggy-genie": {
          command: "npx",
          args: [
            "-y",
            "mcp-remote",
            mcpUrl,
            "--header",
            `Authorization: Bearer ${tokenPlaceholder}`,
          ],
        },
      },
    },
    null,
    2
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-3 backdrop-blur-sm sm:p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[90dvh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-[#2F2F2F] bg-[#141414] text-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#2A2A2A] bg-[#1A1A1A] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#F5A623]/15 text-[#F5A623]">
              <Plug className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-base font-semibold leading-tight">Connect to Twiggy Genie MCP</h2>
              <p className="text-[11px] text-[#9A9A9A]">Streamable HTTP · 15 Remote MCP Tools</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close MCP guide"
            className="rounded-lg p-1.5 text-[#A5A5A5] transition hover:bg-[#262626] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5 text-xs">
          {/* Remote URL */}
          <div>
            <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-[#9A9A9A]">
              Remote MCP Server URL
            </p>
            <div className="flex items-center justify-between gap-2 rounded-xl border border-[#2A2A2A] bg-[#0F0F0F] px-3 py-2.5">
              <code className="truncate font-mono text-xs text-[#F5A623]">{mcpUrl}</code>
              <CopyButton text={mcpUrl} />
            </div>
          </div>

          {/* Auth mode tabs */}
          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-[#9A9A9A]">
              Authentication Method
            </p>
            <div className="grid grid-cols-2 gap-2 rounded-xl border border-[#2A2A2A] bg-[#0F0F0F] p-1">
              <button
                type="button"
                onClick={() => setAuthTab("oauth")}
                className={`rounded-lg py-2 text-xs font-semibold transition ${
                  authTab === "oauth"
                    ? "bg-[#F5A623] text-black"
                    : "text-[#A5A5A5] hover:bg-[#1E1E1E] hover:text-white"
                }`}
              >
                OAuth 2.1 (No Token)
              </button>
              <button
                type="button"
                onClick={() => setAuthTab("bearer")}
                className={`rounded-lg py-2 text-xs font-semibold transition ${
                  authTab === "bearer"
                    ? "bg-[#F5A623] text-black"
                    : "text-[#A5A5A5] hover:bg-[#1E1E1E] hover:text-white"
                }`}
              >
                Bearer Token
              </button>
            </div>

            {authTab === "oauth" ? (
              <div className="mt-2.5 flex items-start gap-2.5 rounded-xl border border-emerald-500/25 bg-emerald-500/10 p-3 text-[11px] leading-relaxed text-emerald-200">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                <div>
                  <p className="font-semibold text-emerald-300">One-click browser login (recommended)</p>
                  <p className="mt-0.5 text-emerald-200/90">
                    Connect with the MCP URL above. Your browser will open Twiggy Genie&apos;s consent page where you can{" "}
                    <strong>Sign In</strong> (or click <strong>Create Account</strong>) and tap{" "}
                    <strong>Allow Access</strong>.
                  </p>
                </div>
              </div>
            ) : (
              <div className="mt-2.5 space-y-2.5 rounded-xl border border-[#2A2A2A] bg-[#0F0F0F] p-3">
                {activeToken && (
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-[#262626] bg-[#161616] px-3 py-2">
                    <span className="truncate text-[11px] text-[#CFCFCF]">
                      Your current session token is ready (hidden for safety).
                    </span>
                    <CopyButton text={activeToken} label="Copy My Token" />
                  </div>
                )}
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <span className="flex items-center gap-1 text-[11px] text-[#9A9A9A]">
                      <Terminal className="h-3 w-3 text-[#F5A623]" /> Or generate a fresh test token:
                    </span>
                    <CopyButton text={evalCurl} label="Copy curl" />
                  </div>
                  <pre className="overflow-x-auto rounded-lg bg-[#161616] p-2.5 font-mono text-[11px] text-[#D8D8D8]">
                    {evalCurl}
                  </pre>
                </div>
              </div>
            )}
          </div>

          {/* Client tabs */}
          <div>
            <div className="mb-2 flex items-center gap-1.5">
              {(
                [
                  ["cursor", "Cursor / JSON"],
                  ["claude", "Claude Desktop"],
                  ["inspector", "MCP Inspector"],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setClientTab(id)}
                  className={`rounded-full px-3 py-1 text-[11px] font-medium transition ${
                    clientTab === id
                      ? "bg-[#F5A623]/20 text-[#F5A623] ring-1 ring-[#F5A623]/40"
                      : "bg-[#1E1E1E] text-[#A5A5A5] hover:text-white"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {clientTab === "cursor" && (
              <div className="rounded-xl border border-[#2A2A2A] bg-[#0F0F0F] p-3">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-[11px] text-[#A5A5A5]">Paste into your Cursor `mcp.json`:</span>
                  <CopyButton text={cursorConfig} label="Copy JSON" />
                </div>
                <pre className="overflow-x-auto rounded-lg bg-[#161616] p-2.5 font-mono text-[11px] text-[#D8D8D8]">
                  {cursorConfig}
                </pre>
              </div>
            )}

            {clientTab === "claude" && (
              <div className="rounded-xl border border-[#2A2A2A] bg-[#0F0F0F] p-3">
                {authTab === "oauth" ? (
                  <ol className="list-inside list-decimal space-y-1.5 text-[11px] text-[#D0D0D0]">
                    <li>Open <strong>Claude Desktop</strong> → <strong>Settings</strong> → <strong>Connectors</strong>.</li>
                    <li>Click <strong>Add Custom Connector</strong> and paste the MCP URL above.</li>
                    <li>Click <strong>Connect</strong> → sign in or create an account → <strong>Allow Access</strong>.</li>
                  </ol>
                ) : (
                  <>
                    <div className="mb-1.5 flex items-center justify-between">
                      <span className="text-[11px] text-[#A5A5A5]">Add to `claude_desktop_config.json`:</span>
                      <CopyButton text={claudeConfig} label="Copy JSON" />
                    </div>
                    <pre className="overflow-x-auto rounded-lg bg-[#161616] p-2.5 font-mono text-[11px] text-[#D8D8D8]">
                      {claudeConfig}
                    </pre>
                  </>
                )}
              </div>
            )}

            {clientTab === "inspector" && (
              <div className="rounded-xl border border-[#2A2A2A] bg-[#0F0F0F] p-3">
                <ol className="list-inside list-decimal space-y-1.5 text-[11px] text-[#D0D0D0]">
                  <li>
                    Run <code className="rounded bg-[#1E1E1E] px-1.5 py-0.5 text-[#F5A623]">npx @modelcontextprotocol/inspector</code>
                  </li>
                  <li>Set <strong>Transport Type</strong> to <strong>Streamable HTTP</strong>.</li>
                  <li>Paste <code className="rounded bg-[#1E1E1E] px-1.5 py-0.5 text-[#F5A623]">{mcpUrl}</code></li>
                  <li>
                    {authTab === "oauth"
                      ? "Click Connect — approve access in the browser popup."
                      : "Open Authentication → Bearer Token → paste your raw token (without typing 'Bearer ')."}
                  </li>
                  <li>Click <strong>List Tools</strong> to verify all <strong>15 MCP tools</strong>.</li>
                </ol>
              </div>
            )}
          </div>

          {/* Tool list */}
          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-[#9A9A9A]">
              Available MCP Tools (15)
            </p>
            <div className="flex flex-wrap gap-1.5">
              {CORE_TOOLS.map((t) => (
                <span
                  key={t}
                  className="rounded-full border border-[#F5A623]/30 bg-[#F5A623]/10 px-2.5 py-0.5 font-mono text-[10px] text-[#F5A623]"
                >
                  {t}
                </span>
              ))}
              {EXTRA_TOOLS.map((t) => (
                <span
                  key={t}
                  className="rounded-full border border-[#303030] bg-[#1C1C1C] px-2.5 py-0.5 font-mono text-[10px] text-[#CFCFCF]"
                >
                  {t}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
