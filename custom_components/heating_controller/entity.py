"""Shared entity registration."""
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.device_registry import DeviceInfo
from .const import DOMAIN


class ControllerEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, controller, key, name):
        self.controller = controller
        self._attr_unique_id = f"{controller.entry.entry_id}_{key}"
        # The climate is the main entity; all secondary entities use HA's
        # translated names. Existing registry IDs and user aliases stay intact.
        if name is None:
            self._attr_name = None
        else:
            self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, controller.entry.entry_id)},
            name=controller.entry.title,
            manufacturer="Heating Controller",
            model="Virtual heating controller",
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.controller.subscribe(self.async_write_ha_state))
