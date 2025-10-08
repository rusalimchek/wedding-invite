"""Supplier WhatsApp bot logic."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from .config import _normalize_phone
from .excel_loader import SupplierDirectory, SupplierRecord
from .green_api import GreenAPIClient
from .sessions import SessionStore

logger = logging.getLogger(__name__)


class SupplierBot:
    """High level bot controller handling messages and admin commands."""

    def __init__(
        self,
        api_client: GreenAPIClient,
        directory: SupplierDirectory,
        sessions: SessionStore,
        admin_number: str,
    ):
        self.api_client = api_client
        self.directory = directory
        self.sessions = sessions
        self.admin_number = admin_number

    # ------------------- Notification handling -------------------

    def handle_notification(self, notification: Dict[str, Any]) -> None:
        receipt_id = notification.get("receiptId")
        body = notification.get("body", {})
        if not receipt_id or not body:
            return

        try:
            notification_type = body.get("typeWebhook")
            if notification_type == "outgoingMessageStatus":
                if body.get("status") == "quotaExceeded":
                    logger.info("Dropping quotaExceeded notification %s", receipt_id)
                return

            if notification_type not in {"incomingMessageReceived", "incomingMessageButton"}:
                return

            sender_raw = _extract_sender(body)
            if not sender_raw:
                return

            sender = _normalize_phone(sender_raw)

            if sender == self.admin_number:
                self._handle_admin(body)
            else:
                self._handle_supplier(sender, body)
        except Exception:  # pragma: no cover - defensive against unexpected payloads
            logger.exception("Failed to process notification: %s", notification)
        finally:
            try:
                self.api_client.delete_notification(receipt_id)
            except Exception:
                logger.exception("Failed to delete notification %s", receipt_id)

    # ------------------- Admin commands -------------------

    def _handle_admin(self, body: Dict[str, Any]) -> None:
        message_text = _extract_message_text(body) or ""
        if not message_text:
            return

        normalized = message_text.strip().lower()
        logger.info("Admin command received: %s", normalized)

        if normalized == "/обновить":
            self.directory.refresh()
            self.sessions.clear_all()
            self.api_client.send_text(_extract_chat_id(body), "Таблица обновлена.")
        elif normalized == "/ping":
            self.api_client.send_text(_extract_chat_id(body), "Бот на связи.")
        elif normalized == "/help":
            self.api_client.send_text(
                _extract_chat_id(body),
                "Доступные команды: /обновить, /ping, /help",
            )
        else:
            self.api_client.send_text(
                _extract_chat_id(body),
                "Неизвестная команда. Используйте /help",
            )

    # ------------------- Supplier interactions -------------------

    def _handle_supplier(self, sender: str, body: Dict[str, Any]) -> None:
        chat_id = _extract_chat_id(body)
        message_text = _extract_message_text(body)

        records = self.directory.get_records(sender)
        if not records:
            self.api_client.send_text(
                chat_id,
                "Ваш номер не найден в базе. Уточните объект или свяжитесь с менеджером.",
            )
            return

        if not message_text:
            message_text = ""
        normalized_text = message_text.strip().lower()

        if len(records) == 1:
            self.sessions.set_object(sender, records[0].object_name)
            self._respond_for_object(chat_id, records[0], normalized_text, initial=True)
            return

        selected_object = self.sessions.get_object(sender)
        if selected_object:
            record = _find_record(records, selected_object)
            if record:
                self._respond_for_object(chat_id, record, normalized_text)
                return

        # Handle object selection or prompt user
        if normalized_text and _find_record(records, message_text):
            record = _find_record(records, message_text)
            if record:
                self.sessions.set_object(sender, record.object_name)
                self._respond_for_object(chat_id, record, "")
                return

        index_match = _match_object_by_index(records, normalized_text)
        if index_match is not None:
            self.sessions.set_object(sender, index_match.object_name)
            self._respond_for_object(chat_id, index_match, "")
            return

        if normalized_text.startswith("object|"):
            idx = normalized_text.split("|", 1)[1]
            try:
                record = records[int(idx)]
            except (ValueError, IndexError):
                record = None
            if record:
                self.sessions.set_object(sender, record.object_name)
                self._respond_for_object(chat_id, record, "")
                return

        self._prompt_object_selection(chat_id, records)

    def _prompt_object_selection(self, chat_id: str, records: List[SupplierRecord]) -> None:
        message = "Выберите объект:" if records else "Объекты не найдены."
        buttons = [
            {"id": f"object|{idx}", "text": record.object_name or f"Объект {idx + 1}"}
            for idx, record in enumerate(records)
        ]
        fallback = "\n".join(
            ["Выберите объект (ответьте текстом):"]
            + [f"- {record.object_name or f'Объект {idx + 1}'}" for idx, record in enumerate(records)]
        )
        self.api_client.send_reply_buttons(chat_id, message, buttons, fallback)

    def _respond_for_object(
        self,
        chat_id: str,
        record: SupplierRecord,
        normalized_text: str,
        initial: bool = False,
    ) -> None:
        if initial:
            self._send_action_buttons(chat_id)
            return

        if normalized_text.startswith("action|"):
            normalized_text = normalized_text.split("|", 1)[1]

        if normalized_text in {"адрес", "address"}:
            self.api_client.send_text(chat_id, record.address or "Пока не заполнено.")
        elif normalized_text in {"контакт", "contact"}:
            self.api_client.send_text(chat_id, record.contact or "Пока не заполнено.")
        elif normalized_text in {"документы", "documents"}:
            self.api_client.send_text(chat_id, record.comment or "Пока не заполнено.")
        else:
            self._send_action_buttons(chat_id)

    def _send_action_buttons(self, chat_id: str) -> None:
        buttons = [
            {"id": "action|address", "text": "Адрес"},
            {"id": "action|contact", "text": "Контакт"},
            {"id": "action|documents", "text": "Документы"},
        ]
        fallback = "Выберите действие: Адрес / Контакт / Документы"
        self.api_client.send_reply_buttons(chat_id, "Выберите действие:", buttons, fallback)


def _extract_sender(body: Dict[str, Any]) -> Optional[str]:
    sender_data = body.get("senderData", {})
    sender = sender_data.get("sender") or sender_data.get("chatId")
    if not sender:
        return None
    return sender.split("@", 1)[0]


def _extract_chat_id(body: Dict[str, Any]) -> str:
    sender_data = body.get("senderData", {})
    return sender_data.get("chatId") or sender_data.get("sender")


def _extract_message_text(body: Dict[str, Any]) -> Optional[str]:
    message_data = body.get("messageData", {})
    text_message = message_data.get("textMessageData")
    if text_message:
        return text_message.get("textMessage")

    button_message = message_data.get("extendedTextMessageData")
    if button_message:
        return button_message.get("text")

    button_reply = message_data.get("buttonsMessageData")
    if button_reply:
        payload = button_reply.get("selectedButtonId") or button_reply.get("selectedButtonReply")
        if isinstance(payload, str):
            return payload
    return None


def _find_record(records: List[SupplierRecord], object_name: str) -> Optional[SupplierRecord]:
    lowered = object_name.strip().lower()
    for record in records:
        if record.object_name and record.object_name.strip().lower() == lowered:
            return record
    return None


def _match_object_by_index(records: List[SupplierRecord], normalized_text: str) -> Optional[SupplierRecord]:
    if not normalized_text.startswith("объект"):
        return None
    parts = normalized_text.split()
    if len(parts) != 2:
        return None
    try:
        idx = int(parts[1]) - 1
    except ValueError:
        return None
    if 0 <= idx < len(records):
        return records[idx]
    return None


__all__ = ["SupplierBot"]
