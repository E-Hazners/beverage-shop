import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { api, setToken, hasToken, getRole, Product, Category, CartItem, Slot, Order, Courier } from "./api";

const fmt = (n: number) => n.toFixed(2) + " €";
const STATUS_LABEL: Record<string, string> = { new: "New", confirmed: "Confirmed", assigned: "Courier assigned", out_for_delivery: "Out for delivery", delivered: "Delivered", cancelled: "Cancelled" };
const Badge = ({ s }: { s: string }) => <span className="badge">{STATUS_LABEL[s] ?? s}</span>;

function Login({ onDone }: { onDone: () => void }) {
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [full_name, setName] = useState(""); const [birth_date, setBirth] = useState("");
  const [mode, setMode] = useState<"login" | "register">("login"); const [err, setErr] = useState("");
  const submit = async () => {
    try {
      if (mode === "register") await api("/auth/register", { method: "POST", body: { email, password, full_name, birth_date: birth_date || null } });
      const t = await api<{ access_token: string; role: string }>("/auth/login", { method: "POST", body: { email, password } });
      setToken(t.access_token, t.role); onDone();
    } catch (e) { setErr((e as Error).message); }
  };
  return (<section><h2>{mode === "login" ? "Log in" : "Register"}</h2>
    <input placeholder="Email" value={email} onChange={e => setEmail(e.target.value)} />
    <input placeholder="Password (min 8)" type="password" value={password} onChange={e => setPassword(e.target.value)} />
    {mode === "register" && <><input placeholder="Full name" value={full_name} onChange={e => setName(e.target.value)} />
      <label>Date of birth <input type="date" value={birth_date} onChange={e => setBirth(e.target.value)} /></label></>}
    <button onClick={submit}>{mode === "login" ? "Log in" : "Register"}</button>
    <button className="secondary" onClick={() => setMode(mode === "login" ? "register" : "login")}>{mode === "login" ? "Need an account?" : "Have an account?"}</button>
    {err && <p className="err">{err}</p>}</section>);
}

/* ---------------- Customer ---------------- */
function Catalogue({ onChange }: { onChange: () => void }) {
  const [items, setItems] = useState<Product[]>([]); const [cats, setCats] = useState<Category[]>([]);
  const [q, setQ] = useState(""); const [cat, setCat] = useState(""); const [sort, setSort] = useState("name"); const [msg, setMsg] = useState("");
  useEffect(() => { api<Category[]>("/categories").then(setCats); }, []);
  useEffect(() => {
    const p = new URLSearchParams({ sort }); if (q) p.set("q", q); if (cat) p.set("category_id", cat);
    api<Product[]>("/products?" + p).then(setItems);
  }, [q, cat, sort]);
  const add = async (id: number) => { try { await api("/cart", { method: "POST", body: { product_id: id, quantity: 1 } }); setMsg("Added to cart"); onChange(); } catch (e) { setMsg((e as Error).message); } };
  return (<section><h2>Catalogue</h2>
    <input placeholder="Search" value={q} onChange={e => setQ(e.target.value)} />
    <select value={cat} onChange={e => setCat(e.target.value)}><option value="">All categories</option>{cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
    <select value={sort} onChange={e => setSort(e.target.value)}><option value="name">Name</option><option value="price">Price: low to high</option><option value="-price">Price: high to low</option></select>
    {msg && <p>{msg}</p>}
    <div className="grid">{items.map(p => (<div key={p.id} className="card"><b>{p.name}</b>
      <div>{p.volume_ml} ml {p.is_alcoholic && <span title="18+">· {p.abv}% · 18+</span>}</div>
      <div>{fmt(p.price)}</div><button disabled={p.stock < 1} onClick={() => add(p.id)}>{p.stock < 1 ? "Out of stock" : "Add to cart"}</button></div>))}</div></section>);
}

function Cart({ version, onChange }: { version: number; onChange: () => void }) {
  const [items, setItems] = useState<CartItem[]>([]); const [slots, setSlots] = useState<Slot[]>([]);
  const [slot, setSlot] = useState(""); const [address, setAddress] = useState(""); const [msg, setMsg] = useState(""); const [ok, setOk] = useState(false);
  useEffect(() => { api<CartItem[]>("/cart").then(setItems).catch(() => {}); api<Slot[]>("/slots").then(setSlots); }, [version]);
  const total = items.reduce((s, i) => s + i.product.price * i.quantity, 0);
  const remove = async (id: number) => { await api(`/cart/${id}`, { method: "DELETE" }); onChange(); };
  const order = async () => {
    try { const o = await api<Order>("/orders", { method: "POST", body: { slot_id: Number(slot), address } }); setOk(true); setMsg(`Order #${o.id} placed, total ${fmt(o.total)}`); onChange(); }
    catch (e) { setOk(false); setMsg((e as Error).message); }
  };
  return (<section><h2>Cart</h2>
    {!items.length && <p>Your cart is empty.</p>}
    {items.map(i => <div key={i.product_id}>{i.product.name} × {i.quantity} — {fmt(i.product.price * i.quantity)} <button className="secondary" onClick={() => remove(i.product_id)}>Remove</button></div>)}
    <p>Subtotal: <b>{fmt(total)}</b> (delivery is free from 50 €, otherwise 3.99 €)</p>
    <select value={slot} onChange={e => setSlot(e.target.value)}><option value="">Delivery slot</option>{slots.map(s => <option key={s.id} value={s.id}>{new Date(s.starts_at).toLocaleString()}</option>)}</select>
    <input placeholder="Delivery address" value={address} onChange={e => setAddress(e.target.value)} />
    <button disabled={!items.length || !slot || address.length < 5} onClick={order}>Place order</button>{msg && <p className={ok ? "ok" : "err"}>{msg}</p>}</section>);
}

function MyOrders({ version }: { version: number }) {
  const [orders, setOrders] = useState<Order[]>([]);
  useEffect(() => { api<Order[]>("/orders").then(setOrders); }, [version]);
  return (<section><h2>My orders</h2>{!orders.length && <p>No orders yet.</p>}
    {!!orders.length && <table><thead><tr><th>#</th><th>Address</th><th>Items</th><th>Total</th><th>Status</th></tr></thead><tbody>
      {orders.map(o => <tr key={o.id}><td>{o.id}</td><td>{o.address}</td><td>{o.items.reduce((s, i) => s + i.quantity, 0)}</td><td>{fmt(o.total)}</td><td><Badge s={o.status} /></td></tr>)}</tbody></table>}</section>);
}

function CustomerView() {
  const [v, setV] = useState(0); const bump = () => setV(x => x + 1);
  return <><Catalogue onChange={bump} /><Cart version={v} onChange={bump} /><MyOrders version={v} /></>;
}

/* ---------------- Admin ---------------- */
const EMPTY = { name: "", description: "", price: 1, stock: 0, volume_ml: 500, is_alcoholic: false, abv: 0, category_id: 0 };
function AdminProducts() {
  const [items, setItems] = useState<Product[]>([]); const [cats, setCats] = useState<Category[]>([]);
  const [form, setForm] = useState<typeof EMPTY & { id?: number }>(EMPTY); const [msg, setMsg] = useState(""); const [newCat, setNewCat] = useState("");
  const load = () => { api<Product[]>("/products").then(setItems); api<Category[]>("/categories").then(c => { setCats(c); setForm(f => f.category_id ? f : { ...f, category_id: c[0]?.id ?? 0 }); }); };
  useEffect(load, []);
  const save = async () => {
    try {
      const { id, ...body } = form;
      await api(id ? `/products/${id}` : "/products", { method: id ? "PUT" : "POST", body });
      setMsg("Saved"); setForm({ ...EMPTY, category_id: cats[0]?.id ?? 0 }); load();
    } catch (e) { setMsg((e as Error).message); }
  };
  const del = async (id: number) => { if (confirm("Delete this product?")) { try { await api(`/products/${id}`, { method: "DELETE" }); load(); } catch (e) { setMsg((e as Error).message); } } };
  const addCat = async () => { if (newCat) { await api("/categories", { method: "POST", body: { name: newCat } }); setNewCat(""); load(); } };
  const set = (k: string, v: unknown) => setForm({ ...form, [k]: v });
  return (<section><h2>Inventory</h2>
    <div><input placeholder="Name" value={form.name} onChange={e => set("name", e.target.value)} />
      <input type="number" step="0.01" style={{ width: 80 }} title="Price" value={form.price} onChange={e => set("price", Number(e.target.value))} />
      <input type="number" style={{ width: 70 }} title="Stock" value={form.stock} onChange={e => set("stock", Number(e.target.value))} />
      <input type="number" style={{ width: 80 }} title="Volume ml" value={form.volume_ml} onChange={e => set("volume_ml", Number(e.target.value))} />
      <select value={form.category_id} onChange={e => set("category_id", Number(e.target.value))}>{cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
      <label><input type="checkbox" checked={form.is_alcoholic} onChange={e => set("is_alcoholic", e.target.checked)} /> Alcohol</label>
      {form.is_alcoholic && <input type="number" step="0.1" style={{ width: 70 }} title="ABV %" value={form.abv} onChange={e => set("abv", Number(e.target.value))} />}
      <button onClick={save}>{form.id ? "Update" : "Add product"}</button>{form.id && <button className="secondary" onClick={() => setForm({ ...EMPTY, category_id: cats[0]?.id ?? 0 })}>Cancel</button>}</div>
    <div><input placeholder="New category" value={newCat} onChange={e => setNewCat(e.target.value)} /><button className="secondary" onClick={addCat}>Add category</button></div>
    {msg && <p>{msg}</p>}
    <table><thead><tr><th>Name</th><th>Price</th><th>Stock</th><th>Alcohol</th><th></th></tr></thead><tbody>
      {items.map(p => <tr key={p.id}><td>{p.name}</td><td>{fmt(p.price)}</td><td>{p.stock}</td><td>{p.is_alcoholic ? `${p.abv}%` : "–"}</td>
        <td><button className="secondary" onClick={() => setForm({ ...p, description: "" })}>Edit</button><button className="danger" onClick={() => del(p.id)}>Delete</button></td></tr>)}</tbody></table></section>);
}

function AdminOrders() {
  const [orders, setOrders] = useState<Order[]>([]); const [couriers, setCouriers] = useState<Courier[]>([]); const [msg, setMsg] = useState("");
  const load = () => { api<Order[]>("/orders").then(setOrders); api<Courier[]>("/couriers").then(setCouriers); };
  useEffect(load, []);
  const act = async (fn: () => Promise<unknown>) => { try { await fn(); setMsg(""); load(); } catch (e) { setMsg((e as Error).message); } };
  const status = (id: number, s: string) => act(() => api(`/orders/${id}/status`, { method: "PATCH", body: { status: s } }));
  const assign = (id: number, courier_id: number) => act(() => api(`/orders/${id}/assign`, { method: "POST", body: { courier_id } }));
  return (<section><h2>Orders</h2>{msg && <p className="err">{msg}</p>}
    <table><thead><tr><th>#</th><th>Address</th><th>Total</th><th>Status</th><th>Actions</th></tr></thead><tbody>
      {orders.map(o => <tr key={o.id}><td>{o.id}</td><td>{o.address}</td><td>{fmt(o.total)}</td><td><Badge s={o.status} /></td><td>
        {o.status === "new" && <button onClick={() => status(o.id, "confirmed")}>Confirm</button>}
        {o.status === "confirmed" && <select defaultValue="" onChange={e => e.target.value && assign(o.id, Number(e.target.value))}><option value="">Assign courier…</option>{couriers.map(c => <option key={c.id} value={c.id}>{c.full_name}</option>)}</select>}
        {["new", "confirmed", "assigned"].includes(o.status) && <button className="danger" onClick={() => status(o.id, "cancelled")}>Cancel</button>}</td></tr>)}</tbody></table></section>);
}

function AdminSlots() {
  const [slots, setSlots] = useState<Slot[]>([]); const [start, setStart] = useState(""); const [cap, setCap] = useState(10); const [msg, setMsg] = useState("");
  const load = () => api<Slot[]>("/slots").then(setSlots); useEffect(() => { load(); }, []);
  const add = async () => {
    if (!start) return;
    const s = new Date(start); const e = new Date(s.getTime() + 2 * 3600 * 1000);
    try { await api("/slots", { method: "POST", body: { starts_at: s.toISOString().slice(0, 19), ends_at: e.toISOString().slice(0, 19), capacity: cap } }); setMsg("Slot added"); load(); } catch (er) { setMsg((er as Error).message); }
  };
  return (<section><h2>Delivery slots</h2><input type="datetime-local" value={start} onChange={e => setStart(e.target.value)} />
    <input type="number" style={{ width: 70 }} title="Capacity" value={cap} onChange={e => setCap(Number(e.target.value))} /><button onClick={add}>Add 2-hour slot</button>{msg && <span> {msg}</span>}
    <ul>{slots.map(s => <li key={s.id}>{new Date(s.starts_at).toLocaleString()} – {new Date(s.ends_at).toLocaleTimeString()}</li>)}</ul></section>);
}

function AdminView() {
  const [tab, setTab] = useState("orders");
  return <><nav><button className={tab === "orders" ? "" : "secondary"} onClick={() => setTab("orders")}>Orders</button>
    <button className={tab === "products" ? "" : "secondary"} onClick={() => setTab("products")}>Inventory</button>
    <button className={tab === "slots" ? "" : "secondary"} onClick={() => setTab("slots")}>Delivery slots</button></nav>
    {tab === "orders" && <AdminOrders />}{tab === "products" && <AdminProducts />}{tab === "slots" && <AdminSlots />}</>;
}

/* ---------------- Courier ---------------- */
function CourierView() {
  const [orders, setOrders] = useState<Order[]>([]); const [msg, setMsg] = useState("");
  const load = () => api<Order[]>("/orders").then(setOrders); useEffect(() => { load(); }, []);
  const set = async (id: number, s: string) => { try { await api(`/orders/${id}/status`, { method: "PATCH", body: { status: s } }); load(); } catch (e) { setMsg((e as Error).message); } };
  return (<section><h2>My deliveries</h2>{msg && <p className="err">{msg}</p>}{!orders.length && <p>No deliveries assigned.</p>}
    <table><tbody>{orders.map(o => <tr key={o.id}><td>#{o.id}</td><td>{o.address}</td><td><Badge s={o.status} /></td><td>
      {o.status === "assigned" && <button onClick={() => set(o.id, "out_for_delivery")}>Start delivery</button>}
      {o.status === "out_for_delivery" && <button onClick={() => set(o.id, "delivered")}>Mark delivered</button>}</td></tr>)}</tbody></table></section>);
}

function App() {
  const [auth, setAuth] = useState(hasToken()); const role = getRole();
  if (!auth) return <main><h1>Beverage Shop</h1><Login onDone={() => setAuth(true)} /></main>;
  return (<main><h1>Beverage Shop <span><small>{role}</small> <button className="secondary" onClick={() => { setToken(""); setAuth(false); }}>Log out</button></span></h1>
    {role === "admin" ? <AdminView /> : role === "courier" ? <CourierView /> : <CustomerView />}</main>);
}
createRoot(document.getElementById("root")!).render(<App />);
