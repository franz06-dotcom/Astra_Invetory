"""Admin pages: dashboard, users, audit trail, shop settings."""

from __future__ import annotations

import reflex as rx

from astra.components.layout import app_page
from astra.components.ui import card, channel_badge, empty_row, error_box, field, order_status_badge, page_header, stat_card, status_badge
from astra.state.admin import AuditState, DashboardState as D, SettingsState, UsersState as U


# ------------------------------------------------------------------ dashboard
def _chart_card(title: str, subtitle: str, chart: rx.Component, **props) -> rx.Component:
    return card(
        rx.heading(title, size="4"),
        rx.text(subtitle, size="1", color_scheme="gray", margin_bottom="0.6em"),
        chart,
        **props,
    )


def _dashboard() -> rx.Component:
    m = D.metrics
    return rx.box(
        page_header("Dashboard", "Live overview of stock, counter sales and online orders.",
                    rx.link(rx.button(rx.icon("receipt"), "Orders"), href="/orders"),
                    rx.link(rx.button(rx.icon("plus"), "Inventory", variant="soft"), href="/inventory")),
        rx.grid(
            stat_card("banknote", "Sales today", m["sales_today"], "", "violet"),
            stat_card("receipt", "Orders today", m["orders_today"], "", "indigo"),
            stat_card("calendar-days", "Sales, last 7 days", m["sales_week"], "", "teal"),
            stat_card("trending-up", "Sales, last 30 days", m["sales_month"], "", "green"),
            stat_card("clock", "Online orders to pick up", m["pending"], "", "amber"),
            stat_card("triangle-alert", "Low / out of stock", m["alerts"], "", "red"),
            stat_card("package-plus", "Overstocked items", m["overstock"], "", "blue"),
            stat_card("wallet", "Retail stock value", m["value"], "", "cyan"),
            columns=rx.breakpoints(initial="1", sm="2", lg="4"),
            spacing="3",
            margin_bottom="1em",
        ),
        _chart_card(
            "Sales, last 30 days", "Daily sales in pesos: counter (POS) and online orders. Cancelled orders are left out.",
            rx.recharts.bar_chart(
                rx.recharts.bar(data_key="counter", stack_id="s", fill="#3e63dd", name="Counter"),
                rx.recharts.bar(data_key="online", stack_id="s", fill="#12a594", name="Online", radius=[4, 4, 0, 0]),
                rx.recharts.x_axis(data_key="day", interval=4, font_size=11),
                rx.recharts.y_axis(width=60, font_size=11),
                rx.recharts.graphing_tooltip(),
                rx.recharts.legend(),
                rx.recharts.cartesian_grid(stroke_dasharray="3 3", vertical=False),
                data=D.sales_chart,
                height=280,
                width="100%",
            ),
            margin_bottom="1em",
        ),
        rx.grid(
            _chart_card(
                "Best sellers", "Units sold in the last 30 days.",
                rx.recharts.bar_chart(
                    rx.recharts.bar(data_key="units", fill="#8e4ec6", name="Units", radius=[0, 4, 4, 0]),
                    rx.recharts.x_axis(type_="number", font_size=11),
                    rx.recharts.y_axis(data_key="name", type_="category", width=150, font_size=11),
                    rx.recharts.graphing_tooltip(),
                    rx.recharts.cartesian_grid(stroke_dasharray="3 3", horizontal=False),
                    data=D.top_products,
                    layout="vertical",
                    height=260,
                    width="100%",
                ),
            ),
            _chart_card(
                "Sales by category", "Share of the last 30 days' sales (₱).",
                rx.recharts.pie_chart(
                    rx.recharts.pie(
                        rx.foreach(D.category_sales, lambda c: rx.recharts.cell(fill=c["fill"].to(str))),
                        data=D.category_sales, data_key="value", name_key="name",
                        inner_radius="45%", outer_radius="80%", padding_angle=2, label=True,
                    ),
                    rx.recharts.graphing_tooltip(),
                    rx.recharts.legend(),
                    height=260,
                    width="100%",
                ),
            ),
            columns=rx.breakpoints(initial="1", lg="2"),
            spacing="3",
            margin_bottom="1em",
        ),
        rx.grid(
            card(
                rx.flex(rx.heading("Latest orders", size="4"), rx.link("All orders", href="/orders", size="2"),
                        justify="between", margin_bottom="0.5em"),
                rx.box(rx.table.root(
                    rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in
                                                   ["Order", "Time", "Type", "Customer", "Total", "Status"]])),
                    rx.table.body(rx.cond(D.recent.length() > 0, rx.foreach(D.recent, lambda o: rx.table.row(
                        rx.table.cell(rx.text(o["number"], weight="bold")), rx.table.cell(o["created"], white_space="nowrap"),
                        rx.table.cell(channel_badge(o["channel"])), rx.table.cell(o["customer"]),
                        rx.table.cell(o["total"]), rx.table.cell(order_status_badge(o["status"])), align="center")),
                        empty_row(6, "No orders in the last 30 days."))),
                    size="1", width="100%"), overflow_x="auto"),
            ),
            card(
                rx.flex(rx.heading("Needs attention", size="4"), rx.link("Inventory", href="/inventory", size="2"),
                        justify="between", margin_bottom="0.5em"),
                rx.table.root(
                    rx.table.body(rx.cond(D.alerts.length() > 0, rx.foreach(D.alerts, lambda a: rx.table.row(
                        rx.table.cell(rx.text(a["name"], weight="medium"), rx.text(a["sku"], size="1", color_scheme="gray")),
                        rx.table.cell(a["stock"]),
                        rx.table.cell(status_badge(a["status"], a["status_label"])),
                        align="center")), empty_row(3, "All products are within their stock levels."))),
                    size="1", width="100%"),
            ),
            columns=rx.breakpoints(initial="1", lg="minmax(0,1.6fr) minmax(0,1fr)"),
            spacing="3",
        ),
    )


def dashboard_page() -> rx.Component:
    return app_page("dashboard", _dashboard, D.live_sync, admin_only=True)


# ------------------------------------------------------------------ users
def _user_row(u: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(u["name"], weight="medium"), rx.text(u["email"], size="1", color_scheme="gray")),
        rx.table.cell(rx.badge(u["role"], color_scheme=rx.cond(u["role"] == "Admin", "violet", "cyan"), variant="soft")),
        rx.table.cell(rx.badge(u["status"], color_scheme=rx.cond(u["status"] == "Active", "green", "gray"), variant="soft")),
        rx.table.cell(u["last"]),
        rx.table.cell(rx.cond(u["me"] != "", rx.text("You", size="2", color_scheme="gray"),
                              rx.button("Edit access", size="1", variant="soft", on_click=U.open_edit(u["id"])))),
        align="center",
    )


def _users() -> rx.Component:
    return rx.box(
        page_header("Users", "Customers sign up on their own. Invite other admins and control everyone's access.",
                    rx.button(rx.icon("user-plus"), "Invite admin", on_click=U.open_invite)),
        card(
            rx.heading("Accounts", size="4", margin_bottom="0.5em"),
            rx.box(rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in ["User", "Role", "Status", "Last sign-in", ""]])),
                rx.table.body(rx.foreach(U.users, _user_row)), width="100%"), overflow_x="auto"),
            margin_bottom="1em",
        ),
        card(
            rx.heading("Pending admin invitations", size="4"),
            rx.text("Invited people open ASTRA, choose Create account and use this exact email; they become admins. "
                    "The verification code is emailed through Brevo.", size="2", color_scheme="gray", margin_bottom="0.5em"),
            rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in ["Name", "Email", "Role", "Invited", ""]])),
                rx.table.body(rx.cond(U.invitations.length() > 0, rx.foreach(U.invitations, lambda i: rx.table.row(
                    rx.table.cell(i["name"]), rx.table.cell(i["email"]), rx.table.cell(i["role"]), rx.table.cell(i["created"]),
                    rx.table.cell(rx.button("Revoke", size="1", variant="soft", color_scheme="red",
                                            on_click=U.revoke_invite(i["email"]))), align="center")),
                    empty_row(5, "No pending invitations."))),
                width="100%"),
        ),
        rx.dialog.root(
            rx.dialog.content(
                rx.dialog.title("Invite an admin"),
                rx.form(rx.vstack(
                    field("Full name", rx.input(name="name", max_length=80, required=True)),
                    field("Email", rx.input(name="email", type="email", max_length=120, required=True)),
                    error_box(U.error),
                    rx.flex(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray", type="button")),
                            rx.button("Send invitation", type="submit"), justify="end", spacing="2", width="100%"),
                    spacing="3"), on_submit=U.save_invite, key=U.form_key),
                max_width="440px"),
            open=U.invite_open, on_open_change=U.set_invite_open,
        ),
        rx.dialog.root(
            rx.dialog.content(
                rx.dialog.title("Edit access"),
                rx.dialog.description(U.edit["email"]),
                rx.form(rx.vstack(
                    field("Full name", rx.input(name="name", default_value=U.edit["name"], max_length=80, required=True)),
                    field("Role", rx.select(["Customer", "Admin"], name="role", default_value=U.edit["role"])),
                    field("Status", rx.select(["Active", "Inactive"], name="status", default_value=U.edit["status"]),
                          "Inactive users are signed out and can no longer read or change anything."),
                    error_box(U.error),
                    rx.flex(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray", type="button")),
                            rx.button("Save", type="submit"), justify="end", spacing="2", width="100%"),
                    spacing="3"), on_submit=U.save_edit, key=U.form_key, margin_top="1em"),
                max_width="440px"),
            open=U.edit_open, on_open_change=U.set_edit_open,
        ),
    )


def users_page() -> rx.Component:
    return app_page("users", _users, U.live_sync, admin_only=True)


# ------------------------------------------------------------------ audit
def _audit() -> rx.Component:
    A = AuditState
    return rx.box(
        page_header("Audit trail", "Every sign-in, change, checkout and stock movement, recorded by the database.",
                    rx.input(rx.input.slot(rx.icon("search", size=16)), placeholder="Filter…", value=A.search,
                             on_change=A.set_search, width="240px")),
        rx.tabs.root(
            rx.tabs.list(rx.tabs.trigger("Activity log", value="log"), rx.tabs.trigger("Stock movements", value="moves")),
            rx.tabs.content(card(rx.box(rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in ["Time", "User", "Action", "Details"]])),
                rx.table.body(rx.cond(A.filtered_entries.length() > 0, rx.foreach(A.filtered_entries, lambda e: rx.table.row(
                    rx.table.cell(e["time"], white_space="nowrap"), rx.table.cell(e["actor"]),
                    rx.table.cell(rx.text(e["action"], weight="medium")), rx.table.cell(e["details"]))),
                    empty_row(4, "Nothing recorded yet."))),
                size="1", width="100%"), overflow_x="auto")), value="log", padding_top="1em"),
            rx.tabs.content(card(rx.box(rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in
                                               ["Time", "Product", "Type", "Change", "Stock after", "Reference", "By"]])),
                rx.table.body(rx.cond(A.filtered_movements.length() > 0, rx.foreach(A.filtered_movements, lambda m: rx.table.row(
                    rx.table.cell(m["time"], white_space="nowrap"),
                    rx.table.cell(rx.text(m["product"]), rx.text(m["sku"], size="1", color_scheme="gray")),
                    rx.table.cell(m["kind"]),
                    rx.table.cell(rx.text(m["change"], weight="bold",
                                          color=rx.cond(m["direction"] == "in", rx.color("green", 11), rx.color("red", 11)))),
                    rx.table.cell(m["after"]), rx.table.cell(m["reference"]), rx.table.cell(m["actor"]))),
                    empty_row(7, "No stock movements yet."))),
                size="1", width="100%"), overflow_x="auto")), value="moves", padding_top="1em"),
            default_value="log",
        ),
    )


def audit_page() -> rx.Component:
    return app_page("audit", _audit, AuditState.live_sync, admin_only=True)


# ------------------------------------------------------------------ settings
def _settings() -> rx.Component:
    S = SettingsState
    return rx.box(
        page_header("Shop settings", "Applied to every counter sale and online order immediately."),
        card(
            rx.form(rx.vstack(
                rx.grid(
                    field("Shop name", rx.input(name="shop_name", default_value=S.shop["shop_name"], max_length=100, required=True)),
                    field("Address", rx.input(name="address", default_value=S.shop["address"], max_length=160)),
                    field("Tax rate (%)", rx.input(name="tax_rate", default_value=S.shop["tax_rate"], type="number",
                                                   min="0", max="100", step="0.01"), "Added on top of the discounted subtotal."),
                    field("Low-stock alert email", rx.input(name="alert_email", default_value=S.shop["alert_email"], type="email"),
                          "When a sale drops a product to its reorder level, Brevo emails this address."),
                    columns=rx.breakpoints(initial="1", sm="2"), spacing="3", width="100%",
                ),
                error_box(S.error),
                rx.button(rx.icon("save"), "Save settings", type="submit"),
                spacing="3", align="start"),
                on_submit=S.save, key=S.form_key),
            max_width="760px",
        ),
    )


def settings_page() -> rx.Component:
    return app_page("settings", _settings, SettingsState.live_sync, admin_only=True)
