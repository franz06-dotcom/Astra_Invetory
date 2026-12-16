"""Reusable presentational pieces (no state logic here)."""

from __future__ import annotations

import reflex as rx

NAVY = "#09182b"


def status_badge(status: rx.Var, label: rx.Var) -> rx.Component:
    """Dynamic stock tag: In stock / Low stock / Out of stock / Overstock."""
    return rx.match(
        status,
        ("out", rx.badge(rx.icon("circle-x", size=12), label, color_scheme="red", variant="soft")),
        ("low", rx.badge(rx.icon("triangle-alert", size=12), label, color_scheme="amber", variant="soft")),
        ("over", rx.badge(rx.icon("package-plus", size=12), label, color_scheme="blue", variant="soft")),
        rx.badge(rx.icon("circle-check", size=12), label, color_scheme="green", variant="soft"),
    )


def order_status_badge(status: rx.Var) -> rx.Component:
    return rx.match(
        status,
        ("voided", rx.badge(rx.icon("ban", size=12), "Cancelled", color_scheme="red", variant="soft")),
        ("pending", rx.badge(rx.icon("clock", size=12), "Pending pickup", color_scheme="amber", variant="soft")),
        rx.badge(rx.icon("circle-check", size=12), "Completed", color_scheme="green", variant="soft"),
    )


def channel_badge(channel: rx.Var) -> rx.Component:
    return rx.cond(
        channel == "online",
        rx.badge(rx.icon("globe", size=12), "Online", color_scheme="cyan", variant="surface"),
        rx.badge(rx.icon("store", size=12), "Counter", color_scheme="gray", variant="surface"),
    )


def product_image(src: rx.Var, height: str = "160px", radius: str = "10px") -> rx.Component:
    """Product picture, or a neutral placeholder when the product has none."""
    return rx.cond(
        src != "",
        rx.image(src=src, alt="", width="100%", height=height, object_fit="cover", border_radius=radius,
                 loading="lazy", background=rx.color("gray", 3)),
        rx.center(rx.icon("package", size=28, color=rx.color("gray", 8)), width="100%", height=height,
                  border_radius=radius, background=rx.color("gray", 3)),
    )


def page_header(title: str, subtitle: str, *actions: rx.Component) -> rx.Component:
    return rx.flex(
        rx.box(
            rx.heading(title, size="7", weight="bold"),
            rx.text(subtitle, color_scheme="gray", size="2"),
        ),
        rx.hstack(*actions, spacing="2", wrap="wrap"),
        justify="between",
        align="end",
        wrap="wrap",
        gap="3",
        width="100%",
        margin_bottom="1.25em",
    )


def card(*children: rx.Component, **props) -> rx.Component:
    return rx.card(*children, width="100%", **props)


def stat_card(icon: str, label: str, value: rx.Var | str, note: str = "", color: str = "blue") -> rx.Component:
    return rx.card(
        rx.hstack(
            rx.center(rx.icon(icon, size=20), width="2.6em", height="2.6em", border_radius="10px",
                      background=rx.color(color, 3), color=rx.color(color, 11)),
            rx.box(
                rx.text(label, size="2", color_scheme="gray"),
                rx.text(value, size="6", weight="bold"),
                rx.cond(note != "", rx.text(note, size="1", color_scheme="gray")),
            ),
            align="center",
            spacing="3",
        ),
        width="100%",
    )


def field(label: str | rx.Var, control: rx.Component, hint: str | rx.Var = "") -> rx.Component:
    return rx.box(
        rx.text(label, size="2", weight="medium", margin_bottom="4px", as_="label", display="block"),
        rx.box(control, width="100%", display="grid"),
        rx.cond(hint != "", rx.text(hint, size="1", color_scheme="gray", margin_top="2px")),
        width="100%",
    )


def error_box(message: rx.Var) -> rx.Component:
    return rx.cond(
        message != "",
        rx.callout(message, icon="circle-alert", color_scheme="red", role="alert", size="1", width="100%"),
    )


def empty_row(columns: int, text: str) -> rx.Component:
    return rx.table.row(rx.table.cell(rx.text(text, color_scheme="gray"), col_span=columns))


def loading_screen() -> rx.Component:
    return rx.center(
        rx.vstack(rx.spinner(size="3"), rx.text("Checking your session…", color_scheme="gray"), align="center"),
        height="70vh",
        width="100%",
    )


def logo(size: str = "40px") -> rx.Component:
    return rx.image(src="/astra-logo.svg", width=size, height="auto", alt="")
