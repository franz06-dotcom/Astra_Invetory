"""My account: profile, session token details, password change, sign out."""

from __future__ import annotations

import reflex as rx

from astra.components.layout import app_page
from astra.components.ui import card, error_box, field, page_header
from astra.state.account import AccountState as A


def _info(label: str, value) -> rx.Component:
    return rx.hstack(rx.text(label, size="2", color_scheme="gray", min_width="170px"), rx.text(value, size="2", weight="medium"),
                     width="100%")


def _content() -> rx.Component:
    return rx.box(
        page_header("My account", "Your profile, session and password."),
        rx.grid(
            card(
                rx.heading("Profile", size="4", margin_bottom="0.6em"),
                rx.vstack(_info("Name", A.user_name), _info("Email", A.user_email), _info("Role", A.role_label), spacing="2"),
            ),
            card(
                rx.heading("Session", size="4", margin_bottom="0.6em"),
                rx.vstack(
                    _info("Signed in", rx.cond(A.signed_in_at != "", A.signed_in_at, "Restored from session cookie")),
                    _info("Access token valid until", A.token_expires_at),
                    _info("Minutes left on token", A.token_minutes_left),
                    _info("Idle sign-out after", rx.text(A.idle_minutes, " minutes")),
                    rx.text("The access token renews automatically while you work. The refresh token is kept in a "
                            "SameSite=Strict cookie for 8 hours.", size="1", color_scheme="gray"),
                    rx.hstack(
                        rx.button(rx.icon("log-out"), "Sign out", variant="soft", on_click=A.sign_out),
                        rx.button(rx.icon("monitor-x"), "Sign out on all devices", variant="soft", color_scheme="red",
                                  on_click=A.sign_out_everywhere),
                        wrap="wrap", spacing="2",
                    ),
                    spacing="2",
                ),
            ),
            columns=rx.breakpoints(initial="1", md="2"),
            spacing="3",
            margin_bottom="1em",
        ),
        card(
            rx.heading("Change password", size="4"),
            rx.text("For security we first email you a confirmation code (sent through Brevo).", size="2",
                    color_scheme="gray", margin_bottom="0.8em"),
            rx.cond(
                A.step == "code",
                rx.form(rx.vstack(
                    field("Current password", rx.input(name="current", type="password", auto_complete="current-password",
                                                       required=True)),
                    field("Code from the email", rx.input(name="code", inputmode="numeric", auto_complete="one-time-code",
                                                          max_length=10, required=True)),
                    field("New password", rx.input(name="password", type="password", auto_complete="new-password", required=True),
                          "At least 8 characters with letters and numbers."),
                    field("Confirm new password", rx.input(name="confirm", type="password", auto_complete="new-password",
                                                           required=True)),
                    error_box(A.error),
                    rx.hstack(rx.button("Save new password", type="submit", loading=A.busy),
                              rx.button("Cancel", variant="soft", color_scheme="gray", type="button", on_click=A.cancel)),
                    spacing="3", max_width="420px"), on_submit=A.change_password, key=A.form_key),
                rx.vstack(error_box(A.error),
                          rx.button(rx.icon("mail"), "Email me a code", on_click=A.send_code, loading=A.busy)),
            ),
        ),
    )


def account_page() -> rx.Component:
    return app_page("account", _content, A.live_sync)
