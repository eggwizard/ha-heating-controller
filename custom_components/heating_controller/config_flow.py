"""Select an existing heat-only climate entity. No commands during setup."""
import math
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector, entity_registry as er
from homeassistant.components.climate.const import ClimateEntityFeature
from .const import DOMAIN, CONF_SOURCE, CONF_TARGET, CONF_TITLE


class HeatingControllerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            source = user_input[CONF_SOURCE]
            registry = er.async_get(self.hass)
            entity = registry.async_get(source)
            state = self.hass.states.get(source)
            if (
                state is None or state.state not in ("heat", "off")
                or not {"heat", "off"}.issubset(state.attributes.get("hvac_modes", []))
                or set(state.attributes.get("hvac_modes", [])) != {"heat", "off"}
                or not int(state.attributes.get("supported_features", 0)) & int(ClimateEntityFeature.TARGET_TEMPERATURE)
                or (entity is not None and entity.platform == DOMAIN)
            ):
                errors[CONF_SOURCE] = "invalid_source"
            elif any(
                e.data.get(CONF_SOURCE) == source
                or (entity and e.unique_id == entity.id)
                for e in self._async_current_entries()
            ):
                return self.async_abort(reason="already_configured")
            else:
                target = float(user_input[CONF_TARGET])
                if not math.isfinite(target) or not float(state.attributes.get("min_temp", 5)) <= target <= float(state.attributes.get("max_temp", 40)):
                    errors[CONF_TARGET] = "invalid_temperature"
                else:
                    await self.async_set_unique_id(entity.id if entity else source)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=user_input[CONF_TITLE], data={**user_input, CONF_TARGET: target}
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_TITLE): str,
                vol.Required(CONF_SOURCE): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="climate"),
                ),
                vol.Required(CONF_TARGET, default=21): vol.Coerce(float),
            }),
            errors=errors,
        )
