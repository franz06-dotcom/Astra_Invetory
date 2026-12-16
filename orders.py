"""Orders page. Admin: every order, live, with complete / void. Customer: own orders, cancel while pending."""

from __future__ import annotations

import reflex as rx

from astra.components.layout import app_page
from astra.components.ui import card, channel_badge, empty_row, error_box, field, order_status_badge, page_header
from astra.state.auth import AuthState
from astra.state.orders import OrdersState as S


def _row(o: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(o["number"], weight="bold")),
        rx.table.cell(o["created"], white_space="nowrap"),
        rx.table.cell(channel_badge(o["channel"])),
        rx.table.cell(o["customer"]),
        rx.table.cell(o["method"]),
        rx.table.cell(o["items"]),
        rx.table.cell(rx.text(o["total"], weight="medium")),
        rx.table.cell(order_status_badge(o["status"])),
        rx.table.cell(rx.button("Details", size="1", variant="soft", on_click=S.open_detail(o["id"]))),
        align="center",
    )


def _line(label: str, value: rx.Var) -> rx.Component:
    return rx.hstack(rx.text(label, size="2", color_scheme="gray"), rx.text(value, size="2"), justify="between", width="100%")


def _detail_dialog() -> rx.Component:
    d = S.detail
    return rx.dialog.root(
        rx.dialog.content(
            rx.hstack(rx.dialog.title("Order ", d["number"]), order_status_badge(d["status"]), align="center"),
            rx.hstack(channel_badge(d["channel"]),
                      rx.text(d["created"], " · ", d["customer"],
                              rx.cond(d["channel"] == "pos", rx.fragment(" · sold by ", d["cashier"])),
                              size="2", color_scheme="gray"), align="center", wrap="wrap"),
            rx.cond(d["notes"] != "", rx.callout(d["notes"], icon="message-square", size="1", margin_top="0.8em")),
            rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in ["Item", "Qty", "Price", "Amount"]])),
                rx.table.body(rx.foreach(S.detail_items, lambda i: rx.table.row(
                    rx.table.cell(rx.text(i["name"]), rx.text(i["sku"], size="1", color_scheme="gray")),
                    rx.table.cell(i["qty"]), rx.table.cell(i["price"]), rx.table.cell(i["line_total"])))),
                size="1", width="100%", margin_y="1em",
            ),
            rx.vstack(_line("Subtotal", d["subtotal"]), _line("Discount", d["discount"]), _line("Tax", d["tax"]),
                      _line("Total", d["total"]),
                      rx.cond(d["channel"] == "pos", rx.fragment(_line("Amount received", d["received"]),
                                                                 _line("Change", d["change"]))),
                      _line("Payment method", d["method"]),
                      rx.cond(d["status"] == "completed", _line("Completed", d["completed_at"])),
                      spacing="1", width="100%"),
            rx.cond(d["status"] == "voided",
                    rx.callout(rx.fragment("Cancelled ", d["voided_at"], ": ", d["void_reason"]), icon="ban",
                               color_scheme="red", margin_top="1em")),
            rx.flex(
                rx.cond(AuthState.is_admin & (d["status"] != "voided"),
                        rx.button(rx.icon("ban"), "Void order", color_scheme="red", variant="soft", on_click=S.ask_void)),
                rx.cond(AuthState.is_customer & (d["status"] == "pending"),
                        rx.button(rx.icon("ban"), "Cancel order", color_scheme="red", variant="soft", on_click=S.ask_void)),
                rx.cond(AuthState.is_admin & (d["status"] == "pending"),
                        rx.button(rx.icon("package-check"), "Mark picked up", color_scheme="green",
                                  on_click=S.complete_order)),
                rx.dialog.close(rx.button("Close")),
                justify="end", spacing="2", margin_top="1em",
            ),
            max_width="560px",
        ),
        open=S.detail_open,
        on_open_change=S.set_detail_open,
    )


def _void_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(AuthState.is_admin, "Void order ", "Cancel order "), S.detail["number"], "?"),
            rx.dialog.description("The order is kept for the records, marked Cancelled, and its items go back into stock."),
            rx.form(
                rx.vstack(
                    field("Reason", rx.input(name="reason", max_length=200, required=True,
                                             placeholder="e.g. Changed my mind")),
                    error_box(S.void_error),
                    rx.flex(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray", type="button")),
                            rx.button(rx.cond(AuthState.is_admin, "Void order", "Cancel order"), type="submit",
                                      color_scheme="red"),
                            justify="end", spacing="2", width="100%"),
                    spacing="3"),
                on_submit=S.confirm_void, key=S.form_key, margin_top="1em"),
            max_width="440px"),
        open=S.void_open, on_open_change=S.set_void_open,
    )


def _content() -> rx.Component:
    return rx.box(
        rx.cond(AuthState.is_admin,
                page_header("Orders", "Counter sales and online orders appear here within seconds — no refresh needed."),
                page_header("My orders", "Your orders. Pick up pending orders at the store; you can cancel them until then.",
                            rx.link(rx.button(rx.icon("store"), "Back to shop"), href="/shop"))),
        rx.cond(S.pending_count > 0,
                rx.callout(rx.fragment(S.pending_count, rx.cond(AuthState.is_admin,
                                                                " online order(s) waiting for pickup.",
                                                                " order(s) waiting for you at the store.")),
                           icon="clock", color_scheme="amber", margin_bottom="1em")),
        card(
            rx.flex(
                rx.input(rx.input.slot(rx.icon("search", size=16)), placeholder="Order no., customer, payment",
                         value=S.search, on_change=S.set_search, width=["100%", "320px"]),
                rx.select(["All orders", "Pending pickup", "Completed", "Cancelled"], value=S.status_filter,
                          on_change=S.set_status_filter),
                rx.spacer(),
                rx.text(rx.cond(AuthState.is_admin, "Completed sales: ", "Completed: "),
                        rx.text.strong(S.completed_total), size="2"),
                gap="3", wrap="wrap", align="center", margin_bottom="1em",
            ),
            rx.box(rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in
                                               ["Order", "Date", "Type", "Customer", "Payment", "Items", "Total", "Status", ""]])),
                rx.table.body(rx.cond(S.filtered_orders.length() > 0, rx.foreach(S.filtered_orders, _row),
                                      empty_row(9, "No orders yet."))),
                variant="surface", width="100%"), overflow_x="auto"),
        ),
        _detail_dialog(),
        _void_dialog(),
    )


def orders_page() -> rx.Component:
    return app_page("orders", _content, S.live_sync)
