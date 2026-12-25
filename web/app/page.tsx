"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { LogOut, PanelLeft, ShoppingBag, Sparkles, Store, User as UserIcon, Users } from "lucide-react";
import { apiFetch, CartData } from "@/lib/api";
import { AuthModal } from "@/components/AuthModal";
import { CartDrawer } from "@/components/CartDrawer";
import { GenieChat } from "@/components/GenieChat";
import { ProfileModal } from "@/components/ProfileModal";

interface UserProfile {
  email: string;
  name?: string | null;
  city?: string | null;
  diet?: string | null;
  default_budget?: number | null;
}

export default function ChatHomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [userCity, setUserCity] = useState<string | null>(null);
  const [userDiet, setUserDiet] = useState<string | null>(null);
  const [userBudget, setUserBudget] = useState<number | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toolMode, setToolMode] = useState<"native" | "mcp">("native");
  const [cart, setCart] = useState<CartData | null>(null);
  const [cartOpen, setCartOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const refreshCart = useCallback(async (tok?: string | null) => {
    const activeTok = tok ?? token;
    if (!activeTok) return;
    try {
      const data = await apiFetch<CartData>("/api/v1/cart", activeTok);
      setCart(data);
    } catch {
      // ignore
    }
  }, [token]);

  const loadUserProfile = useCallback(async (tok: string) => {
    try {
      const me = await apiFetch<UserProfile>("/api/v1/users/me", tok);
      setUserEmail(me.email);
      setUserCity(me.city ?? null);
      setUserDiet(me.diet ?? null);
      setUserBudget(me.default_budget ?? null);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    const saved = localStorage.getItem("twiggy_token");
    if (saved) {
      setToken(saved);
      refreshCart(saved);
      loadUserProfile(saved);
    }
    const savedMode = localStorage.getItem("twiggy_tool_mode");
    if (savedMode === "native" || savedMode === "mcp") {
      setToolMode(savedMode);
    }
  }, [refreshCart, loadUserProfile]);

  const handleToolModeChange = (mode: "native" | "mcp") => {
    setToolMode(mode);
    localStorage.setItem("twiggy_tool_mode", mode);
    setToast(mode === "mcp" ? "Tool mode: Remote MCP (/mcp)" : "Tool mode: Fast Native (in-process)");
    setTimeout(() => setToast(null), 2500);
  };

  useEffect(() => {
    const onRefreshed = (e: Event) => {
      const nextToken = (e as CustomEvent<string>).detail;
      if (nextToken) setToken(nextToken);
    };
    window.addEventListener("twiggy-token-refreshed", onRefreshed);
    return () => window.removeEventListener("twiggy-token-refreshed", onRefreshed);
  }, []);

  const handleLogout = () => {
    localStorage.removeItem("twiggy_token");
    localStorage.removeItem("twiggy_refresh_token");
    setToken(null);
    setUserEmail(null);
    setUserCity(null);
    setUserDiet(null);
    setUserBudget(null);
    setCart(null);
    setSidebarOpen(false);
    setToast("Signed out");
    setTimeout(() => setToast(null), 2000);
  };

  const cartCount = cart?.items.reduce((sum, i) => sum + i.quantity, 0) || 0;

  return (
    <div className="flex h-[100dvh] w-full flex-col overflow-hidden bg-[#000000] text-white">
      <header className="sticky top-0 z-30 w-full border-b border-[#1f1f1f] bg-[#000000]/95 px-3 py-2.5 backdrop-blur sm:px-4 sm:py-3">
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          {/* Left: Chats toggle + Brand */}
          <div className="flex min-w-0 items-center gap-2">
            {token && (
              <button
                onClick={() => setSidebarOpen((prev) => !prev)}
                title={sidebarOpen ? "Hide chats" : "Open chats"}
                aria-label={sidebarOpen ? "Hide chat history" : "Open chat history"}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[#A5A5A5] transition hover:bg-[#1A1A1A] hover:text-white sm:h-9 sm:w-9"
              >
                <PanelLeft className="h-5 w-5" />
              </button>
            )}
            <Link href="/" className="flex shrink-0 items-center gap-1.5 text-sm font-bold tracking-tight sm:text-base">
              <Sparkles className="h-4 w-4 text-[#F5A623] sm:h-5 sm:w-5" />
              <span>
                Twiggy <span className="text-[#F5A623]">Genie</span>
              </span>
            </Link>
            <Link
              href="/browse"
              className="hidden shrink-0 items-center gap-1.5 rounded-full border border-[#303030] bg-[#161616] px-3 py-1.5 text-xs font-medium text-white transition hover:border-[#F5A623] hover:text-[#F5A623] md:flex"
            >
              <Store className="h-3.5 w-3.5 text-[#F5A623]" /> Browse Restaurants
            </Link>
            <Link
              href="/group-order"
              className="hidden shrink-0 items-center gap-1.5 rounded-full border border-[#303030] bg-[#161616] px-3 py-1.5 text-xs font-medium text-white transition hover:border-[#F5A623] hover:text-[#F5A623] md:flex"
            >
              <Users className="h-3.5 w-3.5 text-[#F5A623]" /> Group Order
            </Link>
          </div>

          {/* Right: Desktop full toolbar / Mobile quick actions */}
          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            <div
              className="hidden items-center rounded-full border border-[#2A2A2A] bg-[#141414] p-0.5 text-[11px] font-medium md:flex"
              title="Switch between fast in-process native tools and remote FastMCP (/mcp)"
            >
              <button
                type="button"
                onClick={() => handleToolModeChange("native")}
                className={`rounded-full px-2.5 py-1 transition ${
                  toolMode === "native" ? "bg-[#F5A623] font-semibold text-black" : "text-[#A5A5A5] hover:text-white"
                }`}
              >
                Native
              </button>
              <button
                type="button"
                onClick={() => handleToolModeChange("mcp")}
                className={`rounded-full px-2.5 py-1 transition ${
                  toolMode === "mcp" ? "bg-[#F5A623] font-semibold text-black" : "text-[#A5A5A5] hover:text-white"
                }`}
              >
                MCP
              </button>
            </div>

            <button
              onClick={() => setCartOpen(true)}
              className="relative flex items-center gap-1.5 rounded-full bg-[#161616] px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-[#242424] sm:px-3"
              aria-label="Open cart"
            >
              <ShoppingBag className="h-4 w-4 text-[#F5A623]" />
              <span>{cartCount}</span>
            </button>

            {token ? (
              <>
                <button
                  onClick={() => setProfileOpen(true)}
                  title={userEmail || "Profile"}
                  className="hidden items-center gap-2 rounded-full bg-[#161616] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#242424] md:flex"
                >
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#F5A623]/20 text-[#F5A623]">
                    <UserIcon className="h-3 w-3" />
                  </span>
                  <span className="whitespace-nowrap">{userEmail || "Profile"}</span>
                </button>
                <button
                  onClick={handleLogout}
                  title="Sign Out"
                  className="flex items-center gap-1.5 rounded-full bg-[#161616] px-2.5 py-1.5 text-xs font-medium text-[#A5A5A5] transition hover:bg-[#242424] hover:text-white sm:px-3"
                >
                  <LogOut className="h-3.5 w-3.5 text-[#F5A623]" />
                  <span>Sign Out</span>
                </button>
              </>
            ) : (
              <button
                onClick={() => setAuthOpen(true)}
                className="flex items-center gap-1.5 rounded-full bg-[#F5A623] px-3 py-1.5 text-xs font-semibold text-black hover:bg-[#e09612] sm:px-3.5"
              >
                <UserIcon className="h-3.5 w-3.5" />
                Sign In
              </button>
            )}
          </div>
        </div>

        {/* Mobile second row: every option visible & tappable */}
        <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-[#181818] pt-2 md:hidden">
          <Link
            href="/browse"
            className="flex shrink-0 items-center gap-1.5 rounded-full border border-[#303030] bg-[#161616] px-2.5 py-1 text-[11px] font-medium text-white transition hover:border-[#F5A623]"
          >
            <Store className="h-3 w-3 text-[#F5A623]" /> Browse Restaurants
          </Link>
          <Link
            href="/group-order"
            className="flex shrink-0 items-center gap-1.5 rounded-full border border-[#303030] bg-[#161616] px-2.5 py-1 text-[11px] font-medium text-white transition hover:border-[#F5A623]"
          >
            <Users className="h-3 w-3 text-[#F5A623]" /> Group Order
          </Link>

          <div
            className="flex shrink-0 items-center rounded-full border border-[#2A2A2A] bg-[#141414] p-0.5 text-[11px] font-medium"
            title="Switch between fast in-process native tools and remote FastMCP (/mcp)"
          >
            <button
              type="button"
              onClick={() => handleToolModeChange("native")}
              className={`rounded-full px-2.5 py-0.5 transition ${
                toolMode === "native" ? "bg-[#F5A623] font-semibold text-black" : "text-[#A5A5A5]"
              }`}
            >
              Native
            </button>
            <button
              type="button"
              onClick={() => handleToolModeChange("mcp")}
              className={`rounded-full px-2.5 py-0.5 transition ${
                toolMode === "mcp" ? "bg-[#F5A623] font-semibold text-black" : "text-[#A5A5A5]"
              }`}
            >
              MCP
            </button>
          </div>

          {token && (
            <button
              onClick={() => setProfileOpen(true)}
              title={userEmail || "Profile"}
              className="flex min-w-0 max-w-full items-center gap-1.5 rounded-full bg-[#161616] px-2.5 py-1 text-[11px] font-medium text-white transition hover:bg-[#242424]"
            >
              <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#F5A623]/20 text-[#F5A623]">
                <UserIcon className="h-2.5 w-2.5" />
              </span>
              <span className="break-all text-left leading-tight">{userEmail || "Profile"}</span>
            </button>
          )}
        </div>
      </header>

      {toast && (
        <div className="fixed left-1/2 top-24 z-50 -translate-x-1/2 rounded-full border border-[#F5A623]/40 bg-[#1B1B1B] px-4 py-2 text-xs text-white shadow-lg md:top-16">
          {toast}
        </div>
      )}

      <main className="flex w-full flex-1 overflow-hidden">
        <GenieChat
          token={token}
          userEmail={userEmail}
          userCity={userCity}
          userDiet={userDiet}
          userBudget={userBudget}
          onCartMutated={() => refreshCart()}
          inline
          sidebarOpen={sidebarOpen}
          onSidebarOpenChange={setSidebarOpen}
          toolMode={toolMode}
          onToolModeChange={handleToolModeChange}
        />
      </main>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={async (tok, usr, rt) => {
          localStorage.setItem("twiggy_token", tok);
          if (rt) localStorage.setItem("twiggy_refresh_token", rt);
          setToken(tok);
          setUserEmail(usr.email);
          await loadUserProfile(tok);
          await refreshCart(tok);
          setToast(`Welcome, ${usr.name || usr.email}!`);
          setTimeout(() => setToast(null), 3000);
        }}
      />
      <ProfileModal
        open={profileOpen}
        onClose={() => setProfileOpen(false)}
        token={token}
        onSaved={(msg) => {
          if (token) loadUserProfile(token);
          setToast(msg);
          setTimeout(() => setToast(null), 3000);
        }}
      />
      <CartDrawer open={cartOpen} onClose={() => setCartOpen(false)} cart={cart} token={token} onRefreshCart={() => refreshCart()} />
    </div>
  );
}
