"""Orders: admins see every order live (counter + online); customers see their own."""

from __future__ import annotations

import reflex as rx

from astra.backend.supabase import db, friendly_error, rpc
from astra.state.auth import AuthState, fmt_time
from astra.state.common import peso


class OrdersState(AuthState):
    orders: list[dict[str, str]] = []
    search: str = ""
    status_filter: str = "All orders"
    detail: dict[str, str] = {}
    detail_items: list[dict[str, str]] = []
    detail_open: bool = False
    void_open: bool = False
    void_error: str = ""
    form_key: int = 0

    @rx.event
    async def on_load(self):
        denied = await self._guard("staff", "orders")
        if denied:
            return denied
        await self._reload()

    @rx.event
    async def live_sync(self, _tick: str = ""):
        """Called every few seconds by the layout's ticker."""
        return await self._poll()

    async def _reload(self) -> bool | None:
        try:
            async with db(self._access_token) as client:
                res = await client.table("orders").select("*").order("id", desc=True).limit(300).execute()
        except Exception:  # noqa: BLE001
            return False
        self.orders = [{
            "id": str(o["id"]), "number": o["number"], "created": fmt_time(o["created_at"]),
            "cashier": o["cashier_name"], "customer": o["customer"], "method": o["payment_method"],
            "items": str(o["item_count"]), "total": peso(o["total"]), "status": o["status"],
            "subtotal": peso(o["subtotal"]), "discount": f"{peso(o['discount'])} ({float(o['discount_pct']):g}%)",
            "tax": peso(o["tax"]), "received": peso(o["amount_received"]), "change": peso(o["change_due"]),
            "void_reason": o.get("void_reason") or "", "voided_at": fmt_time(o.get("voided_at")),
            "channel": o.get("channel") or "pos", "notes": o.get("notes") or "",
            "completed_at": fmt_time(o.get("completed_at")),
        } for o in res.data]
        if self.detail_open and self.detail:
            fresh = next((o for o in self.orders if o["id"] == self.detail.get("id")), None)
            if fresh:
                self.detail = fresh

    @rx.var
    def filtered_orders(self) -> list[dict[str, str]]:
        q = self.search.strip().lower()
        want = {"Pending pickup": "pending", "Completed": "completed", "Cancelled": "voided"}.get(self.status_filter)
        return [o for o in self.orders
                if (not want or o["status"] == want)
                and (not q or q in f"{o['number']} {o['customer']} {o['cashier']} {o['method']}".lower())]

    @rx.var
    def pending_count(self) -> int:
        return sum(1 for o in self.orders if o["status"] == "pending")

    @rx.var
    def completed_total(self) -> str:
        return peso(sum(float(o["total"].replace("₱", "").replace(",", ""))
                        for o in self.orders if o["status"] == "completed"))

    @rx.event
    def set_search(self, value: str):
        self.search = value

    @rx.event
    def set_status_filter(self, value: str):
        self.status_filter = value

    @rx.event
    def set_detail_open(self, value: bool):
        self.detail_open = value

    @rx.event
    def set_void_open(self, value: bool):
        self.void_open = value

    @rx.event
    async def open_detail(self, order_id: str):
        self.detail = next((o for o in self.orders if o["id"] == order_id), {})
        if not self.detail:
            return
        try:
            token = await self._token()
            async with db(token) as client:
                res = await client.table("order_items").select("*").eq("order_id", int(order_id)).order("id").execute()
        except Exception as exc:  # noqa: BLE001
            return rx.toast.error(friendly_error(exc))
        self.detail_items = [{
            "sku": i["sku"], "name": i["name"], "qty": f"{i['quantity']} {i['unit']}",
            "price": peso(i["unit_price"]), "line_total": peso(i["line_total"]),
        } for i in res.data]
        self.detail_open = True

    @rx.event
    async def complete_order(self):
        """Admin: the customer picked up (and paid for) a pending online order."""
        try:
            token = await self._token()
            await rpc(token, "complete_order", {"p_order_id": int(self.detail["id"])})
        except Exception as exc:  # noqa: BLE001
            return rx.toast.error(friendly_error(exc))
        await self._reload()
        return rx.toast.success(f"Order {self.detail.get('number')} completed.")

    @rx.event
    def ask_void(self):
        if self.user_role != "admin" and self.detail.get("status") != "pending":
            return rx.toast.error("Only pending orders can be cancelled.")
        self.void_error = ""
        self.form_key += 1
        self.void_open = True

    @rx.event
    async def confirm_void(self, form: dict):
        reason = str(form.get("reason", "")).strip()
        if len(reason) < 3:
            self.void_error = "Give a reason (at least 3 characters)."
            return
        try:
            token = await self._token()
            await rpc(token, "void_order", {"p_order_id": int(self.detail["id"]), "p_reason": reason[:200]})
        except Exception as exc:  # noqa: BLE001
            self.void_error = friendly_error(exc)
            return
        self.void_open = False
        await self._reload()
        if self.user_role == "admin":
            return rx.toast.success(f"Order {self.detail.get('number')} voided and its stock restored.")
        return rx.toast.success(f"Order {self.detail.get('number')} cancelled.")
