"""Customer shop: browse products with pictures, cart, place an order.

The catalogue comes from the `shop_products` view (no cost or supplier data).
The cart lives in this per-tab state; `place_order` in the database prices the
cart again, checks stock with row locks and deducts it at once, so the admin's
inventory and dashboard update within seconds.
"""

from __future__ import annotations

import reflex as rx

from astra.backend.supabase import db, friendly_error, rpc
from astra.state.auth import AuthState
from astra.state.common import STATUS_LABEL, peso

ALL = "All"
SORTS = ["Name", "Price: low to high", "Price: high to low"]
# Shown to the customer -> stored payment method.
PAY_OPTIONS = {"Cash on pickup": "Cash", "GCash": "GCash", "Maya": "Maya", "Card on pickup": "Card"}


class ShopState(AuthState):
    catalog: list[dict[str, str]] = []
    categories: list[str] = []
    category: str = ALL
    search: str = ""
    sort: str = "Name"
    shop_name: str = "Astra Hardware"
    shop_address: str = ""
    tax_rate: float = 0.0

    cart: list[dict[str, str]] = []          # id, name, unit, price, qty, stock, image_url
    cart_open: bool = False
    checkout_open: bool = False
    payment: str = "Cash on pickup"
    notes: str = ""
    busy: bool = False

    detail: dict[str, str] = {}
    detail_open: bool = False

    placed: dict[str, str] = {}
    placed_items: list[dict[str, str]] = []
    placed_open: bool = False
    load_error: str = ""         # shown on the page when the catalogue cannot be read

    # ---------------------------------------------------------------- loading
    @rx.event
    async def on_load(self):
        denied = await self._guard("customer", "shop")
        if denied:
            return denied
        self.placed_open = False
        await self._reload()

    @rx.event
    async def live_sync(self, _tick: str = ""):
        """Called every few seconds by the layout's ticker."""
        return await self._poll()

    async def _reload(self) -> bool | None:
        try:
            async with db(self._access_token) as client:
                prod = await client.table("shop_products").select("*").order("name").execute()
            info = await rpc(self._access_token, "shop_info") or {}
        except Exception as exc:  # noqa: BLE001
            self.load_error = friendly_error(exc)
            print(f"[shop] could not load the catalogue: {exc!r}", flush=True)
            return False
        self.load_error = ""
        self.catalog = [{
            "id": str(p["id"]), "sku": p["sku"], "name": p["name"], "description": p.get("description") or "",
            "unit": p["unit"], "price": f"{float(p['price']):.2f}", "price_display": peso(p["price"]),
            "stock": str(p["stock"]), "status": p["stock_status"], "status_label": STATUS_LABEL.get(p["stock_status"], ""),
            "image_url": p.get("image_url") or "", "category": p.get("category") or "",
        } for p in prod.data]
        self.categories = sorted({p["category"] for p in self.catalog if p["category"]})
        self.shop_name = info.get("shop_name") or "Astra Hardware"
        self.shop_address = info.get("address") or ""
        self.tax_rate = float(info.get("tax_rate") or 0)
        # Keep the cart in step with live stock and prices (other customers order too).
        live = {p["id"]: p for p in self.catalog}
        fresh = []
        for line in self.cart:
            p = live.get(line["id"])
            if not p or int(p["stock"]) < 1:
                continue
            qty = min(int(line["qty"]), int(p["stock"]))
            fresh.append({**line, "qty": str(qty), "stock": p["stock"], "price": p["price"]})
        self.cart = fresh

    # ---------------------------------------------------------------- browsing
    @rx.var
    def visible_products(self) -> list[dict[str, str]]:
        q = self.search.strip().lower()
        rows = [p for p in self.catalog
                if (self.category == ALL or p["category"] == self.category)
                and (not q or q in f"{p['name']} {p['description']} {p['category']}".lower())]
        if self.sort == "Price: low to high":
            rows.sort(key=lambda p: float(p["price"]))
        elif self.sort == "Price: high to low":
            rows.sort(key=lambda p: -float(p["price"]))
        return rows

    @rx.var
    def category_tabs(self) -> list[str]:
        return [ALL, *self.categories]

    @rx.event
    def set_search(self, value: str):
        self.search = value

    @rx.event
    def set_category(self, value: str):
        self.category = value

    @rx.event
    def set_sort(self, value: str):
        self.sort = value

    @rx.event
    def open_detail(self, product_id: str):
        p = next((x for x in self.catalog if x["id"] == product_id), None)
        if p:
            self.detail, self.detail_open = p, True

    @rx.event
    def set_detail_open(self, value: bool):
        self.detail_open = value

    # ---------------------------------------------------------------- cart
    @rx.event
    def add_to_cart(self, product_id: str):
        self._touch()
        p = next((x for x in self.catalog if x["id"] == product_id), None)
        if not p:
            return
        stock = int(p["stock"])
        for line in self.cart:
            if line["id"] == product_id:
                if int(line["qty"]) >= stock:
                    return rx.toast.warning(f"Only {stock} {p['unit']} of {p['name']} available.")
                line["qty"] = str(int(line["qty"]) + 1)
                self.cart = list(self.cart)
                return rx.toast.success(f"{p['name']} × {line['qty']} in your cart.", duration=1500)
        if stock < 1:
            return rx.toast.warning(f"{p['name']} is out of stock.")
        self.cart = self.cart + [{"id": p["id"], "name": p["name"], "unit": p["unit"], "price": p["price"],
                                  "qty": "1", "stock": p["stock"], "image_url": p["image_url"]}]
        return rx.toast.success(f"{p['name']} added to your cart.", duration=1500)

    @rx.event
    def change_qty(self, product_id: str, delta: int):
        self._touch()
        for line in self.cart:
            if line["id"] == product_id:
                qty = int(line["qty"]) + delta
                if qty > int(line["stock"]):
                    return rx.toast.warning(f"Only {line['stock']} {line['unit']} available.")
                if qty < 1:
                    self.cart = [x for x in self.cart if x["id"] != product_id]
                    return
                line["qty"] = str(qty)
        self.cart = list(self.cart)

    @rx.event
    def remove_line(self, product_id: str):
        self.cart = [x for x in self.cart if x["id"] != product_id]

    @rx.event
    def clear_cart(self):
        self.cart = []

    @rx.event
    def set_cart_open(self, value: bool):
        self.cart_open = value

    @rx.var
    def cart_lines(self) -> list[dict[str, str]]:
        return [{**line, "line_total": peso(float(line["price"]) * int(line["qty"])),
                 "price_display": peso(line["price"])} for line in self.cart]

    @rx.var
    def cart_count(self) -> int:
        return sum(int(x["qty"]) for x in self.cart)

    @rx.var
    def subtotal(self) -> float:
        return round(sum(round(float(x["price"]) * int(x["qty"]), 2) for x in self.cart), 2)

    @rx.var
    def tax_amount(self) -> float:
        return round(self.subtotal * self.tax_rate / 100, 2)

    @rx.var
    def subtotal_display(self) -> str:
        return peso(self.subtotal)

    @rx.var
    def tax_display(self) -> str:
        return peso(self.tax_amount)

    @rx.var
    def total_display(self) -> str:
        return peso(self.subtotal + self.tax_amount)

    # ---------------------------------------------------------------- checkout
    @rx.event
    def start_checkout(self):
        if not self.cart:
            return rx.toast.warning("Your cart is empty.")
        self.cart_open, self.checkout_open = False, True

    @rx.event
    def set_checkout_open(self, value: bool):
        self.checkout_open = value

    @rx.event
    def set_payment(self, value: str):
        self.payment = value

    @rx.event
    def set_notes(self, value: str):
        self.notes = value[:200]

    @rx.event
    def set_placed_open(self, value: bool):
        self.placed_open = value

    @rx.event
    async def place_order(self):
        if not self.cart:
            yield rx.toast.warning("Your cart is empty.")
            return
        self.busy = True
        yield
        try:
            token = await self._token()
            result = await rpc(token, "place_order", {
                "p_items": [{"product_id": int(x["id"]), "quantity": int(x["qty"])} for x in self.cart],
                "p_payment_method": PAY_OPTIONS.get(self.payment, "Cash"),
                "p_notes": self.notes.strip()[:200],
            })
        except Exception as exc:  # noqa: BLE001
            self.busy = False
            await self._reload()
            yield rx.toast.error(friendly_error(exc))
            return
        self.placed = {"number": result["number"], "total": peso(result["total"]), "payment": self.payment,
                       "shop": self.shop_name, "address": self.shop_address}
        self.placed_items = self.cart_lines
        self.cart, self.notes = [], ""
        self.busy, self.checkout_open, self.placed_open = False, False, True
        await self._reload()
        yield rx.toast.success(f"Order {result['number']} placed · {peso(result['total'])}")
