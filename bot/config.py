"""Configuration utilities for the Green API WhatsApp bot."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class BotConfig:
    """Stores runtime configuration for the bot."""

    instance_id: str
    token: str
    admin_number: str
    excel_path: str
    poll_interval: float = 2.0

    @classmethod
    def from_env(cls) -> "BotConfig":
        try:
            instance_id = os.environ["GREEN_API_INSTANCE_ID"]
            token = os.environ["GREEN_API_TOKEN"]
            admin_number = os.environ["ADMIN_NUMBER"]
        except KeyError as exc:  # pragma: no cover - env configuration errors are fatal
            missing = ", ".join(sorted({exc.args[0]}))
            raise RuntimeError(
                "Missing required environment variable(s): " + missing
            ) from exc

        excel_path = os.environ.get("EXCEL_PATH", "Таблица_заказчиков_для_бота.xlsx")

        poll_interval = float(os.environ.get("POLL_INTERVAL", 2.0))

        return cls(
            instance_id=instance_id,
            token=token,
            admin_number=_normalize_phone(admin_number),
            excel_path=excel_path,
            poll_interval=poll_interval,
        )


def _normalize_phone(number: str) -> str:
    """Normalize phone number by removing non-digit characters."""

    digits = [ch for ch in number if ch.isdigit()]
    if not digits:
        return number.strip()
    return "".join(digits)


__all__ = ["BotConfig", "_normalize_phone"]
