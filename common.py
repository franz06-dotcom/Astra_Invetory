"""Small helpers shared by the page states."""

from __future__ import annotations

from typing import Any


def peso(value: Any) -> str:
    try:
        return f"₱{float(value):,.2f}"
    except (TypeError, ValueError):
        return "₱0.00"


def to_int(value: Any, field: str, minimum: int = 0, maximum: int = 1_000_000) -> int:
    try:
        number = int(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{field} must be a whole number.") from exc
    if not minimum <= number <= maximum:
        raise ValueError(f"{field} must be between {minimum:,} and {maximum:,}.")
    return number


def to_money(value: Any, field: str, maximum: float = 10_000_000) -> float:
    try:
        number = round(float(str(value).replace(",", "").strip()), 2)
    except ValueError as exc:
        raise ValueError(f"{field} must be a number.") from exc
    if not 0 <= number <= maximum:
        raise ValueError(f"{field} must be between 0 and {maximum:,.0f}.")
    return number


def text(form: dict, key: str, field: str, required: bool = True, max_len: int = 120) -> str:
    value = str(form.get(key, "") or "").strip()
    if required and not value:
        raise ValueError(f"Enter the {field.lower()}.")
    if len(value) > max_len:
        raise ValueError(f"{field} is too long (max {max_len} characters).")
    return value


STATUS_LABEL = {"ok": "In stock", "low": "Low stock", "out": "Out of stock", "over": "Overstock"}
STATUS_COLOR = {"ok": "green", "low": "amber", "out": "red", "over": "blue"}
