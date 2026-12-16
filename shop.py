"""Customer shop page: product pictures, categories, search, cart drawer, checkout."""

from __future__ import annotations

import reflex as rx

from astra.components.layout import app_page
from astra.components.ui import NAVY, product_image, status_badge
from astra.state.auth import AuthState
from astra.state.shop import PAY_OPTIONS, SORTS, ShopState as S


def _hero() -> rx.Component:
    return rx.box(
        rx.flex(
            rx.box(
                rx.text("Welcome, ", AuthState.user_name, size="2", color="rgba(255,255,255,0.75)"),
                rx.heading("Quality hardware, ready for pickup", size="7", color="white", margin_y="0.2em"),
                rx.text("Order online and pick up at ", S.shop_name, ". Stock updates live.",
                        size="2", color="rgba(255,255,255,0.75)"),
            ),
            rx.button(
                rx.icon("shopping-cart"), "Cart",
                rx.cond(S.cart_count > 0, rx.badge(S.cart_count, color_scheme="amber", variant="solid", radius="full")),
                size="3", color_scheme="amber", on_click=S.set_cart_open(True),
            ),
            justify="between", align="center", wrap="wrap", gap="4",
        ),
        background=f"linear-gradient(120deg, {NAVY} 0%, #1d3a5f 60%, #2b5c8a 100%)",
        border_radius="16px",
        padding=["1.25em", "1.75em", "2em"],
        margin_bottom="1.25em",
    )


def _toolbar() -> rx.Component:
    return rx.vstack(
        rx.flex(
            rx.input(rx.input.slot(rx.icon("search", size=16)), placeholder="Search products",
                     value=S.search, on_change=S.set_search, size="3", flex="1", min_width="220px"),
            rx.select(SORTS, value=S.sort, on_change=S.set_sort, size="3"),
            gap="3", wrap="wrap", width="100%",
        ),
        rx.flex(
            rx.foreach(S.category_tabs, lambda c: rx.button(
                c, size="2", radius="full",
                variant=rx.cond(S.category == c, "solid", "surface"),
                color_scheme=rx.cond(S.category == c, "indigo", "gray"),
                on_click=S.set_category(c),
            )),
            gap="2", wrap="wrap",
        ),
        spacing="3", width="100%", margin_bottom="1.25em",
    )


def _product_card(p: rx.Var) -> rx.Component:
    out = p["status"] == "out"
    return rx.card(
        rx.vstack(
            rx.box(
                product_image(p["image_url"], "170px"),
                rx.box(status_badge(p["status"], p["status_label"]), position="absolute", top="8px", left="8px"),
                position="relative", width="100%", cursor="pointer", on_click=S.open_detail(p["id"]),
            ),
            rx.text(p["category"], size="1", color_scheme="gray", text_transform="uppercase", letter_spacing="0.06em"),
            rx.text(p["name"], weight="bold", size="3", line_height="1.25", cursor="pointer",
                    on_click=S.open_detail(p["id"])),
            rx.text(p["description"], size="1", color_scheme="gray", line_height="1.4",
                    style={"display": "-webkit-box", "-webkit-line-clamp": "2", "-webkit-box-orient": "vertical",
                           "overflow": "hidden"}, min_height="2.8em"),
            rx.hstack(
                rx.text(p["price_display"], weight="bold", size="5", color=rx.color("accent", 11)),
                rx.text("per ", p["unit"], size="1", color_scheme="gray"),
                align="baseline", spacing="1",
            ),
            rx.text(rx.cond(out, "Out of stock", rx.fragment(p["stock"], " ", p["unit"], " available")),
                    size="1", color=rx.cond(out, rx.color("red", 11), rx.color("gray", 11))),
            rx.button(rx.icon("shopping-cart", size=15), "Add to cart", width="100%", disabled=out,
                      on_click=S.add_to_cart(p["id"])),
            spacing="2", height="100%", justify="between", align="start",
        ),
        opacity=rx.cond(out, "0.65", "1"),
        _hover={"box_shadow": "0 8px 24px rgba(15,23,42,0.12)", "transform": "translateY(-2px)"},
        transition="all 0.15s ease",
    )


def _cart_line(line: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.box(product_image(line["image_url"], "56px", "8px"), width="64px", min_width="64px"),
        rx.box(
            rx.text(line["name"], weight="medium", size="2"),
            rx.text(line["price_display"], " / ", line["unit"], size="1", color_scheme="gray"),
            rx.hstack(
                rx.icon_button(rx.icon("minus", size=12), size="1", variant="soft",
                               on_click=S.change_qty(line["id"], -1), aria_label="One less"),
                rx.text(line["qty"], weight="bold", size="2", min_width="24px", text_align="center"),
                rx.icon_button(rx.icon("plus", size=12), size="1", variant="soft",
                               on_click=S.change_qty(line["id"], 1), aria_label="One more"),
                spacing="2", align="center", margin_top="4px",
            ),
            flex="1",
        ),
        rx.vstack(
            rx.text(line["line_total"], weight="bold", size="2"),
            rx.icon_button(rx.icon("trash-2", size=13), size="1", variant="ghost", color_scheme="red",
                           on_click=S.remove_line(line["id"]), aria_label="Remove"),
            align="end", spacing="2",
        ),
        width="100%", align="start", padding_y="0.7em",
        border_bottom=f"1px solid {rx.color('gray', 4)}",
    )


def _total(label: str, value: rx.Var, big: bool = False) -> rx.Component:
    return rx.hstack(rx.text(label, size="3" if big else "2", weight="bold" if big else "regular"),
                     rx.text(value, size="5" if big else "2", weight="bold"),
                     justify="between", width="100%")


def _cart_drawer() -> rx.Component:
    return rx.drawer.root(
        rx.drawer.overlay(z_index="20"),
        rx.drawer.portal(
            rx.drawer.content(
                rx.vstack(
                    rx.hstack(
                        rx.heading("Your cart", size="5"),
                        rx.badge(S.cart_count, " item(s)", variant="soft"),
                        rx.spacer(),
                        rx.drawer.close(rx.icon_button(rx.icon("x"), variant="ghost", color_scheme="gray",
                                                       aria_label="Close")),
                        width="100%", align="center",
                    ),
                    rx.cond(
                        S.cart.length() > 0,
                        rx.box(rx.foreach(S.cart_lines, _cart_line), width="100%", flex="1", overflow_y="auto", overflow_x="hidden"),
                        rx.center(rx.vstack(rx.icon("shopping-cart", size=36, color=rx.color("gray", 8)),
                                            rx.text("Your cart is empty.", color_scheme="gray"), align="center"),
                                  flex="1", width="100%"),
                    ),
                    rx.vstack(
                        _total("Subtotal", S.subtotal_display),
                        rx.cond(S.tax_rate > 0, _total("Tax", S.tax_display)),
                        rx.separator(width="100%"),
                        _total("Total", S.total_display, big=True),
                        rx.button(rx.icon("check"), "Checkout", size="3", width="100%",
                                  disabled=S.cart.length() == 0, on_click=S.start_checkout),
                        rx.cond(S.cart.length() > 0,
                                rx.button("Empty cart", variant="ghost", color_scheme="gray", width="100%",
                                          on_click=S.clear_cart)),
                        width="100%", spacing="2",
                    ),
                    height="100%", spacing="3",
                ),
                top="0", right="0", left="auto", height="100%", width="min(420px, 100vw)", padding="1.25em",
                background=rx.color("gray", 1), z_index="30", position="fixed", overflow_x="hidden",
                box_shadow="-8px 0 30px rgba(0,0,0,0.2)",
            ),
        ),
        direction="right",
        open=S.cart_open,
        on_open_change=S.set_cart_open,
    )


def _checkout_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Place your order"),
            rx.dialog.description("Stock is reserved for you as soon as you place the order. "
                                  "Pick it up at the store; the shop marks it completed.", size="2"),
            rx.box(rx.foreach(S.cart_lines, lambda l: rx.hstack(
                rx.text(l["qty"], " × ", l["name"], size="2"), rx.spacer(), rx.text(l["line_total"], size="2"),
                width="100%")), margin_y="1em", width="100%"),
            _total("Total", S.total_display, big=True),
            rx.text("Payment", size="2", weight="medium", margin_top="1em"),
            rx.radio(list(PAY_OPTIONS), value=S.payment, on_change=S.set_payment, direction="row", spacing="4",
                     margin_y="0.4em"),
            rx.text("Note for the shop (optional)", size="2", weight="medium", margin_top="0.6em"),
            rx.text_area(value=S.notes, on_change=S.set_notes, max_length=200, rows="2",
                         placeholder="e.g. I will pick it up Saturday morning", width="100%"),
            rx.flex(
                rx.dialog.close(rx.button("Back", variant="soft", color_scheme="gray")),
                rx.button(rx.icon("check"), "Place order · ", S.total_display, loading=S.busy, on_click=S.place_order),
                justify="end", spacing="2", margin_top="1em",
            ),
            max_width="480px",
        ),
        open=S.checkout_open,
        on_open_change=S.set_checkout_open,
    )


def _placed_dialog() -> rx.Component:
    o = S.placed
    return rx.dialog.root(
        rx.dialog.content(
            rx.vstack(
                rx.icon("circle-check", size=44, color=rx.color("green", 9)),
                rx.dialog.title("Order ", o["number"], " placed!"),
                rx.text("Thank you. Pick it up at ", o["shop"], rx.cond(o["address"] != "", rx.fragment(", ", o["address"])),
                        ". Payment: ", o["payment"], ".", size="2", color_scheme="gray", text_align="center"),
                align="center", spacing="2", width="100%",
            ),
            rx.box(rx.foreach(S.placed_items, lambda l: rx.hstack(
                rx.text(l["qty"], " × ", l["name"], size="2"), rx.spacer(), rx.text(l["line_total"], size="2"),
                width="100%")), margin_y="1em", width="100%"),
            _total("Total", o["total"], big=True),
            rx.flex(
                rx.link(rx.button("View my orders", variant="soft"), href="/orders"),
                rx.dialog.close(rx.button("Keep shopping")),
                justify="end", spacing="2", margin_top="1.2em",
            ),
            max_width="440px",
        ),
        open=S.placed_open,
        on_open_change=S.set_placed_open,
    )


def _detail_dialog() -> rx.Component:
    d = S.detail
    out = d["status"] == "out"
    return rx.dialog.root(
        rx.dialog.content(
            rx.grid(
                product_image(d["image_url"], "260px", "12px"),
                rx.vstack(
                    rx.text(d["category"], size="1", color_scheme="gray", text_transform="uppercase"),
                    rx.dialog.title(d["name"], margin="0"),
                    status_badge(d["status"], d["status_label"]),
                    rx.text(d["description"], size="2", color_scheme="gray"),
                    rx.hstack(rx.text(d["price_display"], weight="bold", size="6", color=rx.color("accent", 11)),
                              rx.text("per ", d["unit"], size="1", color_scheme="gray"), align="baseline", spacing="1"),
                    rx.text(rx.cond(out, "Out of stock", rx.fragment(d["stock"], " ", d["unit"], " available")), size="2"),
                    rx.hstack(
                        rx.button(rx.icon("shopping-cart", size=15), "Add to cart", disabled=out,
                                  on_click=[S.add_to_cart(d["id"]), S.set_detail_open(False)]),
                        rx.dialog.close(rx.button("Close", variant="soft", color_scheme="gray")),
                        spacing="2", margin_top="0.5em",
                    ),
                    spacing="2", align="start",
                ),
                columns=rx.breakpoints(initial="1", sm="2"), spacing="4",
            ),
            max_width="680px",
        ),
        open=S.detail_open,
        on_open_change=S.set_detail_open,
    )


def _content() -> rx.Component:
    return rx.box(
        _hero(),
        _toolbar(),
        rx.cond(S.load_error != "",
                rx.callout(rx.fragment("The products could not be loaded: ", S.load_error), icon="circle-alert",
                           color_scheme="red", margin_bottom="1em")),
        rx.grid(rx.foreach(S.visible_products, _product_card),
                columns=rx.breakpoints(initial="1", xs="2", md="3", lg="4"), spacing="4"),
        rx.cond((S.visible_products.length() == 0) & (S.load_error == ""),
                rx.center(rx.text("No products match your search.", color_scheme="gray"), padding="3em")),
        # Floating cart button on small screens.
        rx.box(
            rx.button(rx.icon("shopping-cart"), S.cart_count, size="4", radius="full", color_scheme="amber",
                      on_click=S.set_cart_open(True), box_shadow="0 6px 20px rgba(0,0,0,0.25)"),
            position="fixed", bottom="1.2em", right="1.2em", z_index="10", display=["block", "block", "none"],
        ),
        _cart_drawer(),
        _checkout_dialog(),
        _placed_dialog(),
        _detail_dialog(),
    )


def shop_page() -> rx.Component:
    return app_page("shop", _content, S.live_sync, customer_only=True)
