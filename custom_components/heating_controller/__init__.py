"""A virtual heating controller over an existing Home Assistant climate."""
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from .const import PLATFORMS
from .controller import Controller
from .presentation import ICON_RESOURCE_PATH

CARD_RESOURCE_PATH = "/heating_controller/frontend/heating-controller-card.js"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve bundled static assets; user opts into loading the dashboard card."""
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
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    controller = Controller(hass, entry)
    await controller.load()
    entry.runtime_data = controller
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    controller.start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.close()
    return True
