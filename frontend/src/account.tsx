/* Login, registration, profile and the customer's orders. */
import { useState } from "react";
import { AddResult, api, Order, Status, User } from "./api";
import { day, Field, Form, go, money, PAYMENT, period, State, STATUS, StatusBadge, useLoad, useOrders, useShop, ZONES } from "./ui";

const today = () => new Date().toLocaleDateString("sv"); // yyyy-mm-dd in local time

export function Login() {
  const { signIn, cart } = useShop();
  const [register, setRegister] = useState(false);
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [full_name, setName] = useState(""); const [birth_date, setBirth] = useState("");
  const submit = async () => {
    if (register) await api("/auth/register", "POST", { email, password, full_name, birth_date: birth_date || null });
    const { access_token } = await api<{ access_token: string }>("/auth/login", "POST", { email, password });
    const hadCart = cart.length > 0;
    await signIn(access_token);
    if (location.hash === "#/login") go(hadCart ? "/cart" : "/");
  };
  return <section className="panel narrow"><h1>{register ? "Create an account" : "Log in"}</h1>
    <Form key={String(register)} submit={register ? "Create account" : "Log in"} onSubmit={submit}>
      {register && <Field label="Full name"><input required maxLength={120} autoComplete="name" value={full_name} onChange={e => setName(e.target.value)} /></Field>}
      <Field label="Email"><input required type="email" autoComplete="email" placeholder="name@example.com" value={email} onChange={e => setEmail(e.target.value)} /></Field>
      <Field label="Password" hint={register ? "At least 8 characters" : undefined}><input required type="password" minLength={register ? 8 : undefined}
        autoComplete={register ? "new-password" : "current-password"} value={password} onChange={e => setPassword(e.target.value)} /></Field>
      {register && <Field label="Date of birth (optional)" hint="Needed to buy alcohol, 18 or over. It cannot be changed later.">
        <input type="date" min="1900-01-01" max={today()} value={birth_date} onChange={e => setBirth(e.target.value)} /></Field>}</Form>
    <p>{register ? "Already have an account?" : "New to AllCash?"} <button className="link" onClick={() => setRegister(!register)}>{register ? "Log in" : "Create an account"}</button></p></section>;
}

export function Profile() {
  const { user, setUser, notify } = useShop();
  const [form, setForm] = useState({ full_name: user!.full_name, phone: user!.phone, address: user!.address, birth_date: user!.birth_date ?? "" });
  const [current_password, setCurrent] = useState(""); const [new_password, setNew] = useState("");
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  const customer = user!.role === "customer";
  return <><h1>Profile</h1><div className="columns">
    <section className="panel"><h2>Your details</h2><Form submit="Save details" onSubmit={async () => { setUser(await api<User>("/me", "PUT", { ...form, birth_date: form.birth_date || null })); notify("Your details are saved"); }}>
      <Field label="Email"><input disabled value={user!.email} /></Field>
      <Field label="Full name"><input required maxLength={120} value={form.full_name} onChange={set("full_name")} /></Field>
      <Field label="Phone" hint="Shown to the other side of a delivery"><input type="tel" maxLength={30} value={form.phone} onChange={set("phone")} /></Field>
      {customer && <><Field label="Default delivery address"><input maxLength={200} value={form.address} onChange={set("address")} /></Field>
        <Field label="Date of birth" hint={user!.birth_date ? "Cannot be changed" : "Needed to buy alcohol. It cannot be changed later."}>
          <input type="date" min="1900-01-01" max={today()} disabled={!!user!.birth_date} value={form.birth_date} onChange={set("birth_date")} /></Field></>}</Form></section>
    <section className="panel"><h2>Change password</h2><Form submit="Change password" onSubmit={async () => {
      await api("/me/password", "PUT", { current_password, new_password }); setCurrent(""); setNew(""); notify("Your password is changed"); }}>
      <Field label="Current password"><input required type="password" autoComplete="current-password" value={current_password} onChange={e => setCurrent(e.target.value)} /></Field>
      <Field label="New password" hint="At least 8 characters"><input required minLength={8} type="password" autoComplete="new-password" value={new_password} onChange={e => setNew(e.target.value)} /></Field></Form></section></div></>;
}

export function Orders() {
  const orders = useOrders();
  return <><h1>Orders</h1>{!orders.data || orders.error ? <State error={orders.error} /> : !orders.data.length ? <State>No orders yet.</State>
    : <div className="list">{orders.data.map(o => <a className="panel order" key={o.id} href={`#/orders/${o.id}`}>
      <b>#{o.id}</b><span>{o.items.reduce((s, i) => s + i.quantity, 0)} items<small>Delivery {period(o.slot)}</small></span><StatusBadge status={o.status} /><b>{money(o.total)}</b></a>)}</div>}</>;
}

const STEPS: Status[] = ["new", "confirmed", "assigned", "out_for_delivery", "delivered"];
export function OrderPage({ id }: { id: number }) {
  const { reloadCart, notify } = useShop();
  const orders = useLoad(() => api<Order[]>("/orders"), [id]);
  const order = orders.data?.find(o => o.id === id);
  if (!order) return <State error={orders.error || (orders.data && "Order not found")} />;
  const attempt = async (action: () => Promise<void>) => { try { await action(); } catch (e) { notify((e as Error).message, "error"); } };
  const cancel = () => attempt(async () => {
    if (!confirm(`Cancel order #${id}?`)) return;
    await api(`/orders/${id}/cancel`, "POST"); notify(`Order #${id} is cancelled`); orders.reload();
  });
  const reorder = () => attempt(async () => {
    const { added, skipped } = await api<AddResult>(`/orders/${id}/reorder`, "POST");
    await reloadCart();
    if (skipped.length) notify(`Not enough stock for: ${skipped.join(", ")}`, "error"); else notify("Added to your cart");
    if (added) go("/cart");
  });
  const reached = STEPS.indexOf(order.status);
  return <><a className="back" href="#/orders">← All orders</a><h1>Order #{order.id}</h1>
    {order.status === "cancelled" ? <p><StatusBadge status="cancelled" /></p>
      : <ol className="steps">{STEPS.map((s, n) => <li key={s} className={n <= reached ? "done" : ""} aria-current={n === reached ? "step" : undefined}>{STATUS[s]}</li>)}</ol>}
    <div className="columns"><section className="panel"><h2>Items</h2>
      {order.items.map(i => <p className="total" key={i.product_id}><span><a href={`#/product/${i.product_id}`}>{i.product_name}</a> × {i.quantity}</span><span>{money(i.unit_price * i.quantity)}</span></p>)}
      <p className="total"><span>Delivery</span><span>{order.delivery_fee ? money(order.delivery_fee) : "Free"}</span></p>
      <p className="total"><b>Total</b><b>{money(order.total)}</b></p></section>
      <section className="panel"><h2>Delivery</h2><dl><dt>Placed</dt><dd>{day(order.created_at)}</dd><dt>Time</dt><dd>{period(order.slot)}</dd><dt>Address</dt><dd>{order.address}</dd><dt>Zone</dt><dd>{ZONES[order.zone]}</dd>
        <dt>Payment</dt><dd>{order.payment_method === "card" ? "Card" : "Cash"} · {PAYMENT[order.payment_status]}</dd>
        {order.courier && <><dt>Courier</dt><dd>{order.courier.full_name} {order.courier.phone}</dd></>}</dl>
        <div className="row"><button className="primary" onClick={reorder}>Order again</button>
          {["new", "confirmed"].includes(order.status) && <button className="danger" onClick={cancel}>Cancel order</button>}</div></section></div></>;
}
