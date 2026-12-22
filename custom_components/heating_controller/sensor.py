import math
import time
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.const import UnitOfTime
from .entity import ControllerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities([
        Remaining(c, "timer_remaining", "Timer remaining"),
        Remaining(c, "phase_remaining", "Phase remaining"),
        Phase(c),
        Status(c),
    ])


class Remaining(ControllerEntity, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_device_class = SensorDeviceClass.DURATION

    def __init__(self, controller, key, name):
        super().__init__(controller, key, name)
        self.key = key

    @property
    def native_value(self):
        seconds = getattr(self.controller.program, self.key)(time.time())
        return math.ceil(seconds / 60) if seconds is not None else None


class Phase(ControllerEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["manual", "normal", "heating_window", "resting", "stopping"]

    def __init__(self, controller):
        super().__init__(controller, "phase", "Heating phase")

    @property
    def native_value(self):
        return self.controller.program.phase(time.time())


class Status(ControllerEntity, SensorEntity):
    def __init__(self, controller):
        super().__init__(controller, "status", "Controller status")

    @property
    def native_value(self):
        return self.controller.error or self.controller.status
