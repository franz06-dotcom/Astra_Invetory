"""Admin-only pages: dashboard, users & invitations, shop settings, audit trail."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import reflex as rx

from astra.backend.supabase import db, friendly_error
from astra.state.auth import MANILA, AuthState, fmt_time
from astra.state.common import STATUS_LABEL, peso, text, to_money

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class DashboardState(AuthState):
    metrics: dict[str, str] = {}
    alerts: list[dict[str, str]] = []
    recent: list[dict[str, str]] = []
    sales_chart: list[dict[str, float | str]] = []      # 30 days: day, counter, online
    top_products: list[dict[str, float | str]] = []     # name, units
    category_sales: list[dict[str, float | str]] = []   # name, value, fill

    @rx.event
    async def on_load(self):
        denied = await self._guard("admin", "dashboard")
        if denied:
            return denied
        await self._reload()

    @rx.event
    async def live_sync(self, _tick: str = ""):
        """Called every few seconds by the layout's ticker."""
        return await self._poll()

    async def _reload(self) -> bool | None:
        today = datetime.now(MANILA).date()
        since = datetime.combine(today - timedelta(days=29), datetime.min.time(), MANILA)
        since_utc = since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")   # no '+' in the URL
        try:
            async with db(self._access_token) as client:
                prod = await (client.table("products")
                              .select("id,sku,name,unit,price,stock,reorder_level,stock_status,category_id,categories(name)")
                              .eq("archived", False).execute())
                orders = await (client.table("orders")
                                .select("id,number,customer,channel,total,status,created_at")
                                .gte("created_at", since_utc).order("id", desc=True).execute())
                items = await (client.table("order_items")
                               .select("order_id,product_id,name,quantity,line_total,orders!inner(created_at,status)")
                               .gte("orders.created_at", since_utc).execute())
        except Exception:  # noqa: BLE001
            return False
        products = prod.data
        sold = [o for o in orders.data if o["status"] != "voided"]   # completed + pending pickup

        def day(o):
            return datetime.fromisoformat(o["created_at"].replace("Z", "+00:00")).astimezone(MANILA).date()

        today_orders = [o for o in sold if day(o) == today]
        week = [o for o in sold if day(o) > today - timedelta(days=7)]
        self.metrics = {
            "products": str(len(products)),
            "units": f"{sum(p['stock'] for p in products):,}",
            "alerts": str(sum(1 for p in products if p["stock_status"] in ("low", "out"))),
            "overstock": str(sum(1 for p in products if p["stock_status"] == "over")),
            "value": peso(sum(float(p["price"]) * p["stock"] for p in products)),
            "sales_today": peso(sum(float(o["total"]) for o in today_orders)),
            "orders_today": str(len(today_orders)),
            "sales_week": peso(sum(float(o["total"]) for o in week)),
            "sales_month": peso(sum(float(o["total"]) for o in sold)),
            "pending": str(sum(1 for o in orders.data if o["status"] == "pending")),
            "online_share": f"{round(100 * sum(1 for o in sold if o['channel'] == 'online') / len(sold))}%" if sold else "0%",
        }
        rank = {"out": 0, "low": 1, "over": 2}
        self.alerts = [{
            "sku": p["sku"], "name": p["name"], "stock": f"{p['stock']} {p['unit']}",
            "reorder": str(p["reorder_level"]), "status": p["stock_status"],
            "status_label": STATUS_LABEL[p["stock_status"]],
        } for p in sorted((p for p in products if p["stock_status"] != "ok"),
                          key=lambda p: (rank[p["stock_status"]], p["stock"]))][:8]
        self.recent = [{
            "number": o["number"], "customer": o["customer"], "channel": o["channel"], "total": peso(o["total"]),
            "status": o["status"], "created": fmt_time(o["created_at"]),
        } for o in orders.data[:8]]

        chart = []
        for i in range(29, -1, -1):
            d = today - timedelta(days=i)
            todays = [o for o in sold if day(o) == d]
            chart.append({
                "day": d.strftime("%b %d"),
                "counter": round(sum(float(o["total"]) for o in todays if o["channel"] == "pos"), 2),
                "online": round(sum(float(o["total"]) for o in todays if o["channel"] == "online"), 2),
            })
        self.sales_chart = chart

        live_items = [i for i in items.data if (i.get("orders") or {}).get("status") != "voided"]
        units: dict[str, int] = {}
        for i in live_items:
            units[i["name"]] = units.get(i["name"], 0) + int(i["quantity"])
        self.top_products = [{"name": n if len(n) <= 22 else n[:21] + "…", "units": u}
                             for n, u in sorted(units.items(), key=lambda kv: -kv[1])[:6]]

        category_of = {p["id"]: (p.get("categories") or {}).get("name", "Other") for p in products}
        by_cat: dict[str, float] = {}
        for i in live_items:
            c = category_of.get(i["product_id"], "Other")
            by_cat[c] = by_cat.get(c, 0.0) + float(i["line_total"])
        palette = ["#3e63dd", "#12a594", "#f5a524", "#e5484d", "#8e4ec6", "#0090ff", "#ad7f58"]
        self.category_sales = [{"name": c, "value": round(v, 2), "fill": palette[k % len(palette)]}
                               for k, (c, v) in enumerate(sorted(by_cat.items(), key=lambda kv: -kv[1]))]


class UsersState(AuthState):
    users: list[dict[str, str]] = []
    invitations: list[dict[str, str]] = []
    invite_open: bool = False
    edit_open: bool = False
    edit: dict[str, str] = {}
    error: str = ""
    form_key: int = 0

    @rx.event
    async def on_load(self):
        denied = await self._guard("admin", "users")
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
                users = await client.table("profiles").select("*").order("created_at").execute()
                inv = await client.table("invitations").select("*").is_("accepted_at", "null").order("created_at", desc=True).execute()
        except Exception:  # noqa: BLE001
            return False
        self.users = [{
            "id": u["id"], "name": u["full_name"], "email": u["email"],
            "role": "Admin" if u["role"] == "admin" else "Customer",
            "status": "Active" if u["active"] else "Inactive",
            "last": fmt_time(u.get("last_sign_in_at")), "me": "yes" if u["id"] == self.user_id else "",
        } for u in users.data]
        self.invitations = [{
            "email": i["email"], "name": i["full_name"], "role": "Admin",
            "created": fmt_time(i["created_at"]),
        } for i in inv.data]

    @rx.event
    def open_invite(self):
        self.error, self.form_key, self.invite_open = "", self.form_key + 1, True

    @rx.event
    def set_invite_open(self, value: bool):
        self.invite_open = value

    @rx.event
    def set_edit_open(self, value: bool):
        self.edit_open = value

    @rx.event
    async def save_invite(self, form: dict):
        try:
            email = text(form, "email", "Email").lower()
            if not EMAIL_RE.match(email):
                raise ValueError("Enter a valid email address.")
            if any(u["email"] == email for u in self.users):
                raise ValueError("That email already has an account.")
            row = {"email": email, "full_name": text(form, "name", "Full name", max_len=80),
                   "role": "admin", "invited_by": self.user_id}
            token = await self._token()
            async with db(token) as client:
                res = await client.table("invitations").upsert(row).execute()
            if not res.data:
                raise PermissionError("You are not allowed to invite users.")
        except ValueError as exc:
            self.error = str(exc)
            return
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
            return
        self.invite_open = False
        await self._reload()
        return rx.toast.success(f"{row['full_name']} is invited as an admin. They create an account with {email}.")

    @rx.event
    async def revoke_invite(self, email: str):
        try:
            token = await self._token()
            async with db(token) as client:
                await client.table("invitations").delete().eq("email", email).execute()
        except Exception as exc:  # noqa: BLE001
            return rx.toast.error(friendly_error(exc))
        await self._reload()
        return rx.toast.success(f"Invitation for {email} removed.")

    @rx.event
    def open_edit(self, user_id: str):
        user = next((u for u in self.users if u["id"] == user_id), None)
        if not user or user["me"]:
            return rx.toast.warning("You cannot change your own role or status.")
        self.edit, self.error = dict(user), ""
        self.form_key += 1
        self.edit_open = True

    @rx.event
    async def save_edit(self, form: dict):
        try:
            row = {"full_name": text(form, "name", "Full name", max_len=80),
                   "role": "admin" if form.get("role") == "Admin" else "customer",
                   "active": form.get("status") == "Active"}
            token = await self._token()
            async with db(token) as client:
                res = await client.table("profiles").update(row).eq("id", self.edit["id"]).execute()
            if not res.data:
                raise PermissionError("You are not allowed to change this account.")
        except ValueError as exc:
            self.error = str(exc)
            return
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
            return
        self.edit_open = False
        await self._reload()
        return rx.toast.success(f"Access for {row['full_name']} updated.")


class SettingsState(AuthState):
    shop: dict[str, str] = {}
    error: str = ""
    form_key: int = 0

    @rx.event
    async def on_load(self):
        denied = await self._guard("admin", "settings")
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
                res = await client.table("settings").select("*").eq("id", 1).execute()
        except Exception:  # noqa: BLE001
            return False
        if res.data:
            s = res.data[0]
            fresh = {"shop_name": s["shop_name"], "address": s["address"], "tax_rate": f"{float(s['tax_rate']):g}",
                     "max_discount": f"{float(s['max_discount']):g}", "alert_email": s.get("alert_email") or ""}
            if fresh != self.shop:
                self.shop = fresh
                self.form_key += 1

    @rx.event
    async def save(self, form: dict):
        try:
            alert = text(form, "alert_email", "Alert email", required=False).lower()
            if alert and not EMAIL_RE.match(alert):
                raise ValueError("Enter a valid alert email or leave it blank.")
            row = {"shop_name": text(form, "shop_name", "Shop name", max_len=100),
                   "address": text(form, "address", "Address", required=False, max_len=160),
                   "tax_rate": to_money(form.get("tax_rate") or 0, "Tax rate", 100),
                   "alert_email": alert or None, "updated_at": datetime.now(MANILA).isoformat()}
            token = await self._token()
            async with db(token) as client:
                res = await client.table("settings").update(row).eq("id", 1).execute()
            if not res.data:
                raise PermissionError("You are not allowed to change settings.")
        except ValueError as exc:
            self.error = str(exc)
            return
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
            return
        self.error = ""
        await self._reload()
        return rx.toast.success("Shop settings saved.")


class AuditState(AuthState):
    entries: list[dict[str, str]] = []
    movements: list[dict[str, str]] = []
    search: str = ""

    @rx.event
    async def on_load(self):
        denied = await self._guard("admin", "audit")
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
                log = await client.table("audit_log").select("*").order("id", desc=True).limit(300).execute()
                mov = await (client.table("stock_movements").select("*, products(sku,name,unit)")
                             .order("id", desc=True).limit(300).execute())
        except Exception:  # noqa: BLE001
            return False
        self.entries = [{"time": fmt_time(e["created_at"]), "actor": e["actor_name"], "action": e["action"],
                         "details": e["details"]} for e in log.data]
        kinds = {"initial": "Opening stock", "receive": "Received", "adjust": "Count adjustment",
                 "damage": "Damaged / lost", "sale": "Sale", "void": "Void (returned)"}
        self.movements = [{
            "time": fmt_time(m["created_at"]), "product": f"{(m.get('products') or {}).get('name', '?')}",
            "sku": (m.get("products") or {}).get("sku", ""), "kind": kinds.get(m["kind"], m["kind"]),
            "change": f"{m['quantity']:+d}", "after": str(m["stock_after"]), "reference": m["reference"],
            "actor": m["actor_name"], "direction": "in" if m["quantity"] > 0 else "out",
        } for m in mov.data]

    @rx.var
    def filtered_entries(self) -> list[dict[str, str]]:
        q = self.search.strip().lower()
        return [e for e in self.entries if not q or q in f"{e['actor']} {e['action']} {e['details']}".lower()]

    @rx.var
    def filtered_movements(self) -> list[dict[str, str]]:
        q = self.search.strip().lower()
        return [m for m in self.movements
                if not q or q in f"{m['product']} {m['sku']} {m['kind']} {m['reference']} {m['actor']}".lower()]

    @rx.event
    def set_search(self, value: str):
        self.search = value
