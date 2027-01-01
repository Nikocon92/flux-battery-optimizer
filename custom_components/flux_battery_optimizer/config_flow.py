"""Config and options flows for Flux Battery Optimizer."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_POWER_ENTITY,
    CONF_BATTERY_SOC_ENTITY,
    CONF_ALLOW_BATTERY_EXPORT,
    CONF_CAPACITY_KWH,
    CONF_CHARGE_EFFICIENCY,
    CONF_CHARGE_POWER_ENTITY,
    CONF_CHARGE_POWER_FIELD,
    CONF_CHARGE_POWER_SERVICE,
    CONF_CHARGE_MODE_OPTION,
    CONF_COMMAND_TOLERANCE,
    CONF_CHEAP_END,
    CONF_CHEAP_START,
    CONF_DISCHARGE_EFFICIENCY,
    CONF_EVENT_OFF_KW,
    CONF_EVENT_ON_KW,
    CONF_EXECUTION_ENABLED,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_GRID_CHARGE_ENTITY,
    CONF_GRID_CHARGE_OFF_SERVICE,
    CONF_GRID_CHARGE_ON_SERVICE,
    CONF_GRID_POWER_ENTITY,
    CONF_GROSS_LOAD_ENTITY,
    CONF_HISTORY_DAYS,
    CONF_IMPORT_PRICE_ENTITY,
    CONF_MAX_CHARGE_KW,
    CONF_MAX_DISCHARGE_KW,
    CONF_MAX_SOC_ENTITY,
    CONF_MIN_SOC_ENTITY,
    CONF_MONITORED_DEVICE_ENTITIES,
    CONF_MODE_FIELD,
    CONF_MODE_SERVICE,
    CONF_NORMAL_MODE_OPTION,
    CONF_OPERATING_MODE_ENTITY,
    CONF_PV_ENERGY_ENTITY,
    CONF_PV_POWER_ENTITY,
    CONF_REPLAN_TIME,
    CONF_RESERVE_SOC,
    CONF_SOLAR_FORECAST_ENTITIES,
    CONF_STALE_MINUTES,
    CONF_TARGET_SOC_FIELD,
    CONF_TARGET_SOC_SERVICE,
    CONF_VERIFY_DELAY_SECONDS,
    DEFAULTS,
    DOMAIN,
)
from .core import parse_service

_ENTITY = selector.EntitySelector(selector.EntitySelectorConfig())
_OPTIONAL_ENTITY = selector.EntitySelector(selector.EntitySelectorConfig())
_MULTI_ENTITY = selector.EntitySelector(selector.EntitySelectorConfig(multiple=True))
_SERVICE_KEYS = (
    CONF_TARGET_SOC_SERVICE,
    CONF_GRID_CHARGE_ON_SERVICE,
    CONF_GRID_CHARGE_OFF_SERVICE,
    CONF_MODE_SERVICE,
    CONF_CHARGE_POWER_SERVICE,
)


def _invalid_service_key(values: Mapping[str, Any]) -> str | None:
    for key in _SERVICE_KEYS:
        try:
            parse_service(str(values[key]))
        except (KeyError, ValueError):
            return key
    return None


def _marker(key: str, defaults: Mapping[str, Any], *, required: bool = False):
    marker = vol.Required if required else vol.Optional
    value = defaults.get(key)
    return marker(key, description={"suggested_value": value}) if value not in (None, "", []) else marker(key)


def _entity_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULTS[CONF_NAME])): str,
            _marker(CONF_GROSS_LOAD_ENTITY, defaults, required=True): _ENTITY,
            _marker(CONF_BATTERY_SOC_ENTITY, defaults, required=True): _ENTITY,
            _marker(CONF_IMPORT_PRICE_ENTITY, defaults, required=True): _ENTITY,
            _marker(CONF_EXPORT_PRICE_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_SOLAR_FORECAST_ENTITIES, defaults): _MULTI_ENTITY,
            _marker(CONF_PV_POWER_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_PV_ENERGY_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_GRID_POWER_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_BATTERY_POWER_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_MIN_SOC_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_MAX_SOC_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_GRID_CHARGE_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_OPERATING_MODE_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_CHARGE_POWER_ENTITY, defaults): _OPTIONAL_ENTITY,
            _marker(CONF_MONITORED_DEVICE_ENTITIES, defaults): _MULTI_ENTITY,
        }
    )


def _options_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    number = selector.NumberSelector
    number_config = selector.NumberSelectorConfig
    return vol.Schema(
        {
            vol.Required(CONF_CAPACITY_KWH, default=defaults.get(CONF_CAPACITY_KWH, DEFAULTS[CONF_CAPACITY_KWH])): number(number_config(min=1, max=200, step=0.1, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_RESERVE_SOC, default=defaults.get(CONF_RESERVE_SOC, DEFAULTS[CONF_RESERVE_SOC])): number(number_config(min=0, max=95, step=1)),
            vol.Required(CONF_MAX_CHARGE_KW, default=defaults.get(CONF_MAX_CHARGE_KW, DEFAULTS[CONF_MAX_CHARGE_KW])): number(number_config(min=0, max=100, step=0.1, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_MAX_DISCHARGE_KW, default=defaults.get(CONF_MAX_DISCHARGE_KW, DEFAULTS[CONF_MAX_DISCHARGE_KW])): number(number_config(min=0, max=100, step=0.1, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_CHARGE_EFFICIENCY, default=defaults.get(CONF_CHARGE_EFFICIENCY, DEFAULTS[CONF_CHARGE_EFFICIENCY])): number(number_config(min=0.5, max=1.0, step=0.001, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_DISCHARGE_EFFICIENCY, default=defaults.get(CONF_DISCHARGE_EFFICIENCY, DEFAULTS[CONF_DISCHARGE_EFFICIENCY])): number(number_config(min=0.5, max=1.0, step=0.001, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_CHEAP_START, default=defaults.get(CONF_CHEAP_START, DEFAULTS[CONF_CHEAP_START])): selector.TimeSelector(),
            vol.Required(CONF_CHEAP_END, default=defaults.get(CONF_CHEAP_END, DEFAULTS[CONF_CHEAP_END])): selector.TimeSelector(),
            vol.Required(CONF_REPLAN_TIME, default=defaults.get(CONF_REPLAN_TIME, DEFAULTS[CONF_REPLAN_TIME])): selector.TimeSelector(),
            vol.Required(CONF_HISTORY_DAYS, default=defaults.get(CONF_HISTORY_DAYS, DEFAULTS[CONF_HISTORY_DAYS])): number(number_config(min=7, max=90, step=1, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_STALE_MINUTES, default=defaults.get(CONF_STALE_MINUTES, DEFAULTS[CONF_STALE_MINUTES])): number(number_config(min=5, max=1440, step=5, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_EVENT_ON_KW, default=defaults.get(CONF_EVENT_ON_KW, DEFAULTS[CONF_EVENT_ON_KW])): number(number_config(min=0.05, max=50, step=0.05, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_EVENT_OFF_KW, default=defaults.get(CONF_EVENT_OFF_KW, DEFAULTS[CONF_EVENT_OFF_KW])): number(number_config(min=0, max=50, step=0.05, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_EXECUTION_ENABLED, default=defaults.get(CONF_EXECUTION_ENABLED, False)): bool,
            vol.Required(CONF_ALLOW_BATTERY_EXPORT, default=defaults.get(CONF_ALLOW_BATTERY_EXPORT, False)): bool,
            vol.Optional(CONF_CHARGE_MODE_OPTION, default=defaults.get(CONF_CHARGE_MODE_OPTION, DEFAULTS[CONF_CHARGE_MODE_OPTION])): str,
            vol.Optional(CONF_NORMAL_MODE_OPTION, default=defaults.get(CONF_NORMAL_MODE_OPTION, DEFAULTS[CONF_NORMAL_MODE_OPTION])): str,
            vol.Required(CONF_TARGET_SOC_SERVICE, default=defaults.get(CONF_TARGET_SOC_SERVICE, DEFAULTS[CONF_TARGET_SOC_SERVICE])): str,
            vol.Required(CONF_TARGET_SOC_FIELD, default=defaults.get(CONF_TARGET_SOC_FIELD, DEFAULTS[CONF_TARGET_SOC_FIELD])): str,
            vol.Required(CONF_GRID_CHARGE_ON_SERVICE, default=defaults.get(CONF_GRID_CHARGE_ON_SERVICE, DEFAULTS[CONF_GRID_CHARGE_ON_SERVICE])): str,
            vol.Required(CONF_GRID_CHARGE_OFF_SERVICE, default=defaults.get(CONF_GRID_CHARGE_OFF_SERVICE, DEFAULTS[CONF_GRID_CHARGE_OFF_SERVICE])): str,
            vol.Required(CONF_MODE_SERVICE, default=defaults.get(CONF_MODE_SERVICE, DEFAULTS[CONF_MODE_SERVICE])): str,
            vol.Required(CONF_MODE_FIELD, default=defaults.get(CONF_MODE_FIELD, DEFAULTS[CONF_MODE_FIELD])): str,
            vol.Required(CONF_CHARGE_POWER_SERVICE, default=defaults.get(CONF_CHARGE_POWER_SERVICE, DEFAULTS[CONF_CHARGE_POWER_SERVICE])): str,
            vol.Required(CONF_CHARGE_POWER_FIELD, default=defaults.get(CONF_CHARGE_POWER_FIELD, DEFAULTS[CONF_CHARGE_POWER_FIELD])): str,
            vol.Required(CONF_VERIFY_DELAY_SECONDS, default=defaults.get(CONF_VERIFY_DELAY_SECONDS, DEFAULTS[CONF_VERIFY_DELAY_SECONDS])): number(number_config(min=1, max=120, step=1, mode=selector.NumberSelectorMode.BOX)),
            vol.Required(CONF_COMMAND_TOLERANCE, default=defaults.get(CONF_COMMAND_TOLERANCE, DEFAULTS[CONF_COMMAND_TOLERANCE])): number(number_config(min=0, max=10, step=0.1, mode=selector.NumberSelectorMode.BOX)),
        }
    )


class FluxBatteryOptimizerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            if len(user_input.get(CONF_MONITORED_DEVICE_ENTITIES, [])) > 30:
                return self.async_show_form(step_id="user", data_schema=_entity_schema(user_input), errors={CONF_MONITORED_DEVICE_ENTITIES: "too_many_devices"})
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            self.context["entities"] = user_input
            return await self.async_step_settings()
        return self.async_show_form(step_id="user", data_schema=_entity_schema({}))

    async def async_step_settings(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            if user_input[CONF_EVENT_OFF_KW] >= user_input[CONF_EVENT_ON_KW]:
                return self.async_show_form(step_id="settings", data_schema=_options_schema(user_input), errors={CONF_EVENT_OFF_KW: "off_not_below_on"})
            if invalid_key := _invalid_service_key(user_input):
                return self.async_show_form(step_id="settings", data_schema=_options_schema(user_input), errors={invalid_key: "invalid_service"})
            entities = self.context["entities"]
            title = entities.get(CONF_NAME, DEFAULTS[CONF_NAME])
            return self.async_create_entry(title=title, data=entities, options=user_input)
        return self.async_show_form(step_id="settings", data_schema=_options_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options flow.

        Home Assistant links the config entry after constructing the flow.  Passing
        it to the constructor is no longer supported by OptionsFlow.
        """
        return FluxBatteryOptimizerOptionsFlow()


class FluxBatteryOptimizerOptionsFlow(config_entries.OptionsFlow):
    """Edit entity and planner settings for an existing config entry."""

    _entities: dict[str, Any] | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            if len(user_input.get(CONF_MONITORED_DEVICE_ENTITIES, [])) > 30:
                return self.async_show_form(step_id="init", data_schema=_entity_schema(user_input), errors={CONF_MONITORED_DEVICE_ENTITIES: "too_many_devices"})
            self._entities = user_input
            return await self.async_step_settings()
        merged = {**self.config_entry.data}
        return self.async_show_form(step_id="init", data_schema=_entity_schema(merged))

    async def async_step_settings(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            if user_input[CONF_EVENT_OFF_KW] >= user_input[CONF_EVENT_ON_KW]:
                return self.async_show_form(step_id="settings", data_schema=_options_schema(user_input), errors={CONF_EVENT_OFF_KW: "off_not_below_on"})
            if invalid_key := _invalid_service_key(user_input):
                return self.async_show_form(step_id="settings", data_schema=_options_schema(user_input), errors={invalid_key: "invalid_service"})
            data = self._entities or dict(self.config_entry.data)
            title = data.get(CONF_NAME, DEFAULTS[CONF_NAME])
            # Entity data and planner options must change together so the existing
            # update listener sees one complete configuration and reloads once.  The
            # options manager will receive the same options below and detect no
            # second change.
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                title=title,
                data=data,
                options=user_input,
            )
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(step_id="settings", data_schema=_options_schema(self.config_entry.options))
