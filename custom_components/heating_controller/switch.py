from homeassistant.components.switch import SwitchEntity
from .entity import ControllerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([TimerSwitch(entry.runtime_data)])


class TimerSwitch(ControllerEntity, SwitchEntity):
    _attr_icon = "mdi:timer-outline"

    def __init__(self, controller):
        super().__init__(controller, "timer", "Shutdown timer")

    @property
    def is_on(self):
        return self.controller.program.deadline is not None

    async def async_turn_on(self, **kwargs):
        await self.controller.timer(True)

    async def async_turn_off(self, **kwargs):
        await self.controller.timer(False)
