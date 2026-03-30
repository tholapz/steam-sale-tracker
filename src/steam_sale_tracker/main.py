import logging
import sqlite3
import time
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler

from .config import Settings, get_settings
from .database import NotificationRecord, init_db, get_notification_record, upsert_notification_record
from .itad_api import PriceInfo, get_price_info
from .notifier import send_notification
from .steam_api import SteamAPIError, fetch_wishlist

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def check_and_notify(settings: Settings, conn: sqlite3.Connection) -> None:
    """Run a single full check: fetch wishlist → prices → compare → notify."""
    logger.info("Starting price check.")

    # Step 1: Fetch wishlist
    try:
        app_ids = fetch_wishlist(settings.steam_web_api_key, settings.steam_id)
    except SteamAPIError as exc:
        logger.error("Failed to fetch Steam wishlist: %s", exc)
        return

    if not app_ids:
        logger.info("Wishlist is empty — nothing to check.")
        return

    # Step 2: Fetch prices from ITAD
    try:
        price_infos: list[PriceInfo] = get_price_info(app_ids, settings.itad_api_key)
    except Exception as exc:
        logger.error("Failed to fetch price info from ITAD: %s", exc)
        return

    # Step 3: Compare and collect alerts
    alerts: list[PriceInfo] = []
    for info in price_infos:
        if info.current_price > info.historical_low:
            continue

        record = get_notification_record(conn, info.app_id)
        already_notified = record is not None and record.last_notified_price == info.current_price

        if already_notified:
            logger.debug(
                "Skipping app_id=%d (%s) — already notified at $%.2f.",
                info.app_id,
                info.game_title,
                info.current_price,
            )
            continue

        logger.info(
            "Alert: %s (app_id=%d) is at $%.2f (historical low: $%.2f).",
            info.game_title or f"App {info.app_id}",
            info.app_id,
            info.current_price,
            info.historical_low,
        )
        alerts.append(info)
        upsert_notification_record(
            conn,
            NotificationRecord(
                app_id=info.app_id,
                last_notified_price=info.current_price,
                historical_low=info.historical_low,
            ),
        )

    # Step 4: Send notification
    if alerts:
        try:
            send_notification(settings, alerts)
        except Exception as exc:
            logger.error("Failed to send Telegram notification: %s", exc)
    else:
        logger.info("No new alerts — no notification sent.")

    logger.info("Price check complete. Checked %d games, %d alert(s).", len(price_infos), len(alerts))


def main() -> None:
    settings = get_settings()
    conn = init_db(settings.db_path)

    logger.info(
        "Steam Sale Tracker starting. Check interval: every %d hour(s).",
        settings.check_interval_hours,
    )

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        check_and_notify,
        trigger="interval",
        hours=settings.check_interval_hours,
        args=[settings, conn],
        next_run_time=datetime.now(),  # Run immediately on startup
        id="price_check",
    )
    scheduler.start()

    try:
        while True:
            time.sleep(60)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down scheduler.")
        scheduler.shutdown()
        conn.close()


if __name__ == "__main__":
    main()
