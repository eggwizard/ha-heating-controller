import math
import time
from datetime import datetime, timezone
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.const import EntityCategory, UnitOfTime
from .entity import ControllerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities([
        Remaining(c, "timer_remaining", "Timer remaining"),
        Remaining(c, "phase_remaining", "Phase remaining"),
        TimerEnd(c),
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
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = [
        "manual", "matched", "waiting_confirmation", "checking_override", "unavailable",
        "external_override", "heat_failed_stopped", "invalid_saved_state",
        "reconcile_error", "target_outside_source_range", "heat_not_confirmed",
        "not_confirmed", "command_failed",
    ]

    def __init__(self, controller):
        super().__init__(controller, "status", "Controller status")

    @property
    def native_value(self):
        return self.controller.error or self.controller.status


class TimerEnd(ControllerEntity, SensorEntity):
    """Absolute deadline; HA formats the timestamp in the user's time zone."""
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, controller):
        super().__init__(controller, "timer_end", "Scheduled shutdown")

    @property
    def native_value(self):
        deadline = self.controller.program.deadline
        return datetime.fromtimestamp(deadline, timezone.utc) if deadline is not None else None
