"""Thin async helpers around Supabase Auth (GoTrue) and the database (PostgREST).

Every database call is made *with the signed-in user's access token*, so
Supabase checks the JWT and Row Level Security decides what the user may
read or change. The anon key alone can read nothing (see schema.sql).
"""

from __future__ import annotations

import base64
import json
import ssl
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import certifi
import httpx
from postgrest import AsyncPostgrestClient
from postgrest.exceptions import APIError
from supabase_auth import AsyncGoTrueClient
from supabase_auth.errors import AuthError

from astra.config import settings


# One TLS context for every request: building it reads the CA bundle (~0.25 s),
# which would otherwise happen on every database call and stall the event loop.
_SSL = ssl.create_default_context(cafile=certifi.where())


class BackendNotConfigured(RuntimeError):
    pass


def _check() -> None:
    if not settings.supabase_ready:
        raise BackendNotConfigured(
            "ASTRA is not connected to Supabase yet. Put SUPABASE_URL and SUPABASE_ANON_KEY in the .env file and restart."
        )


def auth_client() -> AsyncGoTrueClient:
    """A fresh, memory-only Auth client (no shared session between users)."""
    _check()
    return AsyncGoTrueClient(
        url=f"{settings.supabase_url}/auth/v1",
        headers={"apikey": settings.supabase_anon_key},
        auto_refresh_token=False,
        persist_session=False,
    )


@asynccontextmanager
async def db(access_token: str) -> AsyncIterator[AsyncPostgrestClient]:
    """Database client acting as the signed-in user."""
    _check()
    headers = {
        "apikey": settings.supabase_anon_key,
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    client = AsyncPostgrestClient(
        f"{settings.supabase_url}/rest/v1",
        headers=headers,
        http_client=httpx.AsyncClient(base_url=f"{settings.supabase_url}/rest/v1", headers=headers,
                                      timeout=20, verify=_SSL),
    )
    try:
        yield client
    finally:
        await client.aclose()


async def rpc(access_token: str, name: str, params: dict[str, Any] | None = None) -> Any:
    async with db(access_token) as client:
        result = await client.rpc(name, params or {}).execute()
        return result.data


IMAGE_BUCKET = "product-images"
IMAGE_TYPES = {b"\x89PNG": ("image/png", "png"), b"\xff\xd8\xff": ("image/jpeg", "jpg"), b"RIFF": ("image/webp", "webp")}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def image_type(data: bytes) -> tuple[str, str] | None:
    """Recognise PNG / JPEG / WebP by their first bytes (not by the file name)."""
    for magic, kind in IMAGE_TYPES.items():
        if data.startswith(magic) and (magic != b"RIFF" or data[8:12] == b"WEBP"):
            return kind
    return None


async def upload_product_image(access_token: str, data: bytes, sku: str) -> str:
    """Upload a product picture to Supabase Storage as the signed-in admin.
    Storage policies allow only admins to upload. Returns the public URL."""
    _check()
    kind = image_type(data)
    if not kind:
        raise ValueError("Use a PNG, JPEG or WebP picture.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("The picture is larger than 5 MB.")
    content_type, ext = kind
    safe_sku = "".join(ch for ch in sku.lower() if ch.isalnum() or ch == "-") or "product"
    path = f"{safe_sku}-{int(time.time() * 1000)}.{ext}"
    async with httpx.AsyncClient(timeout=30, verify=_SSL) as client:
        res = await client.post(
            f"{settings.supabase_url}/storage/v1/object/{IMAGE_BUCKET}/{path}",
            headers={"apikey": settings.supabase_anon_key, "Authorization": f"Bearer {access_token}",
                     "Content-Type": content_type, "x-upsert": "false"},
            content=data,
        )
    if res.status_code >= 300:
        try:
            message = res.json().get("message") or res.text
        except ValueError:
            message = res.text
        if res.status_code in (401, 403) or "row-level security" in message.lower():
            raise PermissionError("Only an admin can upload product pictures.")
        raise RuntimeError(f"Upload failed: {message[:160]}")
    return f"{settings.supabase_url}/storage/v1/object/public/{IMAGE_BUCKET}/{path}"


def token_claims(access_token: str) -> dict[str, Any]:
    """Read (not verify) the JWT payload. Supabase verifies it on every request."""
    try:
        payload = access_token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError):
        return {}


def seconds_left(access_token: str) -> float:
    exp = token_claims(access_token).get("exp")
    return float(exp) - time.time() if exp else -1.0


_FRIENDLY = [
    ("Database error saving new user", "ASTRA could not create this account. Try again or contact the shop."),
    ("Error sending", "ASTRA could not send the email because the mail server (Brevo SMTP) refused it. "
                      "The admin needs to check the SMTP settings in Supabase."),
    ("Invalid login credentials", "Wrong email or password."),
    ("Email not confirmed", "Verify your email first. Use \"Enter verification code\" below."),
    ("Token has expired or is invalid", "That code is wrong or has expired. Request a new one."),
    ("User already registered", "An account with this email already exists. Sign in instead."),
    ("over_email_send_rate_limit", "Too many emails were requested. Wait a minute and try again."),
    ("For security purposes", "Too many requests. Wait a minute and try again."),
    ("Password should be at least", "Use a password with at least 8 characters."),
    ("JWT expired", "Your session expired. Please sign in again."),
    ("New password should be different", "Choose a password different from your current one."),
    ("duplicate key value", "That value is already in use (it must be unique)."),
    ("violates foreign key constraint", "This record is still used elsewhere (for example on orders) and cannot be deleted. Archive it instead."),
    ("violates check constraint", "One of the values is not allowed. Check the form and try again."),
]


def friendly_error(exc: BaseException) -> str:
    """Turn Supabase/PostgREST/network errors into a sentence for a toast."""
    if isinstance(exc, (BackendNotConfigured, ValueError, PermissionError)):
        return str(exc)
    if isinstance(exc, APIError):
        message = exc.message or str(exc)
    elif isinstance(exc, AuthError):
        message = getattr(exc, "message", "") or str(exc)
        code = getattr(exc, "code", "") or ""
        message = f"{message} {code}".strip()
    else:
        message = str(exc) or exc.__class__.__name__
    for needle, text in _FRIENDLY:
        if needle.lower() in message.lower():
            return text
    if "ConnectError" in exc.__class__.__name__ or "connect" in message.lower() and "error" in message.lower():
        return "Cannot reach Supabase. Check the internet connection and SUPABASE_URL."
    return message.split("\n")[0][:240]
