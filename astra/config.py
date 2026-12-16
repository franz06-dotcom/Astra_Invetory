"""Server-side settings, read from the `.env` file next to rxconfig.py.

Nothing here is ever sent to the browser. Copy `.env.example` to `.env`
and fill in your own Supabase and Brevo values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def _load_env_file(path: Path) -> None:
    """Minimal .env reader (KEY=value lines, # comments). Real env vars win."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if value[:1] in {'"', "'"} and value.count(value[0]) >= 2:
            value = value[1:value.index(value[0], 1)]       # quoted: keep everything inside
        else:
            value = value.split(" #", 1)[0].split("\t#", 1)[0].strip()   # drop inline comment
        os.environ.setdefault(key.strip(), value)


_load_env_file(_ENV_FILE)


def _flag(name: str, default: bool) -> bool:
    return os.environ.get(name, "on" if default else "off").strip().lower() in {"1", "on", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_anon_key: str
    brevo_api_key: str
    brevo_sender_email: str
    brevo_sender_name: str
    sign_in_alerts: bool        # email the user after every successful sign-in
    idle_minutes: int           # sign out after this many minutes without activity
    secure_cookies: bool        # set on when the site is served over HTTPS

    @property
    def supabase_ready(self) -> bool:
        return bool(self.supabase_url and self.supabase_anon_key) and "YOUR-PROJECT" not in self.supabase_url

    @property
    def brevo_ready(self) -> bool:
        return bool(self.brevo_api_key and self.brevo_sender_email)


settings = Settings(
    supabase_url=os.environ.get("SUPABASE_URL", "").rstrip("/"),
    supabase_anon_key=os.environ.get("SUPABASE_ANON_KEY", ""),
    brevo_api_key=os.environ.get("BREVO_API_KEY", ""),
    brevo_sender_email=os.environ.get("BREVO_SENDER_EMAIL", ""),
    brevo_sender_name=os.environ.get("BREVO_SENDER_NAME", "ASTRA Hardware"),
    sign_in_alerts=_flag("ASTRA_SIGN_IN_ALERTS", True),
    idle_minutes=max(1, int(os.environ.get("ASTRA_IDLE_MINUTES", "30") or 30)),
    secure_cookies=_flag("ASTRA_SECURE_COOKIES", False),
)
