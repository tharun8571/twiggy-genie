"use client";

import { useCallback, useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { MapPin, Search, ShoppingBag, Sparkles, Star, Store, User as UserIcon, LogOut, X } from "lucide-react";
import { apiFetch, CartData, Dish, getFoodImage, Restaurant, splitDishVariant } from "@/lib/api";
import { AuthModal } from "@/components/AuthModal";
import { CartDrawer } from "@/components/CartDrawer";
import { ProfileModal } from "@/components/ProfileModal";

const CATEGORIES = ["All", "South Indian", "North Indian", "Biryani", "Chinese", "Desserts", "Street Food"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function BrowsePage() {
  const [city, setCity] = useState("Bengaluru");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("All");
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [token, setToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [cart, setCart] = useState<CartData | null>(null);
  const [cartOpen, setCartOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [addedDishId, setAddedDishId] = useState<string | null>(null);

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

  useEffect(() => {
    const params = new URLSearchParams({ city, limit: "12" });
    if (category !== "All") params.set("cuisine", category);
    const path = search.trim()
      ? `/api/v1/restaurants/search?q=${encodeURIComponent(search)}&${params.toString()}`
      : `/api/v1/restaurants?${params.toString()}`;
    apiFetch<Restaurant[]>(path).then(setRestaurants).catch(() => setRestaurants([]));
    apiFetch<Dish[]>(`/api/v1/dishes?city=${encodeURIComponent(city)}&limit=8`).then(setDishes).catch(() => setDishes([]));
  }, [city, category, search]);

  const handleLogout = () => {
    localStorage.removeItem("twiggy_token");
    localStorage.removeItem("twiggy_refresh_token");
    setToken(null);
    setUserEmail(null);
    setCart(null);
    setToast("Signed out");
    setTimeout(() => setToast(null), 2000);
  };

  const openMenu = async (rest: Restaurant) => {
    setSelectedRest(rest);
    const items = await apiFetch<Dish[]>(`/api/v1/restaurants/${rest.id}/menu?limit=25`);
    setMenu(items);
  };

  const addToCart = async (dishId: string) => {
    if (!token) {
      setAuthOpen(true);
      return;
    }
    try {
      const updated = await apiFetch<CartData>("/api/v1/cart/items", token, {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      });
      setCart(updated);
      setAddedDishId(dishId);
      setTimeout(() => setAddedDishId((prev) => (prev === dishId ? null : prev)), 1500);
      setToast("Added to cart");
      setTimeout(() => setToast(null), 2000);
    } catch (e: unknown) {
      setToast(e instanceof Error ? e.message : "Could not add dish");
      setTimeout(() => setToast(null), 3500);
    }
  };

  const updateCartQty = async (itemId: string, qty: number) => {
    if (!token) return;
    try {
      const updated = qty <= 0
        ? await apiFetch<CartData>(`/api/v1/cart/items/${itemId}`, token, { method: "DELETE" })
        : await apiFetch<CartData>(`/api/v1/cart/items/${itemId}`, token, {
            method: "PATCH",
            body: JSON.stringify({ quantity: qty }),
          });
      setCart(updated);
    } catch (e: unknown) {
      setToast(e instanceof Error ? e.message : "Failed to update quantity");
      setTimeout(() => setToast(null), 3000);
    }
  };

  const cartCount = cart?.items.reduce((sum, i) => sum + i.quantity, 0) || 0;

  return (
    <div className="min-h-screen bg-[#101010] text-white">
      <header className="sticky top-0 z-30 border-b border-[#303030] bg-[#101010]/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3.5">
          <div className="flex items-center gap-4">
            <Link href="/" className="flex items-center gap-1.5 text-lg font-bold tracking-tight">
              <Sparkles className="h-5 w-5 text-[#F5A623]" />
              Twiggy <span className="text-[#F5A623]">Genie</span>
            </Link>
            <nav className="hidden items-center gap-2 text-xs font-medium sm:flex">
              <Link href="/" className="rounded-full border border-[#303030] bg-[#1B1B1B] px-3 py-1.5 text-[#A5A5A5] hover:text-white">
                Genie Chat
              </Link>
              <Link href="/browse" className="flex items-center gap-1 rounded-full bg-[#F5A623] px-3 py-1.5 text-black">
                <Store className="h-3.5 w-3.5" /> Browse
              </Link>
            </nav>
            <div className="hidden items-center gap-1.5 rounded-full border border-[#303030] bg-[#1B1B1B] px-3 py-1.5 text-xs md:flex">
              <MapPin className="h-3.5 w-3.5 text-[#F5A623]" />
              <select value={city} onChange={(e) => setCity(e.target.value)} className="bg-transparent text-white focus:outline-none">
                {CITIES.map((c) => (
                  <option key={c} value={c} className="bg-[#1B1B1B]">{c}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="hidden max-w-xs flex-1 items-center gap-2 rounded-full border border-[#303030] bg-[#1B1B1B] px-3.5 py-2 lg:flex">
            <Search className="h-4 w-4 text-[#A5A5A5]" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search restaurants..."
              className="w-full bg-transparent text-sm text-white placeholder-[#A5A5A5] focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-2.5">
            {token ? (
              <>
                <button onClick={() => setProfileOpen(true)} className="flex items-center gap-1.5 rounded-full border border-[#303030] bg-[#1B1B1B] px-3 py-1.5 text-xs font-medium hover:border-[#F5A623]">
                  <UserIcon className="h-3.5 w-3.5 text-[#F5A623]" />
                  Profile
                </button>
                <button onClick={handleLogout} className="flex items-center gap-1.5 rounded-full border border-[#303030] bg-[#1B1B1B] px-3 py-1.5 text-xs font-medium hover:border-[#F5A623]">
                  <LogOut className="h-3.5 w-3.5 text-[#F5A623]" />
                  {userEmail ? userEmail.split("@")[0] : "Sign Out"}
                </button>
              </>
            ) : (
              <button onClick={() => setAuthOpen(true)} className="flex items-center gap-1.5 rounded-full bg-[#F5A623] px-3.5 py-1.5 text-xs font-semibold text-black hover:bg-[#e09612]">
                <UserIcon className="h-3.5 w-3.5" />
                Sign In
              </button>
            )}
            <button onClick={() => setCartOpen(true)} className="relative flex items-center gap-1.5 rounded-full bg-[#242424] px-3.5 py-1.5 text-xs font-medium hover:bg-[#303030]">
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

      <main className="mx-auto max-w-6xl space-y-8 px-4 py-6">
        <section className="flex gap-2 overflow-x-auto pb-1">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategory(cat)}
              className={`shrink-0 rounded-full px-4 py-2 text-xs font-medium transition ${
                category === cat ? "bg-[#F5A623] text-black" : "border border-[#303030] bg-[#1B1B1B] text-[#A5A5A5] hover:text-white"
              }`}
            >
              {cat}
            </button>
          ))}
        </section>

        <section>
          <h2 className="mb-4 text-lg font-semibold">Popular Restaurants in {city}</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.map((r) => (
              <div
                key={r.id}
                onClick={() => openMenu(r)}
                className="group cursor-pointer overflow-hidden rounded-2xl border border-[#303030] bg-[#1B1B1B] transition hover:border-[#F5A623]/60"
              >
                <div className="relative flex h-44 w-full items-center justify-center bg-[#F5A623] p-6 text-center">
                  <span className={`absolute right-3 top-3 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${r.is_open ? "bg-black/70 text-emerald-300" : "bg-black/70 text-red-300"}`}>
                    {r.is_open ? "Open" : "Closed"}
                  </span>
                  <h3 className="text-xl font-extrabold uppercase tracking-wide text-black drop-shadow-sm transition group-hover:scale-105">
                    {r.name}
                  </h3>
                </div>
                <div className="p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-xs text-[#A5A5A5]">{r.cuisine || "Multi-cuisine"} · {r.city} · {"₹".repeat(r.price_band || 2)}</p>
                    <span className="flex items-center gap-1 rounded-md bg-[#242424] px-1.5 py-0.5 text-xs text-[#F5A623]">
                      <Star className="h-3 w-3 fill-[#F5A623]" /> {r.rating ?? "4.2"}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section>
          <h2 className="mb-4 text-lg font-semibold">Recommended Dishes in {city}</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {dishes.map((d) => {
              const { baseName, variant } = splitDishVariant(d.name);
              return (
              <div key={d.id} className="overflow-hidden rounded-2xl border border-[#303030] bg-[#1B1B1B]">
                <div className="relative h-36 w-full bg-[#242424]">
                  <Image src={getFoodImage(null, d.restaurant_id, d.id, d.name)} alt={d.name} fill sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 25vw" className="object-cover" />
                  {variant && (
                    <span className="absolute left-2 top-2 rounded-md bg-black/75 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-[#F5A623] backdrop-blur-sm">
                      {variant}
                    </span>
                  )}
                </div>
                <div className="p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="truncate text-sm font-medium">{baseName}</h3>
                    <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${d.veg_type === "veg" ? "bg-emerald-400" : d.veg_type === "egg" ? "bg-amber-400" : "bg-red-500"}`} />
                  </div>
                  <div className="mt-2 flex items-center justify-between">
                    <span className="text-sm font-semibold">₹{d.price}</span>
                    {(() => {
                      const inCart = cart?.items.find((i) => i.dish_id === d.id);
                      if (inCart) {
                        return (
                          <div className="flex items-center gap-1.5 rounded-lg border border-[#F5A623]/50 bg-[#242424] px-1.5 py-0.5">
                            <button onClick={() => updateCartQty(inCart.id, inCart.quantity - 1)} className="px-1.5 text-xs font-bold text-[#F5A623] hover:text-white">-</button>
                            <span className="min-w-[16px] text-center text-xs font-semibold">{inCart.quantity}</span>
                            <button onClick={() => updateCartQty(inCart.id, inCart.quantity + 1)} className="px-1.5 text-xs font-bold text-[#F5A623] hover:text-white">+</button>
                          </div>
                        );
                      }
                      return (
                        <button
                          onClick={() => addToCart(d.id)}
                          className={`rounded-lg px-3 py-1 text-xs font-semibold transition active:scale-95 ${
                            addedDishId === d.id ? "bg-emerald-500 text-black" : "bg-[#F5A623] text-black hover:bg-[#e09612]"
                          }`}
                        >
                          {addedDishId === d.id ? "✓ Added" : "Add"}
                        </button>
                      );
                    })()}
                  </div>
                </div>
              </div>
              );
            })}
          </div>
        </section>
      </main>

      {selectedRest && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-[#303030] bg-[#141414]">
            <div className="flex items-center justify-between border-b border-[#303030] bg-[#1B1B1B] px-5 py-4">
              <div>
                <h3 className="text-lg font-semibold">{selectedRest.name}</h3>
                <p className="text-xs text-[#A5A5A5]">{selectedRest.cuisine} · {selectedRest.city}</p>
              </div>
              <button onClick={() => setSelectedRest(null)} className="rounded-lg p-1.5 text-[#A5A5A5] hover:bg-[#242424] hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 space-y-2.5 overflow-y-auto p-5">
              {menu.map((d) => {
                const { baseName, variant } = splitDishVariant(d.name);
                return (
                <div key={d.id} className="flex items-center justify-between rounded-xl border border-[#303030] bg-[#1B1B1B] p-3.5">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className={`h-2.5 w-2.5 rounded-full ${d.veg_type === "veg" ? "bg-emerald-400" : d.veg_type === "egg" ? "bg-amber-400" : "bg-red-500"}`} />
                      <span className="text-sm font-medium">{baseName}</span>
                      {variant && <span className="rounded bg-[#242424] px-1.5 py-0.5 text-[10px] font-semibold text-[#F5A623]">{variant}</span>}
                      {d.jain_friendly && <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] text-emerald-300">Jain</span>}
                    </div>
                    <p className="mt-1 text-xs text-[#A5A5A5]">
                      ₹{d.price} · {d.prep_minutes} min · Spice {d.spice_level}/5
                      {d.allergens.length > 0 ? ` · Allergens: ${d.allergens.join(", ")}` : ""}
                    </p>
                  </div>
                  {(() => {
                    const inCart = cart?.items.find((i) => i.dish_id === d.id);
                    if (inCart) {
                      return (
                        <div className="flex items-center gap-2 rounded-lg border border-[#F5A623]/50 bg-[#242424] px-2 py-1">
                          <button onClick={() => updateCartQty(inCart.id, inCart.quantity - 1)} className="px-1.5 text-sm font-bold text-[#F5A623] hover:text-white">-</button>
                          <span className="min-w-[18px] text-center text-xs font-semibold">{inCart.quantity}</span>
                          <button onClick={() => updateCartQty(inCart.id, inCart.quantity + 1)} className="px-1.5 text-sm font-bold text-[#F5A623] hover:text-white">+</button>
                        </div>
                      );
                    }
                    return (
                      <button
                        onClick={() => addToCart(d.id)}
                        className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition active:scale-95 ${
                          addedDishId === d.id ? "bg-emerald-500 text-black" : "bg-[#F5A623] text-black hover:bg-[#e09612]"
                        }`}
                      >
                        {addedDishId === d.id ? "✓ Added" : "Add"}
                      </button>
                    );
                  })()}
                </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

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
