import logging
from dataclasses import dataclass
from itertools import islice

import httpx

logger = logging.getLogger(__name__)

_LOOKUP_URL = "https://api.isthereanydeal.com/lookup/id/shop/61/v1"
_OVERVIEW_URL = "https://api.isthereanydeal.com/games/overview/v2"
_TIMEOUT = 30.0
_BATCH_SIZE = 200
# Steam shop ID on ITAD
_STEAM_SHOP_ID = 61


@dataclass
class PriceInfo:
    app_id: int
    itad_id: str
    current_price: float
    historical_low: float
    discount_pct: int
    game_title: str | None


class ITADAPIError(Exception):
    pass


def _batched(iterable: list, size: int):
    """Yield successive chunks of `size` from a list."""
    it = iter(iterable)
    while chunk := list(islice(it, size)):
        yield chunk


def _lookup_itad_ids(app_ids: list[int], api_key: str) -> dict[int, str]:
    """Convert Steam App IDs to ITAD UUIDs.

    Returns a dict mapping app_id -> itad_uuid for games found in ITAD.
    """
    app_id_map: dict[int, str] = {}

    for batch in _batched(app_ids, _BATCH_SIZE):
        payload = [f"app/{app_id}" for app_id in batch]
        try:
            response = httpx.post(
                _LOOKUP_URL,
                params={"key": api_key},
                json=payload,
                timeout=_TIMEOUT,
            )
        except httpx.RequestError as exc:
            raise ITADAPIError(f"Network error during ITAD lookup: {exc}") from exc

        if response.status_code != 200:
            raise ITADAPIError(
                f"ITAD lookup returned HTTP {response.status_code}: {response.text[:200]}"
            )

        data: dict[str, str | None] = response.json()
        for raw_key, itad_id in data.items():
            if itad_id is not None and raw_key.startswith("app/"):
                try:
                    app_id = int(raw_key.removeprefix("app/"))
                    app_id_map[app_id] = itad_id
                except ValueError:
                    logger.warning("Unexpected ITAD lookup key: %s", raw_key)

    logger.info("Resolved %d/%d App IDs to ITAD UUIDs.", len(app_id_map), len(app_ids))
    return app_id_map


def _fetch_overview(
    itad_ids: list[str],
    itad_to_app: dict[str, int],
    api_key: str,
) -> list[PriceInfo]:
    """Fetch current price and historical low for a list of ITAD UUIDs."""
    results: list[PriceInfo] = []

    for batch in _batched(itad_ids, _BATCH_SIZE):
        try:
            response = httpx.post(
                _OVERVIEW_URL,
                params={"key": api_key, "country": "US"},
                json=batch,
                timeout=_TIMEOUT,
            )
        except httpx.RequestError as exc:
            raise ITADAPIError(f"Network error during ITAD overview: {exc}") from exc

        if response.status_code != 200:
            raise ITADAPIError(
                f"ITAD overview returned HTTP {response.status_code}: {response.text[:200]}"
            )

        data = response.json()
        for entry in data.get("prices", []):
            itad_id: str = entry.get("id", "")
            app_id = itad_to_app.get(itad_id)
            if app_id is None:
                continue

            current = entry.get("current") or {}
            lowest = entry.get("lowest") or {}

            current_price_data = current.get("price") or {}
            lowest_price_data = lowest.get("price") or {}

            current_price: float | None = current_price_data.get("amount")
            historical_low: float | None = lowest_price_data.get("amount")
            discount_pct: int = current.get("cut", 0)

            # Skip entries with missing price data
            if current_price is None or historical_low is None:
                logger.debug("Skipping app_id=%d — missing price data from ITAD.", app_id)
                continue

            game_title: str | None = entry.get("title")

            results.append(
                PriceInfo(
                    app_id=app_id,
                    itad_id=itad_id,
                    current_price=current_price,
                    historical_low=historical_low,
                    discount_pct=discount_pct,
                    game_title=game_title,
                )
            )

    return results


def get_price_info(app_ids: list[int], api_key: str) -> list[PriceInfo]:
    """Fetch current prices and historical lows for a list of Steam App IDs.

    Performs two ITAD API calls:
      1. Lookup: converts App IDs → ITAD UUIDs
      2. Overview: fetches price data for those UUIDs

    Returns a list of PriceInfo for games found and priced on ITAD.
    """
    if not app_ids:
        return []

    app_id_to_itad = _lookup_itad_ids(app_ids, api_key)
    if not app_id_to_itad:
        logger.warning("No ITAD UUIDs resolved — no price data available.")
        return []

    itad_to_app = {v: k for k, v in app_id_to_itad.items()}
    price_infos = _fetch_overview(list(app_id_to_itad.values()), itad_to_app, api_key)

    logger.info("Retrieved price info for %d games.", len(price_infos))
    return price_infos
