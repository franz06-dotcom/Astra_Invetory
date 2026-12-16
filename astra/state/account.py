"""My account: session details and password change (confirmed by an emailed code)."""

from __future__ import annotations

import re

import reflex as rx

from astra.backend.supabase import auth_client, friendly_error, seconds_left
from astra.state.auth import AuthState


class AccountState(AuthState):
    step: str = "idle"           # "idle" | "code"
    error: str = ""
    busy: bool = False
    form_key: int = 0
    token_minutes_left: int = 0

    @rx.event
    async def on_load(self):
        denied = await self._guard("staff", "account")
        if denied:
            return denied
        await self._reload()

    @rx.event
    async def live_sync(self, _tick: str = ""):
        """Called every few seconds by the layout's ticker."""
        return await self._poll()

    async def _reload(self) -> None:
        self.token_minutes_left = max(0, int(seconds_left(self._access_token) // 60))

    @rx.event
    async def send_code(self):
        """Supabase emails a reauthentication code (through Brevo SMTP)."""
        self.busy, self.error = True, ""
        yield
        try:
            await self._token()
            client = auth_client()
            await client.set_session(self._access_token, self._refresh_token)
            await client.reauthenticate()
            self.step = "code"
            self.form_key += 1
            yield rx.toast.success(f"We emailed a confirmation code to {self.user_email}.")
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
        finally:
            self.busy = False

    @rx.event
    def cancel(self):
        self.step, self.error = "idle", ""

    @rx.event
    async def change_password(self, form: dict):
        code = re.sub(r"\D", "", str(form.get("code", "")))
        current = str(form.get("current", ""))
        password = str(form.get("password", ""))
        if not current:
            self.error = "Enter your current password."
            return
        if len(code) < 6:
            self.error = "Enter the code from the email."
            return
        if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            self.error = "Use at least 8 characters with letters and numbers."
            return
        if password != form.get("confirm"):
            self.error = "The passwords do not match."
            return
        self.busy, self.error = True, ""
        yield
        try:
            await self._token()
            # 1) Prove the current password on the server. Supabase only checks the
            #    emailed code on sessions older than 24 h, so this is the always-on check.
            try:
                check = await auth_client().sign_in_with_password(
                    {"email": self.user_email, "password": current})
            except Exception:  # noqa: BLE001
                self.error = "Your current password is wrong."
                return
            try:
                probe = auth_client()
                await probe.set_session(check.session.access_token, check.session.refresh_token)
                await probe.sign_out({"scope": "local"})       # discard the check session
            except Exception:  # noqa: BLE001
                pass
            # 2) Change it, confirmed by the emailed reauthentication code.
            client = auth_client()
            await client.set_session(self._access_token, self._refresh_token)
            await client.update_user({"password": password, "nonce": code})
            # Every other device must sign in again with the new password.
            await client.sign_out({"scope": "others"})
            self.step = "idle"
            yield rx.toast.success("Password changed. Other devices were signed out.")
        except Exception as exc:  # noqa: BLE001
            self.error = friendly_error(exc)
        finally:
            self.busy = False
