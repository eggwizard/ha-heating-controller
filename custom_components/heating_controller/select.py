"""Optional fixed-choice controls for voice assistants; no separate policy."""
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .entity import ControllerEntity
from .scheduler import MODES


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities([
        PresetSelect(c),
        MinutesSelect(c, "period", "Cycle period options", (15, 30, 60, 90, 120, 180, 240)),
        MinutesSelect(c, "on_minutes", "Heating time options", (5, 10, 15, 20, 30, 45, 60)),
        MinutesSelect(c, "timer_minutes", "Timer duration options", (30, 60, 90, 120, 240, 360, 480, 600, 720, 1440)),
    ])


class VoiceSelect(ControllerEntity, SelectEntity):
    # Users enable only the controls they want in the entity registry, then
    # expose them through their existing Google Home integration.
    _attr_entity_registry_enabled_default = False


class PresetSelect(VoiceSelect):
    _attr_options = list(MODES)
    _attr_icon = "mdi:radiator"

    def __init__(self, controller):
        super().__init__(controller, "voice_preset", "Heating mode options")

    @property
    def current_option(self):
        return self.controller.program.preset

    async def async_select_option(self, option):
        if option not in self.options:
            raise HomeAssistantError("Unsupported heating mode")
        await self.controller.set_preset(option)


class MinutesSelect(VoiceSelect):
    _attr_icon = "mdi:clock-outline"

    def __init__(self, controller, key, name, choices):
        super().__init__(controller, f"voice_{key}", name)
        self.key, self.choices = key, choices

    def label(self, minutes):
        return f"{minutes / 60:g} h" if self.key == "timer_minutes" else f"{minutes} min"

    def choice_map(self):
        p = self.controller.program
        # Preserve an arbitrary value chosen on the native number control.
        values = set(self.choices) | {getattr(p, self.key)}
        if self.key == "period":
            values = {n for n in values if n >= p.on_minutes}
        elif self.key == "on_minutes":
            values = {n for n in values if n <= p.period}
        return {self.label(n): n for n in sorted(values)}

    @property
    def options(self):
        return list(self.choice_map())

    @property
    def current_option(self):
        return self.label(getattr(self.controller.program, self.key))

    async def async_select_option(self, option):
        choices = self.choice_map()
        if option not in choices:
            raise HomeAssistantError("This duration is not available for the current cycle")
        # Scheduler validation under Controller.change's lock is authoritative
        # even when another client changes the settings concurrently.
        await self.controller.set_minutes(self.key, choices[option])
