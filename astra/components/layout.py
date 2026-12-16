"""App shell: admin sidebar layout, customer storefront layout, live-sync ticker
and the page guard wrapper."""

from __future__ import annotations

from typing import Callable

import reflex as rx

from astra.components.ui import NAVY, loading_screen, logo
from astra.state.auth import AuthState

ADMIN_LINKS = [
    ("Dashboard", "layout-dashboard", "/dashboard", "dashboard"),
    ("Inventory", "package", "/inventory", "inventory"),
    ("Categories & suppliers", "tags", "/catalog", "catalog"),
    ("Orders", "receipt", "/orders", "orders"),
    ("Users", "users", "/users", "users"),
    ("Audit trail", "shield-check", "/audit", "audit"),
    ("Shop settings", "settings", "/settings", "settings"),
    ("My account", "circle-user", "/account", "account"),
]
CUSTOMER_LINKS = [
    ("Shop", "store", "/shop", "shop"),
    ("My orders", "receipt", "/orders", "orders"),
    ("My account", "circle-user", "/account", "account"),
]

POLL_MS = 3000   # live refresh: stock and orders update within ~3 seconds of a checkout


def _nav_link(label: str, icon: str, href: str, key: str) -> rx.Component:
    active = AuthState.ready_page == key
    return rx.link(
        rx.hstack(rx.icon(icon, size=18), rx.text(label, size="2"), spacing="3", align="center"),
        href=href,
        underline="none",
        padding="0.55em 0.8em",
        border_radius="8px",
        width="100%",
        color=rx.cond(active, "white", "rgba(255,255,255,0.72)"),
        background=rx.cond(active, "rgba(255,255,255,0.12)", "transparent"),
        _hover={"background": "rgba(255,255,255,0.08)", "color": "white"},
    )


def sidebar() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            logo("38px"),
            rx.box(
                rx.text("ASTRA", weight="bold", size="4", letter_spacing="0.12em", color="white"),
                rx.text("HARDWARE INVENTORY", size="1", color="rgba(255,255,255,0.6)", letter_spacing="0.08em"),
            ),
            align="center",
            spacing="3",
            padding="0.4em 0.4em 1.2em",
        ),
        rx.vstack(*[_nav_link(*link) for link in ADMIN_LINKS], spacing="1", width="100%"),
        rx.spacer(),
        rx.text(f"Live sync every {POLL_MS // 1000}s", size="1", color="rgba(255,255,255,0.45)"),
        background=NAVY,
        width="250px",
        min_width="250px",
        height="100vh",
        position="sticky",
        top="0",
        padding="1.2em 0.9em",
        display=["none", "none", "flex"],
    )


def mobile_menu() -> rx.Component:
    def items(links):
        return [rx.menu.item(rx.hstack(rx.icon(icon, size=16), label), on_click=rx.redirect(href))
                for label, icon, href, _ in links]

    return rx.box(
        rx.menu.root(
            rx.menu.trigger(rx.icon_button(rx.icon("menu"), variant="soft", aria_label="Menu")),
            rx.menu.content(*items(ADMIN_LINKS)),
        ),
        display=["block", "block", "none"],
    )


def topbar() -> rx.Component:
    return rx.flex(
        rx.hstack(mobile_menu(), rx.text("Astra Hardware", weight="medium", color_scheme="gray"), align="center"),
        rx.hstack(
            rx.badge(AuthState.role_label, color_scheme="violet", variant="soft"),
            _user_menu(),
            align="center",
            spacing="3",
        ),
        justify="between",
        align="center",
        padding="0.8em 1.5em",
        border_bottom=f"1px solid {rx.color('gray', 4)}",
        background=rx.color("gray", 1),
        position="sticky",
        top="0",
        z_index="5",
    )


def _user_menu(dark: bool = False) -> rx.Component:
    return rx.menu.root(
        rx.menu.trigger(
            rx.button(rx.avatar(fallback=AuthState.initials, size="1", radius="full",
                                **({"color_scheme": "amber", "variant": "solid"} if dark else {})),
                      rx.text(AuthState.user_name, display=["none", "inline"]),
                      variant="ghost", color_scheme="gray", **({"color": "white"} if dark else {})),
        ),
        rx.menu.content(
            rx.box(rx.text(AuthState.user_email, size="1", color_scheme="gray"), padding="4px 8px"),
            rx.menu.separator(),
            rx.menu.item(rx.hstack(rx.icon("circle-user", size=16), "My account"), on_click=rx.redirect("/account")),
            rx.menu.item(rx.hstack(rx.icon("log-out", size=16), "Sign out"), on_click=AuthState.sign_out, color="red"),
        ),
    )


def _customer_link(label: str, icon: str, href: str, key: str) -> rx.Component:
    active = AuthState.ready_page == key
    return rx.link(
        rx.hstack(rx.icon(icon, size=16), rx.text(label, size="2", weight="medium"), spacing="2", align="center"),
        href=href, underline="none", padding="0.45em 0.8em", border_radius="999px",
        color=rx.cond(active, "white", "rgba(255,255,255,0.75)"),
        background=rx.cond(active, "rgba(255,255,255,0.14)", "transparent"),
        _hover={"background": "rgba(255,255,255,0.1)", "color": "white"},
    )


def customer_bar() -> rx.Component:
    return rx.box(
        rx.flex(
            rx.link(rx.hstack(
                logo("34px"),
                rx.box(rx.text("ASTRA", weight="bold", size="3", letter_spacing="0.12em", color="white"),
                       rx.text("HARDWARE", size="1", color="rgba(255,255,255,0.6)", letter_spacing="0.1em")),
                align="center", spacing="2"), href="/shop", underline="none"),
            rx.hstack(*[_customer_link(*link) for link in CUSTOMER_LINKS], spacing="1",
                      display=["none", "flex"]),
            rx.hstack(
                rx.box(
                    rx.menu.root(
                        rx.menu.trigger(rx.icon_button(rx.icon("menu"), variant="soft", aria_label="Menu")),
                        rx.menu.content(*[rx.menu.item(rx.hstack(rx.icon(i, size=16), label), on_click=rx.redirect(h))
                                          for label, i, h, _ in CUSTOMER_LINKS]),
                    ),
                    display=["block", "none"],
                ),
                _user_menu(dark=True),
                align="center", spacing="2",
            ),
            justify="between", align="center", max_width="1200px", margin="0 auto", gap="3",
        ),
        background=NAVY,
        padding="0.7em 1.25em",
        position="sticky",
        top="0",
        z_index="5",
        box_shadow="0 2px 12px rgba(0,0,0,0.18)",
    )


def _admin_shell(content: Callable[[], rx.Component], poll: rx.EventHandler) -> rx.Component:
    return rx.flex(
        sidebar(),
        rx.box(
            topbar(),
            rx.box(content(), padding=["1em", "1.5em", "2em"], max_width="1300px", margin="0 auto"),
            # Live sync: asks the server every few seconds whether anything changed.
            rx.moment(interval=POLL_MS, on_change=poll, display="none"),
            flex="1",
            min_width="0",
            background=rx.color("gray", 2),
            min_height="100vh",
        ),
    )


def _customer_shell(content: Callable[[], rx.Component], poll: rx.EventHandler) -> rx.Component:
    return rx.box(
        customer_bar(),
        rx.box(content(), padding=["1em", "1.5em", "2em"], max_width="1200px", margin="0 auto"),
        rx.center(rx.text("Astra Hardware · prices and stock update live", size="1", color_scheme="gray"),
                  padding="2em 1em"),
        rx.moment(interval=POLL_MS, on_change=poll, display="none"),
        background=rx.color("gray", 2),
        min_height="100vh",
    )


def app_page(
    page_key: str,
    content: Callable[[], rx.Component],
    poll: rx.EventHandler,
    admin_only: bool = False,
    customer_only: bool = False,
) -> rx.Component:
    """Wrap a page: nothing but a spinner shows until this page's route guard passes.
    Admins get the sidebar layout, customers the storefront layout."""
    allowed = AuthState.ready_page == page_key
    if admin_only:
        return rx.cond(allowed & AuthState.is_admin, _admin_shell(content, poll), loading_screen())
    if customer_only:
        return rx.cond(allowed & AuthState.is_customer, _customer_shell(content, poll), loading_screen())
    return rx.cond(
        allowed,
        rx.cond(AuthState.is_admin, _admin_shell(content, poll), _customer_shell(content, poll)),
        loading_screen(),
    )
