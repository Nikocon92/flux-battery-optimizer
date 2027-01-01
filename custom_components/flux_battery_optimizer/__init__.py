"""Flux Battery Optimizer integration setup."""
from __future__ import annotations

from datetime import datetime, timedelta
import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval

from .const import (
    ATTR_ADVISORY,
    ATTR_CONFIG_ENTRY_ID,
    CONF_CHEAP_END,
    CONF_CHEAP_START,
    CONF_EXECUTION_ENABLED,
    CONF_REPLAN_TIME,
    DEFAULTS,
    DOMAIN,
    PLATFORMS,
    SERVICE_APPLY_PLAN,
    SERVICE_OPTIMIZE_NOW,
    SERVICE_SET_ADVISORY_MODE,
)
from .coordinator import FluxBatteryOptimizerCoordinator, _merged, _time_parts

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = FluxBatteryOptimizerCoordinator(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    _install_schedules(hass, entry, coordinator)
    if not hass.services.has_service(DOMAIN, SERVICE_OPTIMIZE_NOW):
        _register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data[DOMAIN].pop(entry.entry_id, None)
    if not hass.data[DOMAIN]:
        for service in (SERVICE_OPTIMIZE_NOW, SERVICE_APPLY_PLAN, SERVICE_SET_ADVISORY_MODE):
            hass.services.async_remove(DOMAIN, service)
    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _install_schedules(hass: HomeAssistant, entry: ConfigEntry, coordinator: FluxBatteryOptimizerCoordinator) -> None:
    settings = _merged(entry)

    async def optimize_daily(now: datetime) -> None:
        await coordinator.async_optimize("daily_16:00")

    async def replan(now: datetime) -> None:
        await coordinator.async_optimize("final_pre_window_replan")

    async def apply(now: datetime) -> None:
        if not coordinator.advisory_only:
            try:
                await coordinator.async_apply_plan()
            except Exception as err:
                _LOGGER.error("Scheduled plan application refused: %s", err)

    async def restore(now: datetime) -> None:
        try:
            await coordinator.async_restore_controls()
        except Exception as err:
            _LOGGER.error("Scheduled control restoration failed: %s", err)

    async def verify_controls(now: datetime) -> None:
        await coordinator.async_verify_active_controls()

    schedules = (
        (optimize_daily, (16, 0, 0)),
        (replan, _time_parts(settings[CONF_REPLAN_TIME])),
        (apply, _time_parts(settings[CONF_CHEAP_START])),
        (restore, _time_parts(settings[CONF_CHEAP_END])),
    )
    for action, (hour, minute, second) in schedules:
        entry.async_on_unload(
            async_track_time_change(hass, action, hour=hour, minute=minute, second=second)
        )
    entry.async_on_unload(
        async_track_time_interval(
            hass,
            verify_controls,
            timedelta(minutes=1),
        )
    )


def _register_services(hass: HomeAssistant) -> None:
    def coordinator_for(call: ServiceCall) -> FluxBatteryOptimizerCoordinator:
        coordinators = hass.data.get(DOMAIN, {})
        entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
        if entry_id:
            if entry_id not in coordinators:
                raise vol.Invalid("Unknown Flux Battery Optimizer config entry")
            return coordinators[entry_id]
        if len(coordinators) != 1:
            raise vol.Invalid("config_entry_id is required when multiple entries exist")
        return next(iter(coordinators.values()))

    async def optimize_now(call: ServiceCall) -> None:
        await coordinator_for(call).async_optimize("service_optimize_now")

    async def apply_plan(call: ServiceCall) -> None:
        await coordinator_for(call).async_apply_plan()

    async def set_advisory_mode(call: ServiceCall) -> None:
        coordinator = coordinator_for(call)
        advisory = bool(call.data[ATTR_ADVISORY])
        coordinator.set_advisory_mode(advisory)
        if advisory:
            await coordinator.async_restore_controls()
        options = {**coordinator.entry.options, CONF_EXECUTION_ENABLED: not advisory}
        hass.config_entries.async_update_entry(coordinator.entry, options=options)
        coordinator.settings = {**DEFAULTS, **coordinator.entry.data, **options}
        _LOGGER.warning("Control mode changed: advisory_only=%s", advisory)

    entry_schema = vol.Schema({vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string})
    hass.services.async_register(DOMAIN, SERVICE_OPTIMIZE_NOW, optimize_now, schema=entry_schema)
    hass.services.async_register(DOMAIN, SERVICE_APPLY_PLAN, apply_plan, schema=entry_schema)
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_ADVISORY_MODE,
        set_advisory_mode,
        schema=vol.Schema(
            {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string, vol.Required(ATTR_ADVISORY): cv.boolean}
        ),
    )
