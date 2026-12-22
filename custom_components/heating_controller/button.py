"""Always accessible, including when the hardware climate is unavailable."""
from homeassistant.components.button import ButtonEntity
from .entity import ControllerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([StopButton(entry.runtime_data)])


class StopButton(ControllerEntity, ButtonEntity):
    _attr_icon = "mdi:stop"

    def __init__(self, controller):
        super().__init__(controller, "stop", "Stop heating")

    async def async_press(self):
        await self.controller.set_mode("off")
