"""Maintain the bundled card as a persistent Lovelace module resource."""

import asyncio
import logging
from urllib.parse import urlsplit

from homeassistant.components.lovelace import LOVELACE_DATA, MODE_STORAGE

_LOGGER = logging.getLogger(__name__)
CARD_RESOURCE_PATH = "/heating_controller/frontend/heating-controller-card.js"


def _is_card_resource(item: dict) -> bool:
    """Match only our own relative module URL, with any cache query."""
    if item.get("type") != "module" or not isinstance(item.get("url"), str):
        return False
    try:
        url = urlsplit(item["url"])
    except ValueError:
        return False
    return (
        not url.scheme
        and not url.netloc
        and url.path == CARD_RESOURCE_PATH
        and item["url"].startswith(CARD_RESOURCE_PATH)
    )


class CardResources:
    """Ensure one versioned Lovelace resource per HA run, not per helper."""

    def __init__(self, hass, version: str) -> None:
        self.hass = hass
        self.url = f"{CARD_RESOURCE_PATH}?v={version}"
        self._registered = False
        self._lock = asyncio.Lock()

    async def async_ensure_registered(self) -> None:
        """Register after a successful helper setup; retry on later setups."""
        async with self._lock:
            if self._registered:
                return
            try:
                self._registered = await self._async_register()
            except Exception:
                _LOGGER.warning(
                    "Could not register Heating Controller dashboard resource; "
                    "add %s as a JavaScript module in Dashboard Resources if needed",
                    self.url,
                    exc_info=True,
                )

    async def _async_register(self) -> bool:
        """Use HA's resource collection; never edit YAML or dashboard cards."""
        lovelace = self.hass.data.get(LOVELACE_DATA)
        if lovelace is None:
            _LOGGER.warning("Dashboard resources unavailable; add %s manually", self.url)
            return False
        resources = lovelace.resources
        await resources.async_get_info()
        matches = [item for item in resources.async_items() if _is_card_resource(item)]

        if lovelace.resource_mode != MODE_STORAGE:
            if not any(item["url"] == self.url for item in matches):
                _LOGGER.warning(
                    "Dashboard resources are managed in YAML; configure %s "
                    "as a module in lovelace.resources", self.url
                )
            return True

        # Keep the existing resource ID whenever possible. Do not replace the
        # persistent resource with a global frontend extra-module registration.
        keep = next((item for item in matches if item["url"] == self.url), None)
        if keep is None:
            if matches:
                keep = await resources.async_update_item(
                    matches[0]["id"], {"url": self.url, "res_type": "module"}
                )
            else:
                keep = await resources.async_create_item(
                    {"url": self.url, "res_type": "module"}
                )

        # Only clean exact duplicate relative modules after a replacement is
        # in place. Preserve unrelated, absolute-URL and non-module resources.
        for item in matches:
            if item["id"] == keep["id"]:
                continue
            try:
                await resources.async_delete_item(item["id"])
            except Exception:
                _LOGGER.warning(
                    "Could not remove duplicate Heating Controller resource %s",
                    item["url"],
                    exc_info=True,
                )
        return True
