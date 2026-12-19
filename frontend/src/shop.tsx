/* Pages every visitor can use: catalogue, product details, favourites, cart and checkout. */
import { useState } from "react";
import { api, Category, DeliveryOptions, Order, Product, Review, Slot, Zone } from "./api";
import { day, Field, Form, go, hours, money, Picture, Quantity, Stars, State, useLoad, useShop, volume, ZONES } from "./ui";

function Heart({ product }: { product: Product }) {
  const { favourites, toggleFavourite } = useShop();
  const liked = favourites.some(f => f.id === product.id);
  return <button className="heart" aria-pressed={liked} aria-label={`${liked ? "Remove" : "Add"} ${product.name} ${liked ? "from" : "to"} favourites`}
    onClick={() => toggleFavourite(product)}>{liked ? "♥" : "♡"}</button>;
}

function Card({ product }: { product: Product }) {
  const { addToCart } = useShop();
  return <article className="card"><Heart product={product} />
    <a href={`#/product/${product.id}`}><Picture product={product} /><h3>{product.name}</h3></a>
    <p className="meta">{volume(product.volume_ml)}{product.is_alcoholic && <> · {product.abv}% <span className="adult">18+</span></>}
      {product.rating !== null && <> · <span className="stars">★</span> {product.rating}</>}</p>
    <div className="buy"><b>{money(product.price)}</b>
      <button className="primary" disabled={product.stock < 1} onClick={() => addToCart(product)} aria-label={`Add ${product.name} to cart`}>
        {product.stock < 1 ? "Sold out" : "Add"}</button></div></article>;
}

export function Catalogue() {
  const [q, setQ] = useState(""); const [category, setCategory] = useState(""); const [sort, setSort] = useState("name");
  const categories = useLoad(() => api<Category[]>("/categories"), []);
  const products = useLoad(() => api<Product[]>(`/products?${new URLSearchParams({ q, sort, ...(category && { category_id: category }) })}`), [q, category, sort]);
  return <>
    <section className="hero"><h1>Your drinks, delivered across Riga</h1>
      <p>Choose a two-hour slot in the next seven days. Delivery is free from €50.</p></section>
    <div className="filters">
      <input type="search" placeholder="Search drinks" aria-label="Search drinks" value={q} onChange={e => setQ(e.target.value)} />
      <select aria-label="Sort by" value={sort} onChange={e => setSort(e.target.value)}>
        <option value="name">Name A–Z</option><option value="price">Price: low to high</option><option value="-price">Price: high to low</option></select></div>
    <div className="chips" role="group" aria-label="Category">
      {[{ id: 0, name: "All" }, ...(categories.data ?? [])].map(c => {
        const value = c.id ? String(c.id) : "";
        return <button key={c.id} aria-pressed={category === value} onClick={() => setCategory(value)}>{c.name}</button>;
      })}</div>
    {!products.data || products.error ? <State error={products.error} />
      : products.data.length ? <div className="grid">{products.data.map(p => <Card key={p.id} product={p} />)}</div>
        : <State>No drinks match your search.</State>}
  </>;
}

export function Favourites() {
  const { favourites } = useShop();
  return <><h1>Favourites</h1>{favourites.length ? <div className="grid">{favourites.map(p => <Card key={p.id} product={p} />)}</div>
    : <State>Nothing here yet. Tap the heart on a product to save it.</State>}</>;
}

export function ProductPage({ id }: { id: number }) {
  const { addToCart, user, notify } = useShop();
  const product = useLoad(() => api<Product>(`/products/${id}`), [id]);
  const reviews = useLoad(() => api<Review[]>(`/products/${id}/reviews`), [id]);
  const received = useLoad(async () => user ? (await api<Order[]>("/orders")).some(o => o.status === "delivered" && o.items.some(i => i.product_id === id)) : false, [id, user?.id]);
  const [quantity, setQuantity] = useState(1);
  const p = product.data;
  if (!p) return <State error={product.error} />;
  return <><a className="back" href="#/">← All drinks</a>
    <section className="product"><div className="stage"><Heart product={p} /><Picture product={p} /></div>
      <div><h1>{p.name}</h1>
        <p>{p.rating !== null ? <><Stars value={p.rating} /> {p.rating} ({p.review_count})</> : <span className="meta">No reviews yet</span>}</p>
        <p>{p.description}</p>
        <dl><dt>Category</dt><dd>{p.category.name}</dd><dt>Volume</dt><dd>{volume(p.volume_ml)}</dd>
          <dt>Price per litre</dt><dd>{money(p.price / p.volume_ml * 1000)}</dd>
          {p.is_alcoholic && <><dt>Alcohol</dt><dd>{p.abv}% <span className="adult">18+</span></dd></>}
          <dt>In stock</dt><dd>{p.stock}</dd></dl>
        <p className="price">{money(p.price)}</p>
        {p.stock > 0 ? <div className="row"><Quantity label={p.name} value={quantity} max={p.stock} onChange={setQuantity} />
          <button className="primary" onClick={() => addToCart(p, quantity)}>Add to cart</button></div> : <p className="error">Sold out</p>}
      </div></section>
    <section className="panel"><h2>Reviews</h2>
      {received.data && <ReviewForm key={reviews.data?.length} id={id} mine={reviews.data?.find(r => r.user_id === user?.id)}
        onSaved={() => { notify("Thank you, your review is saved"); product.reload(); reviews.reload(); }} />}
      {!received.data && <p className="meta">You can write a review after the product has been delivered to you.</p>}
      {reviews.data?.map(r => <article key={r.id} className="review"><Stars value={r.rating} /> <b>{r.author}</b> <span className="meta">{day(r.created_at)}</span>
        {r.comment && <p>{r.comment}</p>}</article>)}</section></>;
}

function ReviewForm({ id, mine, onSaved }: { id: number; mine?: Review; onSaved: () => void }) {
  const [rating, setRating] = useState(mine?.rating ?? 5); const [comment, setComment] = useState(mine?.comment ?? "");
  return <Form submit={mine ? "Update my review" : "Save review"} onSubmit={async () => { await api(`/products/${id}/reviews`, "PUT", { rating, comment }); onSaved(); }}>
    <Field label="Rating"><select value={rating} onChange={e => setRating(Number(e.target.value))}>
      {[5, 4, 3, 2, 1].map(n => <option key={n} value={n}>{"★".repeat(n)} {n}</option>)}</select></Field>
    <Field label="Comment (optional)"><textarea rows={2} maxLength={500} value={comment} onChange={e => setComment(e.target.value)} /></Field></Form>;
}

export function Cart() {
  const { cart, setQuantity, user } = useShop();
  const options = useLoad(() => api<DeliveryOptions>("/delivery-options"), []);
  const subtotal = cart.reduce((sum, i) => sum + i.product.price * i.quantity, 0);
  if (!cart.length) return <><h1>Cart</h1><State>Your cart is empty. <a href="#/">Choose some drinks</a></State></>;
  return <><h1>Cart</h1><div className="columns"><section className="panel">
    {cart.map(({ product, quantity }) => <div className="line" key={product.id}>
      <Picture product={product} /><div><a href={`#/product/${product.id}`}>{product.name}</a><span className="meta">{money(product.price)} each</span></div>
      <Quantity label={product.name} value={quantity} max={product.stock} onChange={n => setQuantity(product, n)} />
      <b>{money(product.price * quantity)}</b>
      <button className="link" aria-label={`Remove ${product.name}`} onClick={() => setQuantity(product, 0)}>Remove</button></div>)}
    <p className="total"><span>Subtotal</span><b>{money(subtotal)}</b></p></section>
    {!options.data ? <State error={options.error} /> : user ? <Checkout subtotal={subtotal} options={options.data} />
      : <section className="panel"><h2>Checkout</h2><p>Log in or create an account to choose a delivery time and place the order. Your cart is kept.</p>
        <button className="primary" onClick={() => go("/login")}>Log in to check out</button></section>}</div></>;
}

/** The same rules as on the server; here they only prevent choosing a slot that would be refused. */
function alcoholAllowed(slot: Slot) {
  if (new Date(slot.starts_at).getTime() < Date.now() + 6 * 3600_000) return false;
  const close = new Date(slot.starts_at).getDay() === 0 ? "18:00" : "20:00";
  return slot.starts_at.slice(11, 16) >= "10:00" && slot.ends_at.slice(11, 16) <= close && slot.starts_at.slice(0, 10) === slot.ends_at.slice(0, 10);
}

function Checkout({ subtotal, options }: { subtotal: number; options: DeliveryOptions }) {
  const { user, cart, reloadCart, notify } = useShop();
  const slots = useLoad(() => api<Slot[]>("/slots"), []);
  const [zone, setZone] = useState<Zone>("riga"); const [address, setAddress] = useState(user!.address);
  const [date, setDate] = useState(""); const [slot, setSlot] = useState<number>(); const [payment, setPayment] = useState("card");
  const fee = subtotal >= options.free_from ? 0 : options.fees[zone];
  const alcohol = cart.some(i => i.product.is_alcoholic);
  const days = [...new Set(slots.data?.map(s => s.starts_at.slice(0, 10)))];
  const chosenDay = date || days[0];
  const submit = async () => {
    if (!slot) throw new Error("Choose a delivery time");
    const order = await api<Order>("/orders", "POST", {
      slot_id: slot, address, zone, payment_method: payment === "cash" ? "cash" : "card", simulate_decline: payment === "declined",
    });
    await reloadCart(); notify(`Order #${order.id} is placed`); go(`/orders/${order.id}`);
  };
  return <section className="panel"><h2>Checkout</h2><Form submit={`Place order · ${money(subtotal + fee)}`} onSubmit={submit}>
    <Field label="Delivery zone"><select value={zone} onChange={e => setZone(e.target.value as Zone)}>
      {(Object.keys(ZONES) as Zone[]).map(z => <option key={z} value={z}>{ZONES[z]} ({money(options.fees[z])})</option>)}</select></Field>
    <Field label="Delivery address"><input required minLength={5} maxLength={200} autoComplete="street-address" placeholder="Street, house, flat, city" value={address} onChange={e => setAddress(e.target.value)} /></Field>
    {slots.error && <State error={slots.error} />}
    <Field label="Delivery day"><select value={chosenDay} onChange={e => { setDate(e.target.value); setSlot(undefined); }}>
      {days.map(d => <option key={d} value={d}>{day(d)}</option>)}</select></Field>
    <fieldset><legend>Delivery time</legend><div className="chips">
      {slots.data?.filter(s => s.starts_at.startsWith(chosenDay)).map(s => {
        const blocked = alcohol && !alcoholAllowed(s);
        return <button type="button" key={s.id} aria-pressed={slot === s.id} disabled={s.free < 1 || blocked}
          title={s.free < 1 ? "Fully booked" : blocked ? "Alcohol cannot be delivered at this time" : `${s.free} places left`} onClick={() => setSlot(s.id)}>{hours(s)}</button>;
      })}</div>
      {alcohol && <small>Your cart contains alcohol: delivery 10:00–20:00, on Sundays until 18:00, at least 6 hours after ordering, for customers aged 18 or over.</small>}</fieldset>
    <fieldset><legend>Payment (simulated)</legend>
      {[["card", "Test card, payment approved"], ["declined", "Test card, payment declined"], ["cash", "Cash to the courier"]].map(([value, text]) =>
        <label className="option" key={value}><input type="radio" name="payment" checked={payment === value} onChange={() => setPayment(value)} /> {text}</label>)}</fieldset>
    <p className="total"><span>Delivery</span><b>{fee ? money(fee) : "Free"}</b></p></Form></section>;
}
