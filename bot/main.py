"""Entry point for running the supplier WhatsApp bot."""

from __future__ import annotations

import json
import logging
import signal
import sys
import time

from dotenv import load_dotenv
from .config import BotConfig
from .excel_loader import SupplierDirectory
from .green_api import GreenAPIClient
from .sessions import SessionStore
from .supplier_bot import SupplierBot

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def run_bot() -> None:
    load_dotenv()
    setup_logging()
    config = BotConfig.from_env()

    directory = SupplierDirectory(config.excel_path)
    try:
        directory.load()
    except Exception as exc:
        logger.error("Не удалось загрузить Excel: %s", exc)
        raise

    sessions = SessionStore()
    api_client = GreenAPIClient(config.instance_id, config.token)
    bot = SupplierBot(api_client, directory, sessions, config.admin_number)

    should_run = True

    def _handle_exit(signum, frame):  # pragma: no cover - runtime signal hook
        nonlocal should_run
        logger.info("Stopping bot (%s)", signum)
        should_run = False

    signal.signal(signal.SIGINT, _handle_exit)
    signal.signal(signal.SIGTERM, _handle_exit)

    logger.info("Bot started. Polling interval: %ss", config.poll_interval)

    while should_run:
        try:
            notification = api_client.receive_notification()
            if not notification:
                time.sleep(config.poll_interval)
                continue

            logger.debug("Processing notification: %s", json.dumps(notification, ensure_ascii=False))
            bot.handle_notification(notification)
            sessions.clear_expired()
        except KeyboardInterrupt:  # pragma: no cover - handled by signal, fallback
            break
        except Exception:
            logger.exception("Unexpected error in main loop")
            time.sleep(5)

    logger.info("Bot stopped")


if __name__ == "__main__":
    try:
        run_bot()
    except Exception:  # pragma: no cover - propagate error for CLI visibility
        sys.exit(1)
