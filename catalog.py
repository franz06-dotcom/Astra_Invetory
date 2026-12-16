"""Admin page: categories and suppliers (simple CRUD)."""

from __future__ import annotations

import reflex as rx

from astra.components.layout import app_page
from astra.components.ui import card, empty_row, error_box, field, page_header
from astra.state.inventory import InventoryState as S


def _category_row(c: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(c["name"]),
        rx.table.cell(c["count"]),
        rx.table.cell(rx.hstack(
            rx.icon_button(rx.icon("pencil", size=15), size="1", variant="soft", on_click=S.open_category(c["id"]),
                           aria_label="Rename"),
            rx.icon_button(rx.icon("trash-2", size=15), size="1", variant="soft", color_scheme="red",
                           on_click=S.delete_category(c["id"]), aria_label="Delete"),
            spacing="1")),
    )


def _supplier_row(s: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(s["name"], weight="medium")),
        rx.table.cell(rx.vstack(rx.text(s["email"], size="2"), rx.text(s["phone"], size="1", color_scheme="gray"), spacing="0")),
        rx.table.cell(s["address"]),
        rx.table.cell(rx.badge(s["active"], color_scheme=rx.cond(s["active"] == "Active", "green", "gray"), variant="soft")),
        rx.table.cell(rx.hstack(
            rx.icon_button(rx.icon("pencil", size=15), size="1", variant="soft", on_click=S.open_supplier(s["id"]),
                           aria_label="Edit"),
            rx.icon_button(rx.icon("trash-2", size=15), size="1", variant="soft", color_scheme="red",
                           on_click=S.delete_supplier(s["id"]), aria_label="Delete"),
            spacing="1")),
    )


def _category_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(S.category_id == "", "Add category", "Rename category")),
            rx.form(
                rx.vstack(
                    field("Category name", rx.input(name="name", default_value=S.category_name, max_length=60, required=True)),
                    error_box(S.side_error),
                    rx.flex(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray", type="button")),
                            rx.button("Save", type="submit"), justify="end", spacing="2", width="100%"),
                    spacing="3"),
                on_submit=S.save_category, key=S.form_key),
            max_width="420px"),
        open=S.category_open, on_open_change=S.set_category_open,
    )


def _supplier_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(S.supplier_id == "", "Add supplier", "Edit supplier")),
            rx.form(
                rx.vstack(
                    field("Supplier name", rx.input(name="name", default_value=S.sup["name"], max_length=100, required=True)),
                    field("Email", rx.input(name="email", default_value=S.sup["email"], type="email", max_length=120)),
                    field("Phone", rx.input(name="phone", default_value=S.sup["phone"], max_length=30)),
                    field("Address", rx.input(name="address", default_value=S.sup["address"], max_length=160)),
                    field("Status", rx.select(["Active", "Inactive"], name="active", default_value=S.sup["active"])),
                    error_box(S.side_error),
                    rx.flex(rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray", type="button")),
                            rx.button("Save", type="submit"), justify="end", spacing="2", width="100%"),
                    spacing="3"),
                on_submit=S.save_supplier, key=S.form_key),
            max_width="480px"),
        open=S.supplier_open, on_open_change=S.set_supplier_open,
    )


def _content() -> rx.Component:
    return rx.box(
        page_header("Categories & suppliers", "Groups for the catalogue and the companies you buy from."),
        rx.grid(
            card(
                rx.flex(rx.heading("Categories", size="4"),
                        rx.button(rx.icon("plus"), "Add", size="2", on_click=S.open_category("")),
                        justify="between", align="center", margin_bottom="0.8em"),
                rx.table.root(
                    rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in ["Name", "Products", ""]])),
                    rx.table.body(rx.cond(S.categories.length() > 0, rx.foreach(S.categories, _category_row),
                                          empty_row(3, "No categories yet."))),
                    width="100%"),
            ),
            card(
                rx.flex(rx.heading("Suppliers", size="4"),
                        rx.button(rx.icon("plus"), "Add", size="2", on_click=S.open_supplier("")),
                        justify="between", align="center", margin_bottom="0.8em"),
                rx.box(rx.table.root(
                    rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in
                                                   ["Supplier", "Contact", "Address", "Status", ""]])),
                    rx.table.body(rx.cond(S.suppliers.length() > 0, rx.foreach(S.suppliers, _supplier_row),
                                          empty_row(5, "No suppliers yet."))),
                    width="100%"), overflow_x="auto"),
            ),
            columns=rx.breakpoints(initial="1", lg="2"),
            spacing="4",
        ),
        _category_dialog(),
        _supplier_dialog(),
    )


def catalog_page() -> rx.Component:
    return app_page("catalog", _content, S.live_sync, admin_only=True)
