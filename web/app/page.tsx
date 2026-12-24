"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ShoppingBag, Sparkles, Store, User as UserIcon, LogOut } from "lucide-react";
import { apiFetch, CartData } from "@/lib/api";
import { AuthModal } from "@/components/AuthModal";
import { CartDrawer } from "@/components/CartDrawer";
import { GenieChat } from "@/components/GenieChat";
import { ProfileModal } from "@/components/ProfileModal";

export default function ChatHomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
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

  useEffect(() => {
    const saved = localStorage.getItem("twiggy_token");
    if (saved) {
      setToken(saved);
      refreshCart(saved);
    }
  }, [refreshCart]);

  const handleLogout = () => {
    localStorage.removeItem("twiggy_token");
    localStorage.removeItem("twiggy_refresh_token");
    setToken(null);
    setUserEmail(null);
    setCart(null);
    setToast("Signed out");
    setTimeout(() => setToast(null), 2000);
  };

  const cartCount = cart?.items.reduce((sum, i) => sum + i.quantity, 0) || 0;

  return (
    <div className="flex h-[100dvh] flex-col bg-[#101010] text-white">
      <header className="sticky top-0 z-30 border-b border-[#303030] bg-[#101010]/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3.5">
          <div className="flex items-center gap-6">
            <Link href="/" className="flex items-center gap-1.5 text-lg font-bold tracking-tight">
              <Sparkles className="h-5 w-5 text-[#F5A623]" />
              Twiggy <span className="text-[#F5A623]">Genie</span>
            </Link>
            <nav className="flex items-center gap-2 text-xs font-medium">
              <Link href="/" className="rounded-full bg-[#F5A623] px-3 py-1.5 text-black">
                Genie Chat
              </Link>
              <Link href="/browse" className="flex items-center gap-1 rounded-full border border-[#303030] bg-[#1B1B1B] px-3 py-1.5 text-[#A5A5A5] hover:text-white">
                <Store className="h-3.5 w-3.5" /> Browse Restaurants
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {token ? (
              <>
                <button
                  onClick={() => setProfileOpen(true)}
                  className="flex items-center gap-1.5 rounded-full border border-[#303030] bg-[#1B1B1B] px-3 py-1.5 text-xs font-medium hover:border-[#F5A623]"
                >
                  <UserIcon className="h-3.5 w-3.5 text-[#F5A623]" />
                  Profile
                </button>
                <button
                  onClick={handleLogout}
                  className="flex items-center gap-1.5 rounded-full border border-[#303030] bg-[#1B1B1B] px-3 py-1.5 text-xs font-medium hover:border-[#F5A623]"
                >
                  <LogOut className="h-3.5 w-3.5 text-[#F5A623]" />
                  {userEmail ? userEmail.split("@")[0] : "Sign Out"}
                </button>
              </>
            ) : (
              <button
                onClick={() => setAuthOpen(true)}
                className="flex items-center gap-1.5 rounded-full bg-[#F5A623] px-3.5 py-1.5 text-xs font-semibold text-black hover:bg-[#e09612]"
              >
                <UserIcon className="h-3.5 w-3.5" />
                Sign In
              </button>
            )}
            <button
              onClick={() => setCartOpen(true)}
              className="relative flex items-center gap-1.5 rounded-full bg-[#242424] px-3.5 py-1.5 text-xs font-medium hover:bg-[#303030]"
            >
              <ShoppingBag className="h-4 w-4 text-[#F5A623]" />
              <span>{cartCount}</span>
            </button>
          </div>
        </div>
      </header>

      {toast && (
        <div className="fixed left-1/2 top-16 z-50 -translate-x-1/2 rounded-full border border-[#F5A623]/40 bg-[#1B1B1B] px-4 py-2 text-xs text-white shadow-lg">
          {toast}
        </div>
      )}

      <main className="mx-auto flex w-full max-w-4xl flex-1 overflow-hidden px-4 py-4">
        <GenieChat token={token} onCartMutated={() => refreshCart()} inline />
      </main>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={async (tok, usr, rt) => {
          localStorage.setItem("twiggy_token", tok);
          if (rt) localStorage.setItem("twiggy_refresh_token", rt);
          setToken(tok);
          setUserEmail(usr.email);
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
          setToast(msg);
          setTimeout(() => setToast(null), 3000);
        }}
      />
      <CartDrawer open={cartOpen} onClose={() => setCartOpen(false)} cart={cart} token={token} onRefreshCart={() => refreshCart()} />
    </div>
  );
}
