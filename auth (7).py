"""Authentication, session tokens and route guards.

How a session works
-------------------
* Supabase Auth issues two tokens when a user signs in:
    - access token  (JWT, ~1 hour) — sent with every database request; Supabase
      verifies it and Row Level Security uses the user id inside it.
    - refresh token (long-lived, single use) — trades for a new access token.
* The access token lives only in this server-side state (`_access_token`,
  a backend-only var that is never sent to the browser).
* The refresh token is kept in an HttpOnly-style session cookie (`astra_rt`,
  SameSite=Strict, 8 hours) so a reload or a new tab can resume the session.
* Before every guarded page or database call `_ensure_session()` refreshes the
  access token when it is about to expire and signs the user out after
  `ASTRA_IDLE_MINUTES` of inactivity.

Route guards
------------
Every protected page calls `self._guard(need, page)` in its on_load handler, where
need is "admin", "customer" or "staff" (any signed-in account). Until that page's guard passes, the page shows only a
loading screen (`rx.cond(AuthState.ready_page == page ...)`), so restricted UI
never flashes, not even when moving from one page to another.
The database enforces the same rules again with RLS.
"""

from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timezone, timedelta
from typing import Any

import reflex as rx

from astra.backend import brevo
from astra.backend.supabase import auth_client, db, friendly_error, rpc, seconds_left, token_claims
from astra.config import settings

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MANILA = timezone(timedelta(hours=8))
SESSION_COOKIE_AGE = 8 * 60 * 60

HOME_FOR_ROLE = {"admin": "/dashboard", "customer": "/shop"}


def manila_now() -> str:
    return datetime.now(MANILA).strftime("%b %d, %Y %I:%M %p")


def fmt_time(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(MANILA).strftime("%b %d, %Y %I:%M %p")
    except ValueError:
        return value


class AuthState(rx.State):
    """Root state: who is signed in, their tokens, and the guards."""

    # --- session (client-visible parts) --------------------------------------
    session_cookie: str = rx.Cookie(
        "", name="astra_rt", max_age=SESSION_COOKIE_AGE, same_site="strict", secure=settings.secure_cookies
    )
    user_id: str = ""
    user_email: str = ""
    user_name: str = ""
    user_role: str = ""          # "admin" | "customer" | ""
    signed_in_at: str = ""
    token_expires_at: str = ""
    ready_page: str = ""         # which page's guard has passed (no flash of restricted UI)

    # --- session (server-only; never sent to the browser) ---------------------
    _access_token: str = ""
    _refresh_token: str = ""
    _last_activity: float = 0.0
    _sync_version: int = -1
    _last_order_id: int = -1

    # --- computed -------------------------------------------------------------
    @rx.var
    def is_authenticated(self) -> bool:
        return self.user_role != ""

    @rx.var
    def is_admin(self) -> bool:
        return self.user_role == "admin"

    @rx.var
    def is_customer(self) -> bool:
        return self.user_role == "customer"

    @rx.var
    def role_label(self) -> str:
        return {"admin": "Admin", "customer": "Customer"}.get(self.user_role, "")

    @rx.var
    def initials(self) -> str:
        parts = [p for p in self.user_name.split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    @rx.var
    def idle_minutes(self) -> int:
        return settings.idle_minutes

    # --- session helpers ------------------------------------------------------
    def _touch(self) -> None:
        self._last_activity = time.time()

    def _store_session(self, session: Any) -> None:
        self._access_token = session.access_token
        self._refresh_token = session.refresh_token
        self.session_cookie = session.refresh_token
        exp = token_claims(session.access_token).get("exp")
        self.token_expires_at = (
            datetime.fromtimestamp(exp, MANILA).strftime("%I:%M:%S %p") if exp else ""
        )

    def _clear_session(self) -> None:
        self._access_token = ""
        self._refresh_token = ""
        self.session_cookie = ""
        self.user_id = self.user_email = self.user_name = self.user_role = ""
        self.signed_in_at = self.token_expires_at = ""
        self.ready_page = ""
        self._sync_version = -1
        self._last_order_id = -1

    async def _load_profile(self) -> bool:
        claims = token_claims(self._access_token)
        uid = claims.get("sub", "")
        async with db(self._access_token) as client:
            res = await client.table("profiles").select("id,email,full_name,role,active").eq("id", uid).execute()
        rows = res.data or []
        if not rows or not rows[0].get("active"):
            return False
        row = rows[0]
        self.user_id, self.user_email = row["id"], row["email"]
        self.user_name, self.user_role = row["full_name"], row["role"]
        return True

    async def _ensure_session(self) -> str:
        """Returns "" when the session is valid, otherwise a reason to show on the login page."""
        if self._access_token and self._last_activity and time.time() - self._last_activity > settings.idle_minutes * 60:
            await self._revoke(scope="local")
            self._clear_session()
            return "idle"
        if self._access_token and seconds_left(self._access_token) > 90:
            return ""
        # This tab's own refresh token first (so two users in two tabs never swap
        # identities), then the cookie (used after a reload or in a new tab).
        candidates = [t for t in (self._refresh_token, self.session_cookie) if t]
        if not candidates:
            self._clear_session()
            return "signin"
        for token in dict.fromkeys(candidates):
            try:
                res = await auth_client().refresh_session(token)
            except Exception:  # noqa: BLE001 - expired/rotated token, try the next one
                continue
            if res and res.session:
                self._store_session(res.session)
                try:
                    if not await self._load_profile():
                        self._clear_session()
                        return "inactive"
                except Exception:  # noqa: BLE001
                    self._clear_session()
                    return "signin"
                if not self._last_activity:
                    self._touch()
                return ""
        self._clear_session()
        return "expired"

    def _login_redirect(self, reason: str) -> list:
        messages = {
            "idle": f"You were signed out after {settings.idle_minutes} minutes without activity.",
            "expired": "Your session expired. Please sign in again.",
            "inactive": "This account is inactive. Contact the shop admin.",
        }
        events: list = [rx.redirect("/login", replace=True)]
        if reason in messages:
            events.append(rx.toast.warning(messages[reason]))
        return events

    async def _guard(self, need: str, page: str = "") -> list | None:
        """Route guard. need = "staff" (any active account), "admin" or "customer". None means allowed."""
        self.ready_page = ""
        reason = await self._ensure_session()
        if reason:
            return self._login_redirect(reason)
        if need in ("admin", "customer") and self.user_role != need:
            message = "That page is for admins only." if need == "admin" else "The shop is for customer accounts."
            return [rx.redirect(HOME_FOR_ROLE.get(self.user_role, "/login"), replace=True),
                    rx.toast.error(message)]
        self._touch()
        self._sync_version = -1
        self.ready_page = page
        return None

    async def _token(self) -> str:
        """Valid access token for a database call made by a user action."""
        reason = await self._ensure_session()
        if reason:
            raise PermissionError("Your session ended. Please sign in again.")
        self._touch()
        return self._access_token

    async def _revoke(self, scope: str = "local") -> None:
        if not (self._access_token and self._refresh_token):
            return
        try:
            client = auth_client()
            await client.set_session(self._access_token, self._refresh_token)
            await client.sign_out({"scope": scope})
        except Exception:  # noqa: BLE001 - token may already be gone
            pass

    # --- page events ----------------------------------------------------------
    @rx.event
    async def route_home(self):
        """`/` sends people to the right start page for their role."""
        reason = await self._ensure_session()
        if reason:
            return rx.redirect("/login", replace=True)
        return rx.redirect(HOME_FOR_ROLE.get(self.user_role, "/login"), replace=True)

    @rx.event
    async def guard_guest(self):
        """Login/sign-up pages: already signed in -> go home."""
        if self._access_token or self.session_cookie:
            reason = await self._ensure_session()
            if not reason:
                return rx.redirect(HOME_FOR_ROLE.get(self.user_role, "/"), replace=True)


    @rx.event
    async def sign_out(self):
        await self._revoke(scope="local")
        self._clear_session()
        return [rx.redirect("/login", replace=True), rx.toast.info("You are signed out.")]

    @rx.event
    async def sign_out_everywhere(self):
        await self._revoke(scope="global")
        self._clear_session()
        return [rx.redirect("/login", replace=True), rx.toast.info("Signed out on every device.")]

    # --- live sync (called every few seconds by rx.moment in the layout) ------
    async def _reload(self) -> bool | None:
        """Re-read page data. Return False if the read failed and needs retrying."""

    async def _poll(self):
        """Live sync. Each page state exposes this as its own `live_sync` event
        (a handler defined here would run on AuthState, not on the page's state)."""
        if not self._access_token:
            return
        reason = await self._ensure_session()
        if reason:
            return self._login_redirect(reason)
        try:
            version = int(await rpc(self._access_token, "sync_version") or 0)
        except Exception:  # noqa: BLE001 - offline for a moment; try next tick
            return
        if version == self._sync_version:
            return
        # The first poll must reload too: a write can land after route load
        # but before the first version check.
        try:
            if await self._reload() is False:
                return
            events = (
                await self._new_order_toasts(self._last_order_id < 0)
                if self.user_role == "admin" else []
            )
        except Exception:  # noqa: BLE001 - keep the old version so the next tick retries
            return
        self._sync_version = version
        return events or None

    async def _new_order_toasts(self, first: bool) -> list:
        async with db(self._access_token) as client:
            res = await (client.table("orders").select("id,number,cashier_id,customer,channel,total")
                         .order("id", desc=True).limit(5).execute())
        rows = res.data or []
        newest = rows[0]["id"] if rows else 0
        events = []
        if not first and self._last_order_id >= 0:
            for row in reversed(rows):
                if row["id"] > self._last_order_id and row["cashier_id"] != self.user_id:
                    kind = "New online order" if row["channel"] == "online" else "New order"
                    events.append(rx.toast.info(
                        f"{kind} {row['number']} from {row['customer']} · ₱{float(row['total']):,.2f}",
                        duration=6000))
        self._last_order_id = newest
        return events


class LoginState(AuthState):
    """Sign-in form: email + password, checked by Supabase Auth (bcrypt hash)."""

    email: str = ""
    password: str = ""
    busy: bool = False
    error: str = ""

    @rx.event
    def set_email(self, value: str):
        self.email = value

    @rx.event
    def set_password(self, value: str):
        self.password = value

    @rx.event
    async def submit_password(self, _form: dict | None = None):
        email = self.email.strip().lower()
        if not EMAIL_RE.match(email) or not self.password:
            self.error = "Enter your email and password."
            return
        self.busy, self.error = True, ""
        yield
        try:
            res = await auth_client().sign_in_with_password({"email": email, "password": self.password})
            self.password = ""
            async for event in self._finish(res.session):
                yield event
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
        finally:
            self.busy = False

    async def _finish(self, session: Any):
        """Common end of every successful sign-in."""
        self._store_session(session)
        try:
            profile = await rpc(self._access_token, "touch_sign_in")
        except Exception as exc:  # noqa: BLE001
            self._clear_session()
            self.error = friendly_error(exc)
            return
        self.user_id, self.user_email = profile["id"], profile["email"]
        self.user_name, self.user_role = profile["full_name"], profile["role"]
        self.signed_in_at = manila_now()
        self._touch()
        self.error = ""
        if settings.sign_in_alerts:
            agent = ""
            try:
                agent = self.router.headers.user_agent
            except AttributeError:
                pass
            asyncio.create_task(brevo.sign_in_alert(self.user_email, self.user_name, self.signed_in_at, agent))
        yield rx.redirect(HOME_FOR_ROLE.get(self.user_role, "/"), replace=True)
        yield rx.toast.success(f"Welcome, {self.user_name.split(' ')[0]}!")


class SignupState(AuthState):
    """Create an account. The very first account becomes the admin, invited emails
    become admins, everyone else is a customer. The email is verified with a code."""

    full_name: str = ""
    email: str = ""
    password: str = ""
    confirm: str = ""
    code: str = ""
    step: str = "form"           # "form" | "code"
    busy: bool = False
    error: str = ""

    @rx.event
    def set_full_name(self, value: str):
        self.full_name = value

    @rx.event
    def set_email(self, value: str):
        self.email = value

    @rx.event
    def set_password(self, value: str):
        self.password = value

    @rx.event
    def set_confirm(self, value: str):
        self.confirm = value

    @rx.event
    def set_code(self, value: str):
        self.code = re.sub(r"\D", "", value)[:10]

    @rx.event
    def have_code(self):
        if not EMAIL_RE.match(self.email.strip()):
            self.error = "Enter your email first, then the code."
            return
        self.step, self.error = "code", ""

    @rx.event
    def back(self):
        self.step, self.error = "form", ""

    @rx.event
    async def submit(self, _form: dict | None = None):
        email = self.email.strip().lower()
        if not EMAIL_RE.match(email):
            self.error = "Enter a valid email address."
            return
        if len(self.password) < 8 or not re.search(r"[A-Za-z]", self.password) or not re.search(r"\d", self.password):
            self.error = "Use at least 8 characters with letters and numbers."
            return
        if self.password != self.confirm:
            self.error = "The passwords do not match."
            return
        self.busy, self.error = True, ""
        yield
        try:
            await auth_client().sign_up({
                "email": email, "password": self.password,
                "options": {"data": {"full_name": self.full_name.strip()[:80]}},
            })
            self.password = self.confirm = ""
            self.step = "code"
            yield rx.toast.success(f"We emailed a verification code to {email}.")
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
        finally:
            self.busy = False

    @rx.event
    async def verify(self, _form: dict | None = None):
        if len(self.code) < 6:
            self.error = "Enter the code from the email."
            return
        self.busy, self.error = True, ""
        yield
        try:
            await auth_client().verify_otp({"email": self.email.strip().lower(), "token": self.code, "type": "signup"})
            self.step, self.code = "form", ""
            yield rx.redirect("/login", replace=True)
            yield rx.toast.success("Email verified. You can sign in now.")
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
        finally:
            self.busy = False

    @rx.event
    async def resend(self):
        try:
            await auth_client().resend({"type": "signup", "email": self.email.strip().lower()})
            return rx.toast.success("A new code is on its way.")
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)


class ResetState(AuthState):
    """Forgot password: emailed code (via Brevo SMTP) + new password."""

    email: str = ""
    code: str = ""
    password: str = ""
    confirm: str = ""
    step: str = "email"          # "email" | "code"
    busy: bool = False
    error: str = ""

    @rx.event
    def set_email(self, value: str):
        self.email = value

    @rx.event
    def set_code(self, value: str):
        self.code = re.sub(r"\D", "", value)[:10]

    @rx.event
    def set_password(self, value: str):
        self.password = value

    @rx.event
    def set_confirm(self, value: str):
        self.confirm = value

    @rx.event
    def back(self):
        self.step, self.error = "email", ""

    @rx.event
    async def send_code(self, _form: dict | None = None):
        email = self.email.strip().lower()
        if not EMAIL_RE.match(email):
            self.error = "Enter a valid email address."
            return
        self.busy, self.error = True, ""
        yield
        try:
            await auth_client().reset_password_for_email(email)
            self.step = "code"
            yield rx.toast.success("If that email has an account, a reset code is on its way.")
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
        finally:
            self.busy = False

    @rx.event
    async def save_new_password(self, _form: dict | None = None):
        if len(self.code) < 6:
            self.error = "Enter the code from the email."
            return
        if len(self.password) < 8 or not re.search(r"[A-Za-z]", self.password) or not re.search(r"\d", self.password):
            self.error = "Use at least 8 characters with letters and numbers."
            return
        if self.password != self.confirm:
            self.error = "The passwords do not match."
            return
        self.busy, self.error = True, ""
        yield
        try:
            client = auth_client()
            await client.verify_otp({"email": self.email.strip().lower(), "token": self.code, "type": "recovery"})
            await client.update_user({"password": self.password})
            await client.sign_out({"scope": "global"})      # end every old session
            self.password = self.confirm = self.code = ""
            self.step = "email"
            yield rx.redirect("/login", replace=True)
            yield rx.toast.success("Password changed. Sign in with your new password.")
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
        finally:
            self.busy = False
