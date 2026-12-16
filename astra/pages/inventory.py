"""Admin inventory page: product CRUD, stock tags, stock adjustments."""

from __future__ import annotations

import reflex as rx

from astra.components.layout import app_page
from astra.components.ui import card, empty_row, error_box, field, page_header, product_image, status_badge
from astra.state.inventory import InventoryState as S

STATUS_OPTIONS = ["All stock levels", "In stock", "Low stock", "Out of stock", "Overstock"]


def _row(p: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.hstack(
            rx.box(product_image(p["image_url"], "48px", "8px"), width="64px", min_width="64px"),
            rx.vstack(rx.text(p["name"], weight="medium"), rx.text(p["sku"], size="1", color_scheme="gray"), spacing="0"),
            align="center", spacing="3")),
        rx.table.cell(p["category"]),
        rx.table.cell(rx.hstack(
            rx.icon_button(rx.icon("minus", size=12), size="1", variant="soft", color_scheme="gray",
                           on_click=S.quick_stock(p["id"], -1), aria_label="One less in stock"),
            rx.text(p["stock"], " ", p["unit"], weight="bold", white_space="nowrap", min_width="64px", text_align="center"),
            rx.icon_button(rx.icon("plus", size=12), size="1", variant="soft", color_scheme="gray",
                           on_click=S.quick_stock(p["id"], 1), aria_label="One more in stock"),
            align="center", spacing="1")),
        rx.table.cell(p["reorder_level"]),
        rx.table.cell(p["price_display"]),
        rx.table.cell(status_badge(p["status"], p["status_label"])),
        rx.table.cell(
            rx.hstack(
                rx.tooltip(rx.icon_button(rx.icon("pencil", size=15), size="1", variant="soft",
                                          on_click=S.open_edit_product(p["id"]), aria_label="Edit"), content="Edit"),
                rx.tooltip(rx.icon_button(rx.icon("arrow-up-down", size=15), size="1", variant="soft", color_scheme="green",
                                          on_click=S.open_adjust(p["id"]), aria_label="Adjust stock"), content="Adjust stock"),
                rx.tooltip(rx.icon_button(rx.icon(rx.cond(p["archived"] != "", "archive-restore", "archive"), size=15),
                                          size="1", variant="soft", color_scheme="gray",
                                          on_click=S.toggle_archive(p["id"]), aria_label="Archive or restore"),
                           content=rx.cond(p["archived"] != "", "Restore", "Archive")),
                rx.tooltip(rx.icon_button(rx.icon("trash-2", size=15), size="1", variant="soft", color_scheme="red",
                                          on_click=S.ask_delete(p["id"]), aria_label="Delete"), content="Delete"),
                spacing="1",
            )
        ),
        align="center",
    )


def _product_dialog() -> rx.Component:
    is_new = S.editing_id == ""
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(is_new, "Add product", "Edit product")),
            rx.form(
                rx.hstack(
                    rx.box(product_image(S.form_image, "120px"), width="160px", min_width="160px"),
                    rx.vstack(
                        rx.text("Product picture", size="2", weight="medium"),
                        rx.text("PNG, JPEG or WebP, up to 5 MB. Customers see it in the shop.", size="1", color_scheme="gray"),
                        rx.hstack(
                            rx.upload(
                                rx.button(rx.icon("upload", size=15), rx.cond(S.form_image != "", "Change picture", "Upload picture"),
                                          type="button", variant="soft", loading=S.uploading),
                                id="product_image",
                                accept={"image/png": [".png"], "image/jpeg": [".jpg", ".jpeg"], "image/webp": [".webp"]},
                                max_files=1,
                                multiple=False,
                                max_size=5 * 1024 * 1024,
                                on_drop=S.upload_image,
                                border="none",
                                padding="0",
                            ),
                            rx.cond(S.form_image != "",
                                    rx.button("Remove", type="button", variant="ghost", color_scheme="red", on_click=S.remove_image)),
                            spacing="2", align="center",
                        ),
                        spacing="1",
                    ),
                    spacing="4", align="center", width="100%", margin_bottom="1em",
                ),
                rx.grid(
                    field("Product name", rx.input(name="name", default_value=S.f["name"], max_length=100, required=True)),
                    field("SKU", rx.input(name="sku", default_value=S.f["sku"], max_length=40, required=True,
                                          placeholder="e.g. TLS-001")),
                    field("Category", rx.select(S.category_names, name="category", default_value=S.f["category"])),
                    field("Supplier", rx.select(S.supplier_options, name="supplier", default_value=S.f["supplier"])),
                    field("Unit", rx.input(name="unit", default_value=S.f["unit"], max_length=30, required=True)),
                    field("Selling price (₱)", rx.input(name="price", default_value=S.f["price"], type="number",
                                                         min="0", step="0.01", required=True)),
                    field("Cost (₱)", rx.input(name="cost", default_value=S.f["cost"], type="number", min="0", step="0.01")),
                    field(rx.cond(is_new, "Opening stock", "Stock on hand"),
                          rx.input(name="stock", default_value=S.f["stock"], type="number", min="0", step="1", required=True),
                          rx.cond(is_new, "", "A change is saved as a stock count in the audit trail.")),
                    field("Reorder level", rx.input(name="reorder_level", default_value=S.f["reorder_level"],
                                                    type="number", min="0", step="1"), "Tagged Low stock at or below this."),
                    field("Maximum stock", rx.input(name="max_stock", default_value=S.f["max_stock"],
                                                    type="number", min="0", step="1"), "Tagged Overstock above this. 0 = no limit."),
                    columns=rx.breakpoints(initial="1", sm="2"),
                    spacing="3",
                    width="100%",
                ),
                rx.box(field("Description (shown to customers)",
                             rx.text_area(name="description", default_value=S.f["description"], max_length=500, rows="2")),
                       margin_top="0.75em"),
                error_box(S.product_error),
                rx.flex(
                    rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray", type="button")),
                    rx.button(rx.cond(is_new, "Add product", "Save changes"), type="submit"),
                    justify="end", spacing="2", margin_top="1em",
                ),
                on_submit=S.save_product,
                key=S.form_key,
            ),
            max_width="640px",
        ),
        open=S.product_open,
        on_open_change=S.set_product_open,
    )


def _adjust_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Adjust stock"),
            rx.dialog.description(rx.text(S.adjust_name, " · currently ", rx.text.strong(S.adjust_stock_now))),
            rx.form(
                rx.vstack(
                    field("Type", rx.select(["Receive delivery (+)", "Damaged / lost (−)", "Physical count (set to)"],
                                            name="kind", default_value="Receive delivery (+)")),
                    field("Quantity", rx.input(name="quantity", type="number", min="0", step="1", required=True)),
                    field("Reference or reason", rx.input(name="reference", max_length=100, required=True,
                                                          placeholder="Delivery receipt no., reason, count sheet…")),
                    error_box(S.adjust_error),
                    rx.flex(
                        rx.dialog.close(rx.button("Cancel", variant="soft", color_scheme="gray", type="button")),
                        rx.button("Save adjustment", type="submit", color_scheme="green"),
                        justify="end", spacing="2", width="100%",
                    ),
                    spacing="3",
                ),
                on_submit=S.save_adjust,
                key=S.form_key,
                margin_top="1em",
            ),
            max_width="460px",
        ),
        open=S.adjust_open,
        on_open_change=S.set_adjust_open,
    )


def _delete_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Delete product?"),
            rx.alert_dialog.description(
                rx.text("Delete ", rx.text.strong(S.delete_name),
                        " permanently? Products that already appear on orders cannot be deleted; archive them instead.")),
            rx.flex(
                rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray")),
                rx.alert_dialog.action(rx.button("Delete", color_scheme="red", on_click=S.confirm_delete)),
                justify="end", spacing="2", margin_top="1em",
            ),
        ),
        open=S.delete_open,
        on_open_change=S.set_delete_open,
    )


def _content() -> rx.Component:
    return rx.box(
        page_header("Inventory", "Products, stock levels and automatic stock tags.",
                    rx.button(rx.icon("plus"), "Add product", on_click=S.open_new_product)),
        rx.cond(S.alert_count > 0,
                rx.callout(rx.fragment(S.alert_count, " product(s) need attention (low, out of stock or overstock)."),
                           icon="triangle-alert", color_scheme="amber", margin_bottom="1em")),
        card(
            rx.flex(
                rx.input(rx.input.slot(rx.icon("search", size=16)), placeholder="Search name, SKU or category",
                         value=S.search, on_change=S.set_search, width=["100%", "280px"]),
                rx.select(S.category_options, value=S.category_filter, on_change=S.set_category_filter),
                rx.select(STATUS_OPTIONS, value=S.status_filter, on_change=S.set_status_filter),
                rx.hstack(rx.switch(checked=S.show_archived, on_change=S.set_show_archived),
                          rx.text("Show archived", size="2"), align="center"),
                gap="3", wrap="wrap", align="center", margin_bottom="1em",
            ),
            rx.box(
                rx.table.root(
                    rx.table.header(rx.table.row(*[rx.table.column_header_cell(h) for h in
                                                   ["Product", "Category", "On hand", "Reorder at", "Price", "Status", "Actions"]])),
                    rx.table.body(rx.cond(S.filtered_products.length() > 0,
                                          rx.foreach(S.filtered_products, _row),
                                          empty_row(7, "No matching products."))),
                    variant="surface", width="100%",
                ),
                overflow_x="auto",
            ),
        ),
        _product_dialog(),
        _adjust_dialog(),
        _delete_dialog(),
    )


def inventory_page() -> rx.Component:
    return app_page("inventory", _content, S.live_sync, admin_only=True)
