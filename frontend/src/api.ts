const BASE = import.meta.env.VITE_API_URL ?? "/api";

let token = localStorage.getItem("token") ?? "";
let onExpired = () => {};
export const hasToken = () => !!token;
export const setToken = (value: string) => {
  token = value;
  if (value) localStorage.setItem("token", value); else localStorage.removeItem("token");
};
export const whenSessionExpires = (callback: () => void) => { onExpired = callback; };

export async function api<T = void>(path: string, method = "GET", body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method,
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Cannot reach the server. Check that the backend is running.");
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail;
    if (res.status === 401 && token) { setToken(""); onExpired(); }
    if (typeof detail === "string") throw new Error(detail);
    throw new Error(res.status >= 500 ? "The server is not responding. Check that the backend is running." : "The request was not accepted.");
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export type Role = "customer" | "admin" | "courier";
export type Zone = "centre" | "riga" | "outside";
export type Status = "new" | "confirmed" | "assigned" | "out_for_delivery" | "delivered" | "cancelled";
export interface User { id: number; email: string; full_name: string; phone: string; address: string; birth_date: string | null; role: Role }
export interface Category { id: number; name: string }
export interface Product {
  id: number; name: string; description: string; price: number; stock: number; volume_ml: number; is_alcoholic: boolean;
  abv: number; category_id: number; category: Category; rating: number | null; review_count: number;
}
export interface Review { id: number; user_id: number; author: string; rating: number; comment: string; created_at: string }
export interface CartItem { product_id: number; quantity: number; product: Product }
export interface Slot { id: number; starts_at: string; ends_at: string; capacity: number; free: number }
export interface Contact { id: number; full_name: string; phone: string }
export interface Order {
  id: number; status: Status; zone: Zone; address: string; payment_method: "card" | "cash"; payment_status: string;
  delivery_fee: number; total: number; created_at: string; slot: { starts_at: string; ends_at: string };
  customer: Contact; courier: Contact | null;
  items: { product_id: number; product_name: string; quantity: number; unit_price: number }[];
}
export interface AddResult { added: number; skipped: string[] }
export interface DeliveryOptions { fees: Record<Zone, number>; free_from: number }
export interface Stats {
  revenue: number; orders: number; average_order: number; open_orders: number;
  sales_by_day: { day: string; total: number }[]; top_products: { name: string; quantity: number }[];
  low_stock: { id: number; name: string; stock: number }[];
}
