import logging

import httpx

logger = logging.getLogger(__name__)

_WISHLIST_URL = "https://api.steampowered.com/IWishlistService/GetWishlist/v1/"
_TIMEOUT = 30.0


class SteamAPIError(Exception):
    pass


def fetch_wishlist(api_key: str, steam_id: str) -> list[int]:
    """Fetch the user's Steam wishlist and return a list of App IDs.

    Raises:
        SteamAPIError: On non-200 response or unexpected response structure.
    """
    try:
        response = httpx.get(
            _WISHLIST_URL,
            params={"key": api_key, "steamid": steam_id},
            timeout=_TIMEOUT,
        )
    except httpx.RequestError as exc:
        raise SteamAPIError(f"Network error fetching wishlist: {exc}") from exc

    if response.status_code != 200:
        raise SteamAPIError(
            f"Steam API returned HTTP {response.status_code}: {response.text[:200]}"
        )

    data = response.json()
    items = data.get("response", {}).get("items")

    if items is None:
        # Empty wishlist or private profile — both return no items key
        logger.warning(
            "Steam wishlist returned no items. Ensure the wishlist is set to Public."
        )
        return []

    app_ids = [int(item["appid"]) for item in items if "appid" in item]
    logger.info("Fetched %d games from Steam wishlist.", len(app_ids))
    return app_ids
