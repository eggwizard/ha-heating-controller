"""A virtual heating controller over an existing Home Assistant climate."""
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.loader import async_get_integration
from .card_resources import CARD_RESOURCE_PATH, CardResources
from .const import DOMAIN, PLATFORMS
from .controller import Controller
from .presentation import ICON_RESOURCE_PATH


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve bundled static assets once per HA run."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(
            ICON_RESOURCE_PATH,
            str(Path(__file__).parent / "state_icons"),
            True,
        ),
        StaticPathConfig(
            CARD_RESOURCE_PATH,
            str(Path(__file__).parent / "frontend" / "heating-controller-card.js"),
            False,
        ),
    ])
    integration = await async_get_integration(hass, DOMAIN)
    hass.data[DOMAIN] = CardResources(hass, str(integration.version))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    controller = Controller(hass, entry)
    await controller.load()
    entry.runtime_data = controller
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    controller.start()
    await hass.data[DOMAIN].async_acquire(entry.entry_id)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.close()
    await hass.data[DOMAIN].async_release(entry.entry_id)
    return True
