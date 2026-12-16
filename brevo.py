"""Brevo transactional email (security alerts, low-stock alerts).

Sign-up codes, sign-in codes and password-reset codes are emailed by
Supabase Auth through Brevo SMTP (configured in the Supabase dashboard).
This module covers the extra emails the app itself sends through the
Brevo HTTP API. Failures never break the user's action; they are logged.
"""

from __future__ import annotations

import html
import logging

import httpx

from astra.config import settings

log = logging.getLogger("astra.brevo")
_API = "https://api.brevo.com/v3/smtp/email"


async def send_email(to_email: str, to_name: str, subject: str, body_html: str) -> bool:
    if not settings.brevo_ready or not to_email:
        log.info("Brevo not configured; skipped email %r to %s", subject, to_email)
        return False
    payload = {
        "sender": {"email": settings.brevo_sender_email, "name": settings.brevo_sender_name},
        "to": [{"email": to_email, "name": to_name or to_email}],
        "subject": subject,
        "htmlContent": _wrap(subject, body_html),
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                _API, json=payload, headers={"api-key": settings.brevo_api_key, "accept": "application/json"}
            )
        if response.status_code >= 300:
            log.warning("Brevo refused email %r: %s %s", subject, response.status_code, response.text[:300])
            return False
        return True
    except httpx.HTTPError as exc:
        log.warning("Brevo email %r failed: %s", subject, exc)
        return False


def _wrap(title: str, inner: str) -> str:
    return f"""<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#0f172a">
  <div style="background:#09182b;color:#fff;padding:16px 20px;border-radius:10px 10px 0 0">
    <strong style="letter-spacing:.08em">ASTRA</strong> <span style="opacity:.7">Hardware Inventory</span></div>
  <div style="border:1px solid #e2e8f0;border-top:0;padding:20px;border-radius:0 0 10px 10px">
    <h2 style="margin-top:0;font-size:18px">{html.escape(title)}</h2>{inner}
    <p style="color:#64748b;font-size:12px;margin-top:24px">This is an automatic message from ASTRA.</p></div></div>"""


async def sign_in_alert(email: str, name: str, when: str, user_agent: str) -> bool:
    body = (
        f"<p>Hi {html.escape(name)},</p><p>Your ASTRA account was just signed in.</p>"
        f"<p><b>Time:</b> {html.escape(when)}<br><b>Browser:</b> {html.escape(user_agent[:160] or 'Unknown')}</p>"
        "<p>If this was not you, change your password now (Account → Change password) and tell the shop admin.</p>"
    )
    return await send_email(email, name, "New sign-in to your ASTRA account", body)


async def low_stock_alert(to_email: str, items: list[dict], order_number: str) -> bool:
    rows = "".join(
        f"<tr><td style='padding:4px 8px'>{html.escape(str(i.get('sku')))}</td>"
        f"<td style='padding:4px 8px'>{html.escape(str(i.get('name')))}</td>"
        f"<td style='padding:4px 8px;text-align:right'>{int(i.get('stock', 0))}</td>"
        f"<td style='padding:4px 8px;text-align:right'>{int(i.get('reorder_level', 0))}</td></tr>"
        for i in items
    )
    body = (
        f"<p>Order <b>{html.escape(order_number)}</b> brought these products to their reorder level:</p>"
        "<table style='border-collapse:collapse;font-size:14px'><tr style='background:#f1f5f9'>"
        "<th style='padding:4px 8px;text-align:left'>SKU</th><th style='padding:4px 8px;text-align:left'>Product</th>"
        "<th style='padding:4px 8px'>On hand</th><th style='padding:4px 8px'>Reorder at</th></tr>"
        f"{rows}</table>"
    )
    return await send_email(to_email, "Shop admin", "Low stock alert", body)
