import logging

import httpx

from .config import Settings
from .itad_api import PriceInfo

logger = logging.getLogger(__name__)

_TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
_TIMEOUT = 15.0


class TelegramAPIError(Exception):
    pass


def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    special = r"_*[]()~`>#+-=|{}.!"
    return "".join(f"\\{c}" if c in special else c for c in text)


def _build_message(alerts: list[PriceInfo]) -> str:
    """Build a MarkdownV2-formatted Telegram message."""
    count = len(alerts)
    header = _escape_md(f"🎮 Steam Sale Tracker — {count} game{'s' if count > 1 else ''} at historical low!")
    lines = [f"*{header}*\n"]

    for info in alerts:
        title = _escape_md(info.game_title or f"App {info.app_id}")
        current = _escape_md(f"${info.current_price:.2f}")
        low = _escape_md(f"${info.historical_low:.2f}")
        discount = _escape_md(f"{info.discount_pct}% off")
        lines.append(f"• *{title}*")
        lines.append(f"  ~{low}~ → *{current}* \\({discount}\\)")

    return "\n".join(lines)


def send_notification(settings: Settings, alerts: list[PriceInfo]) -> None:
    """Send a Telegram message listing all games at or below historical low.

    Raises:
        TelegramAPIError: If the Telegram API returns a non-200 response.
    """
    if not alerts:
        return

    message = _build_message(alerts)
    url = _TELEGRAM_API.format(token=settings.telegram_bot_token)

    try:
        response = httpx.post(
            url,
            json={
                "chat_id": settings.telegram_chat_id,
                "text": message,
                "parse_mode": "MarkdownV2",
            },
            timeout=_TIMEOUT,
        )
    except httpx.RequestError as exc:
        raise TelegramAPIError(f"Network error sending Telegram message: {exc}") from exc

    if response.status_code != 200:
        raise TelegramAPIError(
            f"Telegram API returned HTTP {response.status_code}: {response.text[:200]}"
        )

    logger.info("Telegram notification sent for %d game(s).", len(alerts))
