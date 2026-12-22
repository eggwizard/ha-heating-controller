from homeassistant.components.number import NumberEntity, NumberMode, NumberDeviceClass
from homeassistant.const import UnitOfTime
from .entity import ControllerEntity
from .scheduler import MIN_PERIOD, MAX_PERIOD, MIN_ON, MAX_ON, MIN_TIMER, MAX_TIMER, TIMER_STEP


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities([
        Minutes(c, "period", "Cycle period", MIN_PERIOD, MAX_PERIOD),
        Minutes(c, "on_minutes", "Heating time", MIN_ON, MAX_ON),
        TimerHours(c),
    ])


class Minutes(ControllerEntity, NumberEntity):
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, controller, key, name, minimum, maximum):
        super().__init__(controller, key, name)
        self.key = key
        self._attr_native_min_value = minimum
        self.maximum = maximum

    @property
    def native_max_value(self):
        if self.key == "on_minutes":
            return self.controller.program.period
        return self.maximum

    @property
    def native_value(self):
        return getattr(self.controller.program, self.key)

    async def async_set_native_value(self, value):
        await self.controller.set_minutes(self.key, value)


class TimerHours(ControllerEntity, NumberEntity):
    """Expose hours while retaining minutes in the scheduler and storage."""
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_min_value = MIN_TIMER / 60
    _attr_native_max_value = MAX_TIMER / 60
    _attr_native_step = TIMER_STEP / 60
    _attr_mode = NumberMode.BOX

    def __init__(self, controller):
        # Keep the v0.1.0 unique ID and entity name.
        super().__init__(controller, "timer_minutes", "Timer duration")

    @property
    def native_value(self):
        return self.controller.program.timer_minutes / 60

    async def async_set_native_value(self, value):
        await self.controller.set_minutes("timer_minutes", value * 60)
