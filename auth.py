"""Public pages: sign in, create account, forgot password."""

from __future__ import annotations

import reflex as rx

from astra.components.ui import NAVY, error_box, field, logo
from astra.config import settings
from astra.state.auth import LoginState, ResetState, SignupState


def _shell(*children: rx.Component) -> rx.Component:
    return rx.center(
        rx.card(
            rx.vstack(
                rx.hstack(logo("46px"), rx.box(
                    rx.text("ASTRA", weight="bold", size="5", letter_spacing="0.12em"),
                    rx.text("Hardware Inventory", size="1", color_scheme="gray"),
                ), align="center", spacing="3"),
                *children,
                spacing="4",
                width="100%",
            ),
            size="4",
            width="100%",
            max_width="420px",
            background="white",
            box_shadow="0 20px 50px rgba(0,0,0,0.35)",
        ),
        *([] if settings.supabase_ready else [
            rx.callout("Supabase is not configured yet. Fill in .env (see SETUP.md) and restart.",
                       icon="plug-zap", color_scheme="amber", position="fixed", bottom="1em"),
        ]),
        min_height="100vh",
        padding="1em",
        background=f"linear-gradient(160deg, {NAVY} 0%, #1d3a5f 100%)",
    )


def _code_input(value: rx.Var, on_change) -> rx.Component:
    return rx.input(value=value, on_change=on_change, placeholder="6-digit code", inputmode="numeric",
                    auto_complete="one-time-code", max_length=10, size="3", letter_spacing="0.3em", width="100%")


def login_page() -> rx.Component:
    password_step = rx.form(
        rx.vstack(
            rx.heading("Sign in", size="6"),
            field("Email", rx.input(value=LoginState.email, on_change=LoginState.set_email, type="email",
                                    placeholder="you@example.com", auto_complete="username", size="3", width="100%")),
            field("Password", rx.input(value=LoginState.password, on_change=LoginState.set_password,
                                       type="password", auto_complete="current-password", size="3", width="100%")),
            error_box(LoginState.error),
            rx.button("Sign in", type="submit", loading=LoginState.busy, size="3", width="100%"),
            rx.hstack(
                rx.link("Forgot password?", href="/forgot-password", size="2"),
                rx.link("Create account", href="/signup", size="2"),
                justify="between", width="100%",
            ),
            spacing="3", width="100%",
        ),
        on_submit=LoginState.submit_password,
        width="100%",
    )
    return _shell(password_step)


def signup_page() -> rx.Component:
    form_step = rx.form(
        rx.vstack(
            rx.heading("Create your account", size="6"),
            rx.text("Shop with Astra Hardware: browse products, order online and pick up in store. "
                    "We email you a code to verify your address.", size="2", color_scheme="gray"),
            field("Full name", rx.input(value=SignupState.full_name, on_change=SignupState.set_full_name,
                                        auto_complete="name", size="3", width="100%", max_length=80)),
            field("Email", rx.input(value=SignupState.email, on_change=SignupState.set_email, type="email",
                                    auto_complete="email", size="3", width="100%")),
            field("Password", rx.input(value=SignupState.password, on_change=SignupState.set_password,
                                       type="password", auto_complete="new-password", size="3", width="100%"),
                  "At least 8 characters with letters and numbers."),
            field("Confirm password", rx.input(value=SignupState.confirm, on_change=SignupState.set_confirm,
                                               type="password", auto_complete="new-password", size="3", width="100%")),
            error_box(SignupState.error),
            rx.button("Create account", type="submit", loading=SignupState.busy, size="3", width="100%"),
            rx.hstack(
                rx.link("I already have a code", on_click=SignupState.have_code, size="2", cursor="pointer"),
                rx.link("Back to sign in", href="/login", size="2"),
                justify="between", width="100%",
            ),
            spacing="3", width="100%",
        ),
        on_submit=SignupState.submit,
        width="100%",
    )
    code_step = rx.form(
        rx.vstack(
            rx.heading("Verify your email", size="6"),
            rx.text("Enter the code we emailed to ", rx.text.strong(SignupState.email), ".", size="2", color_scheme="gray"),
            _code_input(SignupState.code, SignupState.set_code),
            error_box(SignupState.error),
            rx.button("Verify email", type="submit", loading=SignupState.busy, size="3", width="100%"),
            rx.hstack(
                rx.link("Back", on_click=SignupState.back, size="2", cursor="pointer"),
                rx.link("Resend code", on_click=SignupState.resend, size="2", cursor="pointer"),
                justify="between", width="100%",
            ),
            spacing="3", width="100%",
        ),
        on_submit=SignupState.verify,
        width="100%",
    )
    return _shell(rx.cond(SignupState.step == "code", code_step, form_step))


def forgot_page() -> rx.Component:
    email_step = rx.form(
        rx.vstack(
            rx.heading("Reset your password", size="6"),
            rx.text("We will email you a code to set a new password.", size="2", color_scheme="gray"),
            field("Email", rx.input(value=ResetState.email, on_change=ResetState.set_email, type="email",
                                    auto_complete="email", size="3", width="100%")),
            error_box(ResetState.error),
            rx.button("Send code", type="submit", loading=ResetState.busy, size="3", width="100%"),
            rx.link("Back to sign in", href="/login", size="2"),
            spacing="3", width="100%",
        ),
        on_submit=ResetState.send_code,
        width="100%",
    )
    code_step = rx.form(
        rx.vstack(
            rx.heading("Choose a new password", size="6"),
            rx.text("Enter the code sent to ", rx.text.strong(ResetState.email), ".", size="2", color_scheme="gray"),
            _code_input(ResetState.code, ResetState.set_code),
            field("New password", rx.input(value=ResetState.password, on_change=ResetState.set_password,
                                           type="password", auto_complete="new-password", size="3", width="100%")),
            field("Confirm new password", rx.input(value=ResetState.confirm, on_change=ResetState.set_confirm,
                                                   type="password", auto_complete="new-password", size="3", width="100%")),
            error_box(ResetState.error),
            rx.button("Save new password", type="submit", loading=ResetState.busy, size="3", width="100%"),
            rx.link("Back", on_click=ResetState.back, size="2", cursor="pointer"),
            spacing="3", width="100%",
        ),
        on_submit=ResetState.save_new_password,
        width="100%",
    )
    return _shell(rx.cond(ResetState.step == "code", code_step, email_step))
