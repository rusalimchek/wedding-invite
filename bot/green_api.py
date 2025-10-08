"""HTTP client wrappers for the Green API."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)


@dataclass
class GreenAPIResponse:
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class GreenAPIClient:
    """Minimal Green API client implementing required endpoints."""

    def __init__(self, instance_id: str, token: str, timeout: int = 30):
        self._base_url = f"https://api.green-api.com/waInstance{instance_id}"
        self._token = token
        self._timeout = timeout

    def receive_notification(self) -> Optional[Dict[str, Any]]:
        url = f"{self._base_url}/ReceiveNotification/{self._token}"
        response = requests.get(url, timeout=self._timeout)
        if response.status_code == 200:
            data = response.json()
            logger.debug("Received notification: %s", data)
            return data
        if response.status_code == 204:
            return None
        logger.error("ReceiveNotification failed (%s): %s", response.status_code, response.text)
        return None

    def delete_notification(self, receipt_id: int) -> None:
        url = f"{self._base_url}/DeleteNotification/{self._token}/{receipt_id}"
        response = requests.delete(url, timeout=self._timeout)
        if response.status_code != 200:
            logger.warning("Failed to delete notification %s: %s", receipt_id, response.text)

    def send_text(self, chat_id: str, message: str) -> None:
        payload = {"chatId": chat_id, "message": message}
        self._post("SendMessage", payload)

    def send_reply_buttons(
        self,
        chat_id: str,
        message: str,
        buttons: List[Dict[str, str]],
        fallback: Optional[str] = None,
    ) -> None:
        payload = {
            "chatId": chat_id,
            "message": message,
            "buttons": buttons,
            "footer": "",
        }
        response = self._post("SendButtons", payload, expect_success=False)
        if not response.success and fallback:
            logger.info("Buttons not supported, sending fallback text")
            self.send_text(chat_id, fallback)

    def _post(self, path_suffix: str, payload: Dict[str, Any], expect_success: bool = True) -> GreenAPIResponse:
        url = f"{self._base_url}/{path_suffix}/{self._token}"
        try:
            response = requests.post(url, json=payload, timeout=self._timeout)
        except requests.RequestException as exc:  # pragma: no cover - network errors
            logger.exception("Request to %s failed", url)
            return GreenAPIResponse(success=False, error=str(exc))

        if response.status_code // 100 == 2:
            logger.debug("POST %s success: %s", path_suffix, response.text)
            if expect_success:
                return GreenAPIResponse(success=True, data=response.json())
            try:
                data = response.json()
            except ValueError:
                data = None
            return GreenAPIResponse(success=True, data=data)

        logger.error("POST %s failed (%s): %s", path_suffix, response.status_code, response.text)
        return GreenAPIResponse(success=False, error=response.text)


__all__ = ["GreenAPIClient"]
