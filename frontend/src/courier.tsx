import { api, Order, Status } from "./api";
import { money, period, State, StatusBadge, useOrders, useShop, ZONES } from "./ui";

export function Courier() {
  const { notify } = useShop();
  const orders = useOrders();
  const set = async (o: Order, status: Status) => {
    try { await api(`/orders/${o.id}/status`, "PATCH", { status }); orders.reload(); } catch (e) { notify((e as Error).message, "error"); }
  };
  if (!orders.data || orders.error) return <State error={orders.error} />;
  const byTime = [...orders.data].sort((a, b) => a.slot.starts_at.localeCompare(b.slot.starts_at));
  const open = byTime.filter(o => o.status === "assigned" || o.status === "out_for_delivery");
  const closed = byTime.filter(o => !open.includes(o)).reverse();
  return <><h1>My deliveries</h1>{!open.length && <State>No deliveries to make right now.</State>}
    <div className="list">{open.map(o => <section className="panel delivery" key={o.id}>
      <div><h2>#{o.id} · {period(o.slot)}</h2><p><b>{o.address}</b> ({ZONES[o.zone]})</p>
        <p>{o.customer.full_name} {o.customer.phone && <a href={`tel:${o.customer.phone}`}>{o.customer.phone}</a>}</p>
        <p className="meta">{o.items.map(i => `${i.quantity} × ${i.product_name}`).join(", ")}</p>
        {o.payment_status === "pending" && <p><b>Collect {money(o.total)} in cash</b></p>}</div>
      <div className="row"><StatusBadge status={o.status} />
        {o.status === "assigned" ? <button className="primary" onClick={() => set(o, "out_for_delivery")}>Start delivery</button>
          : <button className="primary" onClick={() => set(o, "delivered")}>Mark delivered</button>}</div></section>)}</div>
    {!!closed.length && <><h2>Finished</h2><div className="list">{closed.map(o => <div className="panel order" key={o.id}><b>#{o.id}</b><span>{o.address}<small>{period(o.slot)}</small></span><StatusBadge status={o.status} /></div>)}</div></>}</>;
}
