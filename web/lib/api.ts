import foodImages from "@/data/food-images.json";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const VARIANT_RE = /\s*\((Regular|Large|Special|Combo)\)\s*$/i;

export function splitDishVariant(rawName: string): { baseName: string; variant: string | null } {
  const match = rawName.match(VARIANT_RE);
  if (!match) return { baseName: rawName, variant: null };
  return {
    baseName: rawName.replace(VARIANT_RE, "").trim(),
    variant: match[1].charAt(0).toUpperCase() + match[1].slice(1).toLowerCase(),
  };
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string | null;
  description: string | null;
  rating: number | null;
  is_open: boolean;
  price_band: number | null;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number | null;
}

export interface CartItem {
  id: string;
  dish_id: string;
  dish_name: string;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  quantity: number;
  unit_price: number;
  item_total: number;
}

export interface CartData {
  cart_id: string;
  restaurant: { id: string | null; name: string; city: string; is_open: boolean } | null;
  restaurants?: Array<{ id: string; name: string; city: string; is_open: boolean }>;
  items: CartItem[];
  subtotal: number;
  total_amount: number;
}

const DISH_KEYWORDS: Array<[RegExp, string]> = [
  [/biryani|pulao/i, "Biryani"],
  [/dosa|idli|vada|uttapam|sambar/i, "South Indian"],
  [/noodle|manchurian|fried rice|momos|hakka|chilli/i, "Chinese"],
  [/gulab|jamun|brownie|custard|rasmalai|chikki|halwa|kheer|ice cream/i, "Desserts"],
  [/chaat|samosa|pav|pani puri|bhel|tikki|pakora/i, "Street Food"],
  [/salad|bowl|quinoa|sprout/i, "Healthy"],
  [/paneer|dal|naan|roti|butter chicken|tikka|masala|korma|paratha/i, "North Indian"],
];

export function getFoodImage(
  cuisine?: string | null,
  restaurantId?: string,
  dishId?: string,
  dishName?: string
): string {
  const fallbackUrl = (foodImages.fallback as { secure_url?: string; image?: string }).secure_url || "";
  const dishes = foodImages.dishes as Record<string, { secure_url?: string }>;
  if (dishId && dishes[dishId]?.secure_url) {
    return dishes[dishId].secure_url!;
  }
  const restaurants = foodImages.restaurants as Record<string, { secure_url?: string }>;
  if (restaurantId && restaurants[restaurantId]?.secure_url) {
    return restaurants[restaurantId].secure_url!;
  }
  const baseDishes = (foodImages as { base_dishes?: Record<string, { secure_url?: string }> }).base_dishes;
  if (dishName && baseDishes) {
    const cleanName = dishName.replace(/\s*\((Regular|Large|Special|Combo)\)\s*$/i, "").trim();
    if (baseDishes[cleanName]?.secure_url) {
      return baseDishes[cleanName].secure_url!;
    }
  }
  const categories = foodImages.categories as Record<string, { secure_url?: string }>;
  if (dishName) {
    for (const [pattern, cat] of DISH_KEYWORDS) {
      if (pattern.test(dishName) && categories[cat]?.secure_url) {
        return categories[cat].secure_url!;
      }
    }
  }
  if (cuisine && categories[cuisine]?.secure_url) {
    return categories[cuisine].secure_url!;
  }
  return fallbackUrl;
}

export async function tryRefreshToken(): Promise<string | null> {
  if (typeof window === "undefined") return null;
  const rt = localStorage.getItem("twiggy_refresh_token");
  if (!rt) return null;
  try {
    const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: rt }),
    });
    if (!res.ok) return null;
    const data = await res.json();
    if (data.access_token) {
      localStorage.setItem("twiggy_token", data.access_token);
      if (data.refresh_token) localStorage.setItem("twiggy_refresh_token", data.refresh_token);
      window.dispatchEvent(new CustomEvent("twiggy-token-refreshed", { detail: data.access_token }));
      return data.access_token;
    }
  } catch {
    // ignore
  }
  return null;
}

export async function apiFetch<T>(path: string, token?: string | null, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  let res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401 && token) {
    const newToken = await tryRefreshToken();
    if (newToken) {
      headers["Authorization"] = `Bearer ${newToken}`;
      res = await fetch(`${API_BASE}${path}`, { ...init, headers });
    }
  }
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data?.error?.message || data?.detail || `Request failed (${res.status})`);
  }
  return data as T;
}
