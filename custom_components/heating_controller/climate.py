"""Virtual climate: user intent distinct from source HVAC mode."""
import time

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACMode, HVACAction
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.helpers import entity_registry as er
from .const import DOMAIN
from .entity import ControllerEntity
from .controller import numeric
from .presentation import state_picture


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([VirtualClimate(entry.runtime_data)])


class VirtualClimate(ControllerEntity, ClimateEntity):
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_preset_modes = ["normal", "cyclic"]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, controller):
        super().__init__(controller, "climate", None)
        self._attr_temperature_unit = controller.hass.config.units.temperature_unit

    @property
    def available(self):
        return self.controller.available

    @property
    def hvac_mode(self):
        return HVACMode(self.controller.display_mode)

    @property
    def preset_mode(self):
        return self.controller.program.preset

    @property
    def current_temperature(self):
        return numeric(self.controller.attribute("current_temperature"))

    @property
    def target_temperature(self):
        c = self.controller
        if c.program.mode is None and c.actual == "heat":
            return numeric(c.attribute("temperature"), c.target)
        return c.target

    @property
    def min_temp(self):
        return self.controller.min_temp

    @property
    def max_temp(self):
        return self.controller.max_temp

    @property
    def target_temperature_step(self):
        return self.controller.temp_step

    @property
    def hvac_action(self):
        c = self.controller
        if not c.available:
            return None
        if c.actual == "off":
            return HVACAction.OFF if c.display_mode == "off" else HVACAction.IDLE
        value = c.attribute("hvac_action")
        try:
            return HVACAction(value) if value else None
        except ValueError:
            return None

    @property
    def entity_picture(self):
        c = self.controller
        return state_picture(c.program, c.actual, time.time())

    @property
    def extra_state_attributes(self):
        c = self.controller
        # Resolve by registry unique ID, not the device name or entity ID
        # suffix. Users can rename individual controls without breaking cards.
        registry = er.async_get(c.hass)
        controls = {}
        for domain, keys in (
            ("number", ("period", "on_minutes", "timer_minutes")),
            ("switch", ("timer",)),
            ("sensor", ("phase", "status", "phase_remaining", "timer_remaining", "timer_end")),
            ("button", ("stop",)),
        ):
            for key in keys:
                entity_id = registry.async_get_entity_id(domain, DOMAIN, f"{c.entry.entry_id}_{key}")
                if entity_id:
                    controls[key] = entity_id
        return {
            "source_entity": c.source_id,
            "source_hvac_mode": c.actual,
            "managed": c.program.mode is not None,
            "controller_status": c.status,
            "command_error": c.error,
            "override_reason": c.override_reason,
            "controller_entities": controls,
        }

    async def async_set_hvac_mode(self, hvac_mode):
        await self.controller.set_mode(str(hvac_mode))

    async def async_turn_on(self):
        await self.controller.set_mode("heat")

    async def async_turn_off(self):
        await self.controller.set_mode("off")

    async def async_set_temperature(self, **kwargs):
        mode = kwargs.get("hvac_mode")
        if ATTR_TEMPERATURE not in kwargs:
            if mode is not None:
                await self.controller.set_mode(str(mode))
            return
        await self.controller.set_target(kwargs[ATTR_TEMPERATURE], str(mode) if mode is not None else None)

    async def async_set_preset_mode(self, preset_mode):
        await self.controller.set_preset(preset_mode)
