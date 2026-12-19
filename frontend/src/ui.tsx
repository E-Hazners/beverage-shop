/* Small building blocks shared by all pages. */
import { createContext, FormEvent, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, CartItem, Order, Product, Status, User, Zone } from "./api";

export const money = (n: number) => `€${n.toFixed(2)}`;
export const volume = (ml: number) => (ml >= 1000 ? `${ml / 1000} L` : `${ml} ml`);
const time = (iso: string) => iso.slice(11, 16);
export const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
export const period = (s: { starts_at: string; ends_at: string }) => `${day(s.starts_at)}, ${time(s.starts_at)}–${time(s.ends_at)}`;
export const hours = (s: { starts_at: string; ends_at: string }) => `${time(s.starts_at)}–${time(s.ends_at)}`;
export const ZONES: Record<Zone, string> = { centre: "Riga centre", riga: "Rest of Riga", outside: "Outside Riga" };
export const STATUS: Record<Status, string> = {
  new: "New", confirmed: "Confirmed", assigned: "Courier assigned", out_for_delivery: "Out for delivery",
  delivered: "Delivered", cancelled: "Cancelled",
};
export const PAYMENT: Record<string, string> = { pending: "Pay on delivery", paid: "Paid", refunded: "Refunded", void: "Not charged" };

/* ---- routing: the page is kept in the address after #, so links and the back button work ---- */
export const go = (path: string) => { location.hash = path; };
export function usePath() {
  const read = () => location.hash.slice(1) || "/";
  const [path, setPath] = useState(read);
  useEffect(() => {
    const update = () => { setPath(read()); window.scrollTo(0, 0); };
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return path;
}

/* ---- data shared between pages ---- */
export interface Shop {
  user: User | null; setUser: (u: User | null) => void;
  cart: CartItem[]; setQuantity: (p: Product, quantity: number) => Promise<void>; addToCart: (p: Product, quantity?: number) => Promise<void>;
  reloadCart: () => Promise<void>;
  favourites: Product[]; toggleFavourite: (p: Product) => Promise<void>;
  signIn: (token: string) => Promise<void>; signOut: () => void;
  notify: (text: string, kind?: "ok" | "error") => void;
}
export const ShopContext = createContext<Shop>(null as unknown as Shop);
export const useShop = () => useContext(ShopContext);

/** Loads data and keeps the loading and error states in one place. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let current = true; // ignore an answer that arrives after a newer request was sent
    load().then(d => { if (current) { setData(d); setError(""); } }, e => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [...deps, version]);
  return { data, error, reload: useCallback(() => setVersion(v => v + 1), []) };
}
export const useOrders = () => useLoad(() => api<Order[]>("/orders"), []);

/** A form that blocks double submits and shows the server's message next to its button. */
export function Form({ onSubmit, submit, children, className = "" }: { onSubmit: () => Promise<unknown>; submit: string; children: ReactNode; className?: string }) {
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  const handle = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try { await onSubmit(); } catch (x) { setError((x as Error).message); } finally { setBusy(false); }
  };
  return <form className={`form ${className}`} onSubmit={handle}>{children}
    {error && <p className="error" role="alert">{error}</p>}
    <button className="primary" disabled={busy}>{busy ? "Please wait…" : submit}</button></form>;
}
export const Field = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) =>
  <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;

export const State = ({ error, children }: { error?: string; children?: ReactNode }) =>
  <p className={error ? "error" : "empty"}>{error || children || "Loading…"}</p>;
export const StatusBadge = ({ status }: { status: Status }) => <span className={`badge ${status}`}>{STATUS[status]}</span>;
export const Stars = ({ value }: { value: number }) =>
  <span className="stars" role="img" aria-label={`${value} out of 5 stars`}>{"★".repeat(Math.round(value))}<i>{"★".repeat(5 - Math.round(value))}</i></span>;

export function Quantity({ value, max, onChange, label }: { value: number; max: number; onChange: (n: number) => void; label: string }) {
  return <div className="quantity" role="group" aria-label={`Quantity of ${label}`}>
    <button type="button" aria-label="Less" disabled={value <= 1} onClick={() => onChange(value - 1)}>−</button>
    <output>{value}</output>
    <button type="button" aria-label="More" disabled={value >= max} onClick={() => onChange(value + 1)}>+</button></div>;
}

/* ---- product illustrations, drawn in code: colours come from the product name ---- */
const DRINKS: [RegExp, string, string][] = [ // pattern, drink colour, background
  [/sparkling water/i, "#8fd0e8", "#e3f3f8"], [/water/i, "#5fb4dc", "#e0f0f8"], [/orange/i, "#f39a2b", "#fdeeda"],
  [/apple/i, "#c9c644", "#f5f5d8"], [/tomato/i, "#d94f3d", "#fbe4df"], [/cola/i, "#4a2a20", "#f0e4de"],
  [/lemon/i, "#efd544", "#fbf7d6"], [/energy/i, "#3f7fd9", "#e2ebfa"], [/dark beer/i, "#59321c", "#efe5da"],
  [/wheat/i, "#e9b94f", "#fbf1d9"], [/beer|lager/i, "#e2a024", "#fbeed3"], [/red wine/i, "#7d1f3a", "#f5e1e7"],
  [/sparkling wine/i, "#dcc77c", "#f7f2dd"], [/wine/i, "#d8d27a", "#f5f4dc"], [/vodka/i, "#bfd5dd", "#e8f0f2"], [/whisky/i, "#b9692a", "#f7e8d8"],
];
export function Picture({ product }: { product: Product }) {
  const [, drink, background] = DRINKS.find(([pattern]) => pattern.test(product.name)) ?? [0, "#4f9b7f", "#e2f0ea"];
  const category = product.category.name;
  const label = <rect x="39" y="66" width="42" height="24" rx="2" fill="#fff" opacity=".92" />;
  const shapes: Record<string, ReactNode> = {
    can: <><rect x="38" y="30" width="44" height="80" rx="8" fill={drink} /><path d="M42 30h36l-4-7H46z" fill="#c9d1d3" /><rect x="38" y="54" width="44" height="30" fill="#fff" opacity=".9" /><path d="M62 58l-9 12h7l-3 10 10-13h-7z" fill={drink} /></>,
    carton: <><path d="M38 42l22-18 22 18v68H38z" fill={drink} /><path d="M38 42l22-18 22 18z" fill="#000" opacity=".14" /><rect x="54" y="16" width="12" height="9" rx="2" fill="#fff" stroke="#0002" /><circle cx="60" cy="74" r="14" fill="#fff" opacity=".92" /><circle cx="60" cy="74" r="8" fill={drink} /></>,
    wine: <><path d="M54 12h12v28c0 8 15 10 15 24v46H39V64c0-14 15-16 15-24z" fill={drink} /><path d="M54 12h12v15H54z" fill="#0006" />{label}<path d="M46 74h28M46 81h18" stroke={drink} strokeWidth="2.5" /></>,
    spirits: <><path d="M53 22h14v16c0 5 17 6 17 16v56H36V54c0-10 17-11 17-16z" fill={drink} /><rect x="51" y="13" width="18" height="12" rx="2" fill="#2d3b38" />{label}<path d="M46 78h28" stroke={drink} strokeWidth="3" /></>,
    bottle: <><path d="M53 20h14v14c0 9 14 11 14 24v46a6 6 0 0 1-6 6H45a6 6 0 0 1-6-6V58c0-13 14-15 14-24z" fill={drink} /><rect x="51" y="12" width="18" height="9" rx="2" fill="#2d3b38" />{label}<path d="M46 78q7-7 14 0t14 0" stroke={drink} strokeWidth="3" fill="none" /></>,
  };
  const kind = /energy/i.test(product.name) ? "can" : ({ Juice: "carton", Wine: "wine", Spirits: "spirits" } as Record<string, string>)[category] ?? "bottle";
  return <svg className="picture" viewBox="0 0 120 120" role="img" aria-label={`Illustration of ${product.name}`} style={{ background }}>
    <ellipse cx="60" cy="111" rx="34" ry="4" fill="#0001" />{shapes[kind]}<path d="M46 58v44" stroke="#fff" strokeWidth="3" strokeLinecap="round" opacity=".3" /></svg>;
}
