"""Manage the bundled dashboard module, independently of heating control."""

import asyncio
import logging
from urllib.parse import urlsplit

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.lovelace import LOVELACE_DATA, MODE_STORAGE

_LOGGER = logging.getLogger(__name__)
CARD_RESOURCE_PATH = "/heating_controller/frontend/heating-controller-card.js"


def _is_legacy_resource(item: dict) -> bool:
    """Match only our own relative module URL, with any old cache query."""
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
    """Register one versioned module while at least one helper is loaded."""

    def __init__(self, hass, version: str) -> None:
        self.hass = hass
        self.url = f"{CARD_RESOURCE_PATH}?v={version}"
        self._entries: set[str] = set()
        self._registered = False
        self._lock = asyncio.Lock()

    async def async_acquire(self, entry_id: str) -> None:
        """Register on the first successful helper setup."""
        async with self._lock:
            if not self._entries:
                try:
                    await self._async_register()
                except Exception:
                    _LOGGER.warning(
                        "Could not register Heating Controller dashboard module",
                        exc_info=True,
                    )
            self._entries.add(entry_id)

    async def async_release(self, entry_id: str) -> None:
        """Remove only our registration when the last helper unloads."""
        async with self._lock:
            self._entries.discard(entry_id)
            if not self._entries and self._registered:
                try:
                    remove_extra_js_url(self.hass, self.url)
                except Exception:
                    _LOGGER.warning("Could not unregister dashboard module", exc_info=True)
                else:
                    self._registered = False

    async def _async_register(self) -> None:
        """Migrate UI-managed legacy resources without editing dashboards/YAML."""
        lovelace = self.hass.data.get(LOVELACE_DATA)
        legacy = []
        if lovelace is not None:
            try:
                # The storage collection is lazy-loaded by HA.
                await lovelace.resources.async_get_info()
                legacy = [
                    item for item in lovelace.resources.async_items()
                    if _is_legacy_resource(item)
                ]
            except Exception:
                # A frontend migration issue must never stop heating control.
                _LOGGER.warning("Could not inspect legacy card resources", exc_info=True)

            if legacy and lovelace.resource_mode != MODE_STORAGE:
                _LOGGER.warning(
                    "Heating Controller card is already listed in YAML resources; "
                    "remove that entry and restart to enable automatic versioned loading"
                )
                return

        # Register first so the previous resource is not removed without a replacement.
        add_extra_js_url(self.hass, self.url)
        self._registered = True
        for item in legacy:
            try:
                await lovelace.resources.async_delete_item(item["id"])
            except Exception:
                _LOGGER.warning(
                    "Could not migrate legacy Heating Controller resource %s; "
                    "remove it manually after checking the card",
                    item.get("url"),
                    exc_info=True,
                )
