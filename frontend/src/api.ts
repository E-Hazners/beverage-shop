const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
let token = localStorage.getItem("token") ?? "";
export const setToken = (t: string, role = "") => {
  token = t;
  if (t) { localStorage.setItem("token", t); localStorage.setItem("role", role); }
  else { localStorage.removeItem("token"); localStorage.removeItem("role"); }
};
export const getRole = () => localStorage.getItem("role") ?? "";
export const hasToken = () => !!token;

export async function api<T>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const res = await fetch(BASE + path, {
    method: opts.method ?? "GET",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? res.statusText);
  return res.status === 204 ? (undefined as T) : res.json();
}

export interface Product { id: number; name: string; price: number; stock: number; volume_ml: number; is_alcoholic: boolean; abv: number; category_id: number }
export interface Category { id: number; name: string }
export interface CartItem { product_id: number; quantity: number; product: Product }
export interface Slot { id: number; starts_at: string; ends_at: string }
export interface OrderItem { product_id: number; quantity: number; unit_price: number }
export interface Order { id: number; status: string; total: number; delivery_fee: number; address: string; courier_id: number | null; customer_id: number; slot_id: number; items: OrderItem[] }
export interface Courier { id: number; full_name: string; email: string }
