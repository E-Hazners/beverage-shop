/* Back office: dashboard, orders, products, delivery slots and accounts. */
import { useState } from "react";
import { api, Category, Order, Product, Review, Role, Slot, Stats, Status, User } from "./api";
import { day, Field, Form, hours, money, PAYMENT, period, State, Stars, StatusBadge, useLoad, useOrders, useShop, ZONES } from "./ui";

const TABS: Record<string, [string, () => JSX.Element]> = {
  dashboard: ["Dashboard", Dashboard], orders: ["Orders", Orders], products: ["Products", Products], slots: ["Delivery slots", Slots], accounts: ["Accounts", Accounts],
};
export function Admin({ tab }: { tab: string }) {
  const active = tab in TABS ? tab : "dashboard"; const [title, Page] = TABS[active];
  return <><nav className="tabs" aria-label="Back office">{Object.entries(TABS).map(([key, [name]]) => <a key={key} href={`#/${key}`} aria-current={key === active ? "page" : undefined}>{name}</a>)}</nav>
    <h1>{title}</h1><Page /></>;
}

/** Runs an action, shows the error if it fails, and reloads the list. */
function useAction(reload: () => void) {
  const { notify } = useShop();
  return async (action: () => Promise<unknown>, done?: string) => {
    try { await action(); if (done) notify(done); } catch (e) { notify((e as Error).message, "error"); }
    reload();
  };
}

function Dashboard() {
  const { data, error } = useLoad(() => api<Stats>("/stats"), []);
  if (!data) return <State error={error} />;
  const highest = Math.max(...data.sales_by_day.map(d => d.total), 1);
  return <><div className="tiles">{[["Sales", money(data.revenue)], ["Orders", data.orders], ["Average order", money(data.average_order)], ["Open orders", data.open_orders]].map(([name, value]) =>
    <div className="panel" key={name}><span className="meta">{name}</span><strong>{value}</strong></div>)}</div>
    <p className="meta">Cancelled orders are not counted.</p>
    <section className="panel"><h2>Sales in the last 7 days</h2><div className="bars">{data.sales_by_day.map(d => <div key={d.day}>
      <span>{d.total ? money(d.total) : "–"}</span><i style={{ height: `${d.total / highest * 130}px` }} /><small>{day(d.day)}</small></div>)}</div></section>
    <div className="columns"><section className="panel"><h2>Best sellers</h2>{data.top_products.length ? data.top_products.map(p => <p className="total" key={p.name}><span>{p.name}</span><b>{p.quantity} sold</b></p>) : <State>No sales yet.</State>}</section>
      <section className="panel"><h2>Low stock (30 or fewer)</h2>{data.low_stock.length ? data.low_stock.map(p => <p className="total" key={p.id}><span>{p.name}</span><b>{p.stock} left</b></p>) : <State>All products are well stocked.</State>}</section></div></>;
}

function Orders() {
  const orders = useOrders(); const act = useAction(orders.reload);
  const couriers = useLoad(() => api<User[]>("/couriers"), []);
  const [filter, setFilter] = useState("open");
  const status = (o: Order, value: Status) => act(() => api(`/orders/${o.id}/status`, "PATCH", { status: value }));
  if (!orders.data) return <State error={orders.error} />;
  const closed = (o: Order) => o.status === "delivered" || o.status === "cancelled";
  const shown = orders.data.filter(o => filter === "all" || closed(o) === (filter === "closed"));
  return <><div className="chips" role="group" aria-label="Show orders">{["open", "closed", "all"].map(f => <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f[0].toUpperCase() + f.slice(1)}</button>)}</div>
    {!shown.length && <State>No orders here.</State>}
    <div className="list">{shown.map(o => <section className="panel delivery" key={o.id}><div><h2>#{o.id} · {money(o.total)}</h2>
      <p>{o.customer.full_name} {o.customer.phone}<br />{o.address} ({ZONES[o.zone]})<br />{period(o.slot)}</p>
      <p className="meta">{o.items.map(i => `${i.quantity} × ${i.product_name}`).join(", ")}<br />{o.payment_method === "card" ? "Card" : "Cash"} · {PAYMENT[o.payment_status]}{o.courier && ` · Courier: ${o.courier.full_name}`}</p></div>
      <div className="row"><StatusBadge status={o.status} />
        {o.status === "new" && <button className="primary" onClick={() => status(o, "confirmed")}>Confirm</button>}
        {o.status === "confirmed" && <select aria-label={`Courier for order ${o.id}`} value="" onChange={e => act(() => api(`/orders/${o.id}/assign`, "POST", { courier_id: Number(e.target.value) }))}>
          <option value="">Assign courier…</option>{couriers.data?.map(c => <option key={c.id} value={c.id}>{c.full_name}</option>)}</select>}
        {["new", "confirmed", "assigned"].includes(o.status) && <button className="danger" onClick={() => confirm(`Cancel order #${o.id}?`) && status(o, "cancelled")}>Cancel</button>}</div></section>)}</div></>;
}

type ProductForm = { id?: number; name: string; description: string; price: string; stock: string; volume_ml: string; is_alcoholic: boolean; abv: string; category_id: string };
const EMPTY: ProductForm = { name: "", description: "", price: "", stock: "", volume_ml: "500", is_alcoholic: false, abv: "", category_id: "" };
function Products() {
  const { notify } = useShop();
  const products = useLoad(() => api<Product[]>("/products"), []); const categories = useLoad(() => api<Category[]>("/categories"), []);
  const act = useAction(products.reload);
  const [form, setForm] = useState<ProductForm>(); const [category, setCategory] = useState(""); const [reviewsOf, setReviewsOf] = useState<Product>();
  const set = (key: keyof ProductForm) => (e: { target: { value: string } }) => setForm({ ...form!, [key]: e.target.value });
  const save = async () => {
    const { id, ...f } = form!;
    const body = { ...f, price: Number(f.price), stock: Number(f.stock), volume_ml: Number(f.volume_ml), abv: f.is_alcoholic ? Number(f.abv) : 0, category_id: Number(f.category_id) };
    await api(id ? `/products/${id}` : "/products", id ? "PUT" : "POST", body);
    notify(`${f.name} is saved`); setForm(undefined); products.reload();
  };
  const edit = (p: Product) => { setForm({ id: p.id, name: p.name, description: p.description, price: String(p.price), stock: String(p.stock), volume_ml: String(p.volume_ml), is_alcoholic: p.is_alcoholic, abv: String(p.abv), category_id: String(p.category_id) }); scrollTo(0, 0); };
  if (!products.data) return <State error={products.error} />;
  return <>{form ? <section className="panel"><h2>{form.id ? `Edit ${form.name}` : "New product"}</h2><Form className="two" key={form.id} submit="Save product" onSubmit={save}>
    <Field label="Name"><input required maxLength={120} value={form.name} onChange={set("name")} /></Field>
    <Field label="Category"><select required value={form.category_id} onChange={set("category_id")}><option value="">Choose…</option>{categories.data?.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
    <Field label="Price, €"><input required type="number" min="0.01" step="0.01" value={form.price} onChange={set("price")} /></Field>
    <Field label="Stock"><input required type="number" min="0" value={form.stock} onChange={set("stock")} /></Field>
    <Field label="Volume, ml"><input required type="number" min="1" value={form.volume_ml} onChange={set("volume_ml")} /></Field>
    <Field label="Description"><input maxLength={500} value={form.description} onChange={set("description")} /></Field>
    <label className="option"><input type="checkbox" checked={form.is_alcoholic} onChange={e => setForm({ ...form, is_alcoholic: e.target.checked })} /> Contains alcohol (18+)</label>
    {form.is_alcoholic && <Field label="Alcohol, %"><input required type="number" min="0.1" max="100" step="0.1" value={form.abv} onChange={set("abv")} /></Field>}</Form>
    <button className="link" onClick={() => setForm(undefined)}>Cancel</button></section>
    : <div className="row"><button className="primary" onClick={() => setForm(EMPTY)}>Add product</button>
      <input placeholder="New category" aria-label="New category" maxLength={80} value={category} onChange={e => setCategory(e.target.value)} />
      <button disabled={!category.trim()} onClick={() => act(async () => { await api("/categories", "POST", { name: category }); setCategory(""); categories.reload(); }, "Category is added")}>Add category</button></div>}
    {reviewsOf && <Reviews product={reviewsOf} onClose={() => setReviewsOf(undefined)} onChange={products.reload} />}
    <div className="panel scroll"><table><thead><tr><th>Name</th><th>Category</th><th>Price</th><th>Stock</th><th>Alcohol</th><th>Rating</th><th><span className="hidden">Actions</span></th></tr></thead><tbody>
      {products.data.map(p => <tr key={p.id}><td>{p.name}</td><td>{p.category.name}</td><td>{money(p.price)}</td><td>{p.stock}</td><td>{p.is_alcoholic ? `${p.abv}%` : "–"}</td>
        <td>{p.review_count ? <button className="link" onClick={() => setReviewsOf(p)}>{p.rating} ({p.review_count})</button> : "–"}</td>
        <td className="actions"><button onClick={() => edit(p)}>Edit</button><button className="danger" onClick={() => confirm(`Remove ${p.name} from the shop?`) && act(() => api(`/products/${p.id}`, "DELETE"), `${p.name} is removed`)}>Remove</button></td></tr>)}</tbody></table></div></>;
}

function Reviews({ product, onClose, onChange }: { product: Product; onClose: () => void; onChange: () => void }) {
  const reviews = useLoad(() => api<Review[]>(`/products/${product.id}/reviews`), [product.id]);
  const act = useAction(() => { reviews.reload(); onChange(); });
  return <section className="panel"><h2>Reviews of {product.name}</h2>{reviews.data?.map(r => <p className="total" key={r.id}><span><Stars value={r.rating} /> {r.author}: {r.comment || "no comment"}</span>
    <button className="danger" onClick={() => confirm("Delete this review?") && act(() => api(`/reviews/${r.id}`, "DELETE"), "Review is deleted")}>Delete</button></p>)}
    <button className="link" onClick={onClose}>Close</button></section>;
}

function Slots() {
  const { notify } = useShop(); const slots = useLoad(() => api<Slot[]>("/slots"), []);
  const [date, setDate] = useState(""); const [from, setFrom] = useState("08:00"); const [to, setTo] = useState("10:00"); const [capacity, setCapacity] = useState("10");
  const days = [...new Set(slots.data?.map(s => s.starts_at.slice(0, 10)))];
  const add = async () => {
    await api("/slots", "POST", { starts_at: `${date}T${from}:00`, ends_at: `${date}T${to}:00`, capacity: Number(capacity) });
    notify("Delivery slot is added"); slots.reload();
  };
  return <><p>Slots for the next seven days are created automatically. Add extra ones here.</p>
    <section className="panel"><Form className="two" submit="Add slot" onSubmit={add}>
      <Field label="Date"><input required type="date" value={date} onChange={e => setDate(e.target.value)} /></Field>
      <Field label="Orders it can take"><input required type="number" min="1" value={capacity} onChange={e => setCapacity(e.target.value)} /></Field>
      <Field label="From"><input required type="time" value={from} onChange={e => setFrom(e.target.value)} /></Field>
      <Field label="To"><input required type="time" value={to} onChange={e => setTo(e.target.value)} /></Field></Form></section>
    {!slots.data && <State error={slots.error} />}
    {days.map(d => <section className="panel" key={d}><h2>{day(d)}</h2><div className="chips">{slots.data!.filter(s => s.starts_at.startsWith(d)).map(s =>
      <span className="chip" key={s.id}>{hours(s)} <small>{s.capacity - s.free}/{s.capacity} booked</small></span>)}</div></section>)}</>;
}

function Accounts() {
  const { notify } = useShop(); const users = useLoad(() => api<User[]>("/users"), []);
  const empty = { full_name: "", email: "", password: "", role: "courier" as Role }; const [form, setForm] = useState(empty);
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  return <><section className="panel"><h2>New account</h2><Form className="two" submit="Create account" onSubmit={async () => { await api("/users", "POST", form); notify(`Account for ${form.full_name} is created`); setForm(empty); users.reload(); }}>
    <Field label="Full name"><input required maxLength={120} value={form.full_name} onChange={set("full_name")} /></Field>
    <Field label="Role"><select value={form.role} onChange={set("role")}><option value="courier">Courier</option><option value="admin">Administrator</option></select></Field>
    <Field label="Email"><input required type="email" autoComplete="off" value={form.email} onChange={set("email")} /></Field>
    <Field label="Password" hint="At least 8 characters"><input required type="password" minLength={8} autoComplete="new-password" value={form.password} onChange={set("password")} /></Field></Form></section>
    {!users.data ? <State error={users.error} /> : <div className="panel scroll"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead><tbody>
      {users.data.map(u => <tr key={u.id}><td>{u.full_name}</td><td>{u.email}</td><td>{u.role}</td></tr>)}</tbody></table></div>}</>;
}
