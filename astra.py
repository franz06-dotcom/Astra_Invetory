"""ASTRA Hardware Inventory — Reflex app entry point and route table.

Route guards: every protected route runs its state's `on_load`, which calls
`AuthState._guard("admin" | "customer" | "staff", page)` before any data is loaded.
"""

import reflex as rx

from astra.components.ui import loading_screen
from astra.pages.account import account_page
from astra.pages.admin import audit_page, dashboard_page, settings_page, users_page
from astra.pages.auth import forgot_page, login_page, signup_page
from astra.pages.catalog import catalog_page
from astra.pages.inventory import inventory_page
from astra.pages.orders import orders_page
from astra.pages.shop import shop_page
from astra.state.account import AccountState
from astra.state.admin import AuditState, DashboardState, SettingsState, UsersState
from astra.state.auth import AuthState
from astra.state.inventory import InventoryState
from astra.state.orders import OrdersState
from astra.state.shop import ShopState

app = rx.App(
    head_components=[rx.el.link(rel="icon", href="/astra-logo.svg", type="image/svg+xml")],
)

# Public routes (guests only — signed-in users are sent to their home page).
app.add_page(loading_screen, route="/", title="ASTRA", on_load=AuthState.route_home)
app.add_page(login_page, route="/login", title="Sign in | ASTRA", on_load=AuthState.guard_guest)
app.add_page(signup_page, route="/signup", title="Create account | ASTRA", on_load=AuthState.guard_guest)
app.add_page(forgot_page, route="/forgot-password", title="Reset password | ASTRA", on_load=AuthState.guard_guest)

# Customers only: the shop.
app.add_page(shop_page, route="/shop", title="Shop | Astra Hardware", on_load=ShopState.on_load)

# Any signed-in, active account (admin or customer); each sees only their own data.
app.add_page(orders_page, route="/orders", title="Orders | ASTRA", on_load=OrdersState.on_load)
app.add_page(account_page, route="/account", title="My account | ASTRA", on_load=AccountState.on_load)

# Admin only.
app.add_page(dashboard_page, route="/dashboard", title="Dashboard | ASTRA", on_load=DashboardState.on_load)
app.add_page(inventory_page, route="/inventory", title="Inventory | ASTRA", on_load=InventoryState.on_load)
app.add_page(catalog_page, route="/catalog", title="Categories & suppliers | ASTRA", on_load=InventoryState.on_load_catalog)
app.add_page(users_page, route="/users", title="Users | ASTRA", on_load=UsersState.on_load)
app.add_page(audit_page, route="/audit", title="Audit trail | ASTRA", on_load=AuditState.on_load)
app.add_page(settings_page, route="/settings", title="Shop settings | ASTRA", on_load=SettingsState.on_load)
