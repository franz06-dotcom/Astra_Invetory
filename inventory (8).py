"""Admin inventory: products CRUD, stock adjustments, categories and suppliers."""

from __future__ import annotations

import re

import reflex as rx

from astra.backend.supabase import MAX_IMAGE_BYTES, db, friendly_error, rpc, upload_product_image
from astra.state.auth import AuthState
from astra.state.common import STATUS_LABEL, peso, text, to_int, to_money

SKU_RE = re.compile(r"^[A-Za-z0-9-]{2,40}$")
NO_SUPPLIER = "No supplier"


class InventoryState(AuthState):
    products: list[dict[str, str]] = []
    categories: list[dict[str, str]] = []
    suppliers: list[dict[str, str]] = []

    search: str = ""
    category_filter: str = "All categories"
    status_filter: str = "All stock levels"
    show_archived: bool = False

    # product dialog
    product_open: bool = False
    editing_id: str = ""
    form_key: int = 0
    f: dict[str, str] = {}
    product_error: str = ""
    form_image: str = ""         # picture URL shown in the dialog (uploaded right away, saved with the product)
    uploading: bool = False

    # delete dialog
    delete_open: bool = False
    delete_id: str = ""
    delete_name: str = ""

    # adjust stock dialog
    adjust_open: bool = False
    adjust_id: str = ""
    adjust_name: str = ""
    adjust_stock_now: str = ""
    adjust_error: str = ""

    # category / supplier dialogs
    category_open: bool = False
    category_id: str = ""
    category_name: str = ""
    supplier_open: bool = False
    supplier_id: str = ""
    sup: dict[str, str] = {}
    side_error: str = ""

    # ---------------------------------------------------------------- loading
    @rx.event
    async def on_load(self):
        denied = await self._guard("admin", "inventory")
        if denied:
            return denied
        await self._reload()

    @rx.event
    async def on_load_catalog(self):
        denied = await self._guard("admin", "catalog")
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
                prod = await (client.table("products")
                              .select("*, categories(name), suppliers(name)").order("name").execute())
                cats = await client.table("categories").select("*").order("name").execute()
                sups = await client.table("suppliers").select("*").order("name").execute()
        except Exception:  # noqa: BLE001
            return False
        counts: dict[int, int] = {}
        for p in prod.data:
            counts[p["category_id"]] = counts.get(p["category_id"], 0) + 1
        self.products = [{
            "id": str(p["id"]), "sku": p["sku"], "name": p["name"],
            "category": (p.get("categories") or {}).get("name", "—"),
            "supplier": (p.get("suppliers") or {}).get("name", NO_SUPPLIER),
            "unit": p["unit"], "price": f"{float(p['price']):.2f}", "cost": f"{float(p['cost']):.2f}",
            "price_display": peso(p["price"]), "stock": str(p["stock"]),
            "reorder_level": str(p["reorder_level"]), "max_stock": str(p["max_stock"]),
            "status": p["stock_status"], "status_label": STATUS_LABEL.get(p["stock_status"], ""),
            "archived": "yes" if p["archived"] else "",
            "value_display": peso(float(p["price"]) * p["stock"]),
            "image_url": p.get("image_url") or "", "description": p.get("description") or "",
        } for p in prod.data]
        self.categories = [{"id": str(c["id"]), "name": c["name"], "count": str(counts.get(c["id"], 0))}
                           for c in cats.data]
        self.suppliers = [{
            "id": str(s["id"]), "name": s["name"], "email": s["email"], "phone": s["phone"],
            "address": s["address"], "active": "Active" if s["active"] else "Inactive",
        } for s in sups.data]

    # ---------------------------------------------------------------- filters
    @rx.var
    def filtered_products(self) -> list[dict[str, str]]:
        query = self.search.strip().lower()
        status = {"Low stock": "low", "Out of stock": "out", "Overstock": "over", "In stock": "ok"}.get(self.status_filter)
        rows = []
        for p in self.products:
            if bool(p["archived"]) != self.show_archived:
                continue
            if self.category_filter != "All categories" and p["category"] != self.category_filter:
                continue
            if status and p["status"] != status:
                continue
            if query and query not in f"{p['name']} {p['sku']} {p['category']}".lower():
                continue
            rows.append(p)
        return rows

    @rx.var
    def category_names(self) -> list[str]:
        return [c["name"] for c in self.categories]

    @rx.var
    def category_options(self) -> list[str]:
        return ["All categories"] + [c["name"] for c in self.categories]

    @rx.var
    def supplier_options(self) -> list[str]:
        return [NO_SUPPLIER] + [s["name"] for s in self.suppliers if s["active"] == "Active"]

    @rx.var
    def alert_count(self) -> int:
        return sum(1 for p in self.products if not p["archived"] and p["status"] in ("low", "out", "over"))

    @rx.event
    def set_search(self, value: str):
        self.search = value

    @rx.event
    def set_category_filter(self, value: str):
        self.category_filter = value

    @rx.event
    def set_status_filter(self, value: str):
        self.status_filter = value

    @rx.event
    def set_show_archived(self, value: bool):
        self.show_archived = value

    # ---------------------------------------------------------------- product CRUD
    @rx.event
    def open_new_product(self):
        if not self.categories:
            return rx.toast.warning("Add a category first (Categories & suppliers page).")
        self.editing_id, self.product_error = "", ""
        self.f = {"sku": "", "name": "", "category": self.categories[0]["name"], "supplier": NO_SUPPLIER,
                  "unit": "piece", "price": "", "cost": "0", "stock": "0", "reorder_level": "5", "max_stock": "0",
                  "description": ""}
        self.form_image = ""
        self.form_key += 1
        self.product_open = True

    @rx.event
    def open_edit_product(self, product_id: str):
        p = next((x for x in self.products if x["id"] == product_id), None)
        if not p:
            return
        self.editing_id, self.product_error = product_id, ""
        self.f = {k: p[k] for k in ("sku", "name", "category", "supplier", "unit", "price", "cost",
                                     "stock", "reorder_level", "max_stock", "description")}
        self.form_image = p["image_url"]
        self.form_key += 1
        self.product_open = True

    @rx.event
    def set_product_open(self, value: bool):
        self.product_open = value

    @rx.event
    async def upload_image(self, files: list[rx.UploadFile]):
        """Picture chosen in the product dialog: upload it to Supabase Storage now."""
        if not files:
            return
        self.uploading, self.product_error = True, ""
        yield
        try:
            data = await files[0].read()
            if len(data) > MAX_IMAGE_BYTES:
                raise ValueError("The picture is larger than 5 MB.")
            token = await self._token()
            self.form_image = await upload_product_image(token, data, self.f.get("sku") or "product")
            yield rx.toast.success("Picture uploaded. Save the product to keep it.")
        except Exception as exc:  # noqa: BLE001
            self.product_error = friendly_error(exc)
        finally:
            self.uploading = False

    @rx.event
    def remove_image(self):
        self.form_image = ""

    @rx.event
    async def save_product(self, form: dict):
        try:
            sku = text(form, "sku", "SKU", max_len=40).upper()
            if not SKU_RE.match(sku):
                raise ValueError("SKU may use letters, numbers and dashes (2–40 characters).")
            category = next((c for c in self.categories if c["name"] == form.get("category")), None)
            if not category:
                raise ValueError("Choose a category.")
            supplier = next((s for s in self.suppliers if s["name"] == form.get("supplier")), None)
            row = {
                "sku": sku,
                "name": text(form, "name", "Product name", max_len=100),
                "category_id": int(category["id"]),
                "supplier_id": int(supplier["id"]) if supplier else None,
                "unit": text(form, "unit", "Unit", max_len=30),
                "price": to_money(form.get("price"), "Selling price"),
                "cost": to_money(form.get("cost") or 0, "Cost"),
                "reorder_level": to_int(form.get("reorder_level"), "Reorder level"),
                "max_stock": to_int(form.get("max_stock") or 0, "Maximum stock"),
                "description": text(form, "description", "Description", required=False, max_len=500),
                "image_url": self.form_image,
            }
            if row["max_stock"] and row["max_stock"] <= row["reorder_level"]:
                raise ValueError("Maximum stock must be above the reorder level (or 0 for no limit).")
            new_stock = to_int(form.get("stock") or 0, "Stock on hand")
            if not self.editing_id:
                row["stock"] = new_stock
        except ValueError as exc:
            self.product_error = str(exc)
            return
        old_stock = int(self.f.get("stock") or 0)
        try:
            token = await self._token()
            async with db(token) as client:
                if self.editing_id:
                    res = await client.table("products").update(row).eq("id", int(self.editing_id)).execute()
                else:
                    res = await client.table("products").insert(row).execute()
            if not res.data:
                raise PermissionError("You are not allowed to change products.")
            # Stock edited in the form: recorded as a stock count (movement + audit entry),
            # the only way the database lets stock change outside a sale.
            if self.editing_id and new_stock != old_stock:
                await rpc(token, "adjust_stock", {"p_product_id": int(self.editing_id), "p_kind": "count",
                                                  "p_quantity": new_stock, "p_reference": "Edited in product form"})
        except Exception as exc:  # noqa: BLE001
            self.product_error = friendly_error(exc)
            await self._reload()
            return
        self.product_open = False
        await self._reload()
        note = f" Stock {old_stock} → {new_stock}." if self.editing_id and new_stock != old_stock else ""
        return rx.toast.success(f"{row['name']} {'updated' if self.editing_id else 'added'}.{note}")

    @rx.event
    async def quick_stock(self, product_id: str, delta: int):
        """Change stock by one using the database's current quantity."""
        p = next((x for x in self.products if x["id"] == product_id), None)
        if not p:
            return
        try:
            token = await self._token()
            result = await rpc(token, "quick_adjust_stock", {
                "p_product_id": int(product_id), "p_delta": delta,
            })
        except Exception as exc:  # noqa: BLE001
            return rx.toast.error(friendly_error(exc))
        await self._reload()
        return rx.toast.success(f"{p['name']}: stock is now {result['stock']}.", duration=1500)

    @rx.event
    async def toggle_archive(self, product_id: str):
        p = next((x for x in self.products if x["id"] == product_id), None)
        if not p:
            return
        archive = not p["archived"]
        try:
            token = await self._token()
            async with db(token) as client:
                res = await client.table("products").update({"archived": archive}).eq("id", int(product_id)).execute()
            if not res.data:
                raise PermissionError("You are not allowed to change products.")
        except Exception as exc:  # noqa: BLE001
            return rx.toast.error(friendly_error(exc))
        await self._reload()
        return rx.toast.success(f"{p['name']} {'archived' if archive else 'restored'}.")

    @rx.event
    def ask_delete(self, product_id: str):
        p = next((x for x in self.products if x["id"] == product_id), None)
        if p:
            self.delete_id, self.delete_name, self.delete_open = product_id, p["name"], True

    @rx.event
    def set_delete_open(self, value: bool):
        self.delete_open = value

    @rx.event
    async def confirm_delete(self):
        try:
            token = await self._token()
            async with db(token) as client:
                res = await client.table("products").delete().eq("id", int(self.delete_id)).execute()
            if not res.data:
                raise PermissionError("You are not allowed to delete products.")
        except Exception as exc:  # noqa: BLE001
            self.delete_open = False
            return rx.toast.error(friendly_error(exc))
        self.delete_open = False
        await self._reload()
        return rx.toast.success(f"{self.delete_name} deleted.")

    # ---------------------------------------------------------------- stock
    @rx.event
    def open_adjust(self, product_id: str):
        p = next((x for x in self.products if x["id"] == product_id), None)
        if p:
            self.adjust_id, self.adjust_name = product_id, p["name"]
            self.adjust_stock_now = f"{p['stock']} {p['unit']}"
            self.adjust_error = ""
            self.form_key += 1
            self.adjust_open = True

    @rx.event
    def set_adjust_open(self, value: bool):
        self.adjust_open = value

    @rx.event
    async def save_adjust(self, form: dict):
        kind = {"Receive delivery (+)": "receive", "Damaged / lost (−)": "damage",
                "Physical count (set to)": "count"}.get(form.get("kind", ""), "")
        try:
            if not kind:
                raise ValueError("Choose an adjustment type.")
            quantity = to_int(form.get("quantity"), "Quantity", 0 if kind == "count" else 1)
            reference = text(form, "reference", "Reference or reason", max_len=100)
            token = await self._token()
            result = await rpc(token, "adjust_stock", {
                "p_product_id": int(self.adjust_id), "p_kind": kind,
                "p_quantity": quantity, "p_reference": reference})
        except ValueError as exc:
            self.adjust_error = str(exc)
            return
        except Exception as exc:  # noqa: BLE001
            self.adjust_error = friendly_error(exc)
            return
        self.adjust_open = False
        await self._reload()
        return rx.toast.success(f"{self.adjust_name}: stock is now {result['stock']}.")

    # ---------------------------------------------------------------- categories
    @rx.event
    def open_category(self, category_id: str = ""):
        c = next((x for x in self.categories if x["id"] == category_id), None)
        self.category_id = category_id if c else ""
        self.category_name = c["name"] if c else ""
        self.side_error = ""
        self.form_key += 1
        self.category_open = True

    @rx.event
    def set_category_open(self, value: bool):
        self.category_open = value

    @rx.event
    async def save_category(self, form: dict):
        try:
            name = text(form, "name", "Category name", max_len=60)
            token = await self._token()
            async with db(token) as client:
                if self.category_id:
                    res = await client.table("categories").update({"name": name}).eq("id", int(self.category_id)).execute()
                else:
                    res = await client.table("categories").insert({"name": name}).execute()
            if not res.data:
                raise PermissionError("You are not allowed to change categories.")
        except ValueError as exc:
            self.side_error = str(exc)
            return
        except Exception as exc:  # noqa: BLE001
            self.side_error = friendly_error(exc)
            return
        self.category_open = False
        await self._reload()
        return rx.toast.success(f"Category {name} saved.")

    @rx.event
    async def delete_category(self, category_id: str):
        c = next((x for x in self.categories if x["id"] == category_id), None)
        if not c:
            return
        if c["count"] != "0":
            return rx.toast.error(f"{c['name']} still has {c['count']} product(s). Move them first.")
        try:
            token = await self._token()
            async with db(token) as client:
                await client.table("categories").delete().eq("id", int(category_id)).execute()
        except Exception as exc:  # noqa: BLE001
            return rx.toast.error(friendly_error(exc))
        await self._reload()
        return rx.toast.success(f"Category {c['name']} deleted.")

    # ---------------------------------------------------------------- suppliers
    @rx.event
    def open_supplier(self, supplier_id: str = ""):
        s = next((x for x in self.suppliers if x["id"] == supplier_id), None)
        self.supplier_id = supplier_id if s else ""
        self.sup = dict(s) if s else {"name": "", "email": "", "phone": "", "address": "", "active": "Active"}
        self.side_error = ""
        self.form_key += 1
        self.supplier_open = True

    @rx.event
    def set_supplier_open(self, value: bool):
        self.supplier_open = value

    @rx.event
    async def save_supplier(self, form: dict):
        try:
            email = text(form, "email", "Email", required=False, max_len=120).lower()
            if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                raise ValueError("Enter a valid email or leave it blank.")
            row = {"name": text(form, "name", "Supplier name", max_len=100), "email": email,
                   "phone": text(form, "phone", "Phone", required=False, max_len=30),
                   "address": text(form, "address", "Address", required=False, max_len=160),
                   "active": form.get("active", "Active") == "Active"}
            token = await self._token()
            async with db(token) as client:
                if self.supplier_id:
                    res = await client.table("suppliers").update(row).eq("id", int(self.supplier_id)).execute()
                else:
                    res = await client.table("suppliers").insert(row).execute()
            if not res.data:
                raise PermissionError("You are not allowed to change suppliers.")
        except ValueError as exc:
            self.side_error = str(exc)
            return
        except Exception as exc:  # noqa: BLE001
            self.side_error = friendly_error(exc)
            return
        self.supplier_open = False
        await self._reload()
        return rx.toast.success(f"Supplier {row['name']} saved.")

    @rx.event
    async def delete_supplier(self, supplier_id: str):
        s = next((x for x in self.suppliers if x["id"] == supplier_id), None)
        if not s:
            return
        try:
            token = await self._token()
            async with db(token) as client:
                await client.table("suppliers").delete().eq("id", int(supplier_id)).execute()
        except Exception as exc:  # noqa: BLE001
            return rx.toast.error(friendly_error(exc))
        await self._reload()
        return rx.toast.success(f"Supplier {s['name']} deleted. Its products now show “{NO_SUPPLIER}”.")
