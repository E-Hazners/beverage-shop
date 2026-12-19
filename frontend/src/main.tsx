import { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { AddResult, api, CartItem, hasToken, Product, setToken, User, whenSessionExpires } from "./api";
import { go, Shop, ShopContext, usePath } from "./ui";
import { Cart, Catalogue, Favourites, ProductPage } from "./shop";
import { Login, OrderPage, Orders, Profile } from "./account";
import { Admin } from "./admin";
import { Courier } from "./courier";

const readGuestCart = (): CartItem[] => {
  try { return JSON.parse(localStorage.getItem("guest-cart") ?? "[]"); } catch { return []; }
};

function App() {
  const path = usePath();
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(!hasToken());
  const [cart, setCart] = useState<CartItem[]>(() => (hasToken() ? [] : readGuestCart()));
  const [favourites, setFavourites] = useState<Product[]>([]);
  const [toast, setToast] = useState<{ text: string; kind: string }>();

  const notify = useCallback((text: string, kind: "ok" | "error" = "ok") => setToast({ text, kind }), []);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(undefined), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  const reloadCart = async () => setCart(await api<CartItem[]>("/cart"));
  const saveGuestCart = (items: CartItem[]) => { setCart(items); localStorage.setItem("guest-cart", JSON.stringify(items)); };
  const loadAccount = async () => {
    const me = await api<User>("/me");
    if (me.role === "customer") {
      const guest = readGuestCart();
      if (guest.length) {
        const { skipped } = await api<AddResult>("/cart/merge", "POST", guest.map(({ product_id, quantity }) => ({ product_id, quantity })));
        if (skipped.length) notify(`Not enough stock for everything: ${skipped.join(", ")}`, "error");
      }
      const [items, liked] = await Promise.all([api<CartItem[]>("/cart"), api<Product[]>("/favourites")]);
      setCart(items); setFavourites(liked);
    } else setCart([]);
    localStorage.removeItem("guest-cart");
    setUser(me);
  };
  const signOut = () => { setToken(""); setUser(null); setCart([]); setFavourites([]); go("/"); };

  useEffect(() => {
    whenSessionExpires(() => { setUser(null); setCart([]); setFavourites([]); notify("Your session has expired, please log in again", "error"); go("/login"); });
    if (hasToken()) loadAccount().catch(e => notify(e.message, "error")).finally(() => setReady(true));
  }, []);

  const guarded = (action: () => Promise<void>) => action().catch(e => notify(e.message, "error"));
  const setQuantity = (product: Product, quantity: number) => guarded(async () => {
    if (user) {
      await (quantity > 0 ? api(`/cart/${product.id}`, "PUT", { quantity }) : api(`/cart/${product.id}`, "DELETE"));
      return reloadCart();
    }
    if (quantity > product.stock) throw new Error(`Not enough stock: only ${product.stock} of ${product.name} left`);
    const line = { product_id: product.id, quantity, product };
    const known = cart.some(i => i.product_id === product.id);
    const items = known ? cart.map(i => (i.product_id === product.id ? line : i)) : [...cart, line];
    saveGuestCart(items.filter(i => i.quantity > 0));
  });
  const shop: Shop = {
    user, setUser, cart, setQuantity, reloadCart, favourites, signOut, notify,
    addToCart: (product, quantity = 1) => guarded(async () => {
      const total = (cart.find(i => i.product_id === product.id)?.quantity ?? 0) + quantity;
      if (total > product.stock) throw new Error(`Not enough stock: only ${product.stock} of ${product.name} left`);
      await setQuantity(product, total);
      notify(`${product.name} added to cart`);
    }),
    toggleFavourite: product => guarded(async () => {
      if (!user) { go("/login"); return; }
      const liked = favourites.some(f => f.id === product.id);
      await api(`/favourites/${product.id}`, liked ? "DELETE" : "PUT");
      setFavourites(liked ? favourites.filter(f => f.id !== product.id) : [...favourites, product]);
    }),
    signIn: async token => { setToken(token); await loadAccount(); },
  };

  if (!ready) return null;
  const [, page, id] = path.split("/");
  const count = cart.reduce((sum, i) => sum + i.quantity, 0);
  const isStaff = user && user.role !== "customer";
  const link = (to: string, text: string) => <a href={`#${to}`} aria-current={path === to ? "page" : undefined}>{text}</a>;

  const content = () => {
    if (page === "login" && !user) return <Login />;
    if (page === "profile") return user ? <Profile /> : <Login />;
    if (user?.role === "admin") return <Admin tab={page || "dashboard"} />;
    if (user?.role === "courier") return <Courier />;
    if (page === "product") return <ProductPage key={id} id={Number(id)} />;
    if (page === "cart") return <Cart />;
    if (page === "favourites") return user ? <Favourites /> : <Login />;
    if (page === "orders") return !user ? <Login /> : id ? <OrderPage id={Number(id)} /> : <Orders />;
    return <Catalogue />;
  };

  return <ShopContext.Provider value={shop}>
    <header><div className="bar">
      <a className="logo" href="#/">All<b>Cash</b></a>
      <nav aria-label="Main">
        {!isStaff && <>{link("/", "Shop")}{user && <>{link("/favourites", "Favourites")}{link("/orders", "Orders")}</>}</>}
        {user ? <>{link("/profile", "Profile")}<button className="link" onClick={signOut}>Log out</button></> : link("/login", "Log in")}
        {!isStaff && <a className="cart-link" href="#/cart" aria-label={`Cart, ${count} items`}>Cart <b>{count}</b></a>}
      </nav></div></header>
    <main>{content()}</main>
    <footer>AllCash is a student project. Payments are simulated and nothing is really sold. Alcohol is for customers aged 18 or over.</footer>
    <div aria-live="polite">{toast && <div className={`toast ${toast.kind}`}>{toast.text}</div>}</div>
  </ShopContext.Provider>;
}

createRoot(document.getElementById("root")!).render(<App />);
