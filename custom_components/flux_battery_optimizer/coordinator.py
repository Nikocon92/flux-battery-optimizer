"""Planning coordinator and fail-safe control boundary."""
from __future__ import annotations

from collections.abc import Iterable
import asyncio
from datetime import datetime, timedelta
from functools import partial
import json
import logging
import math
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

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
    CONF_RESERVE_SOC,
    CONF_SOLAR_FORECAST_ENTITIES,
    CONF_STALE_MINUTES,
    CONF_TARGET_SOC_FIELD,
    CONF_TARGET_SOC_SERVICE,
    CONF_VERIFY_DELAY_SECONDS,
    DEFAULTS,
    DOMAIN,
)
from .core import (
    BatterySpec,
    LoadModel,
    OptimizerConfig,
    PowerSample,
    SlotForecast,
    forecast_load,
    learn_load_model,
    optimize_schedule,
    parse_service,
    state_matches,
    with_hard_reserve,
)

_LOGGER = logging.getLogger(__name__)
_INVALID_STATES = {STATE_UNKNOWN, STATE_UNAVAILABLE, "none", ""}
_SLOT_MINUTES = 30
_FORECAST_KEYS = ("forecast", "forecasts", "rates", "all_rates", "prices", "data")
_START_KEYS = ("start", "from", "valid_from", "period_start", "datetime", "time")
_VALUE_KEYS = ("value", "price", "rate", "unit_rate", "cost")
_SOLAR_ENERGY_KEYS = ("energy", "energy_kwh", "wh_period")
_SOLAR_POWER_KEYS = ("pv_estimate", "power", "power_kw", "estimate")


def _merged(entry: ConfigEntry) -> dict[str, Any]:
    return {**DEFAULTS, **entry.data, **entry.options}


def _time_parts(value: str) -> tuple[int, int, int]:
    parts = [int(part) for part in str(value).split(":")]
    padded = (parts + [0, 0, 0])[:3]
    return padded[0], padded[1], padded[2]


def _hour(value: str) -> float:
    hour, minute, second = _time_parts(value)
    return hour + minute / 60.0 + second / 3600.0


def _float_state(state: State | None) -> float | None:
    if state is None or state.state.lower() in _INVALID_STATES:
        return None
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _power_kw(value: float, unit: str | None) -> float:
    normalized = (unit or "").lower().replace(" ", "")
    if normalized in {"w", "watt", "watts"}:
        return value / 1000.0
    if normalized in {"mw"}:
        return value * 1000.0
    return value


def _energy_kwh(value: float, unit: str | None) -> float:
    normalized = (unit or "").lower().replace(" ", "")
    if normalized in {"wh"}:
        return value / 1000.0
    if normalized in {"mwh"}:
        return value * 1000.0
    return value


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = dt_util.parse_datetime(value)
    else:
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
    return dt_util.as_local(parsed)


def _round_slot(value: datetime) -> datetime:
    minute = (value.minute // _SLOT_MINUTES) * _SLOT_MINUTES
    return value.replace(minute=minute, second=0, microsecond=0)


def _attribute_rows(state: State | None) -> list[dict[str, Any]]:
    if state is None:
        return []
    for key in _FORECAST_KEYS:
        value = state.attributes.get(key)
        if isinstance(value, list) and all(isinstance(row, dict) for row in value):
            return value
    return []


def _row_start(row: dict[str, Any]) -> datetime | None:
    for key in _START_KEYS:
        if key in row:
            return _parse_datetime(row[key])
    return None


def _row_number(row: dict[str, Any], keys: Iterable[str]) -> tuple[float | None, str | None]:
    for key in keys:
        if key not in row:
            continue
        try:
            value = float(row[key])
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            return value, key
    return None, None


class FluxBatteryOptimizerCoordinator(DataUpdateCoordinator):
    """Own planning state and the only allowed device-write path."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=None)
        self.entry = entry
        self.settings = _merged(entry)
        self.result = None
        self.load_model: LoadModel | None = None
        self.last_plan_at: datetime | None = None
        self.last_reason = "startup"
        self.last_error: str | None = None
        self._restore_states: dict[str, str] = {}
        self._expected_controls: dict[str, str | float] = {}
        self.control_fault: str | None = None
        self._execution_interlocked = False

    @property
    def execution_enabled(self) -> bool:
        return bool(self.settings.get(CONF_EXECUTION_ENABLED, False)) and not self._execution_interlocked

    @property
    def advisory_only(self) -> bool:
        return not self.execution_enabled or bool(self.settings.get(CONF_ALLOW_BATTERY_EXPORT, False))

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            await self._build_plan(self.last_reason)
        except Exception as err:
            self.last_error = str(err)
            _LOGGER.exception("Optimization failed (%s)", self.last_reason)
            raise UpdateFailed(str(err)) from err
        return self.summary

    async def async_optimize(self, reason: str) -> None:
        self.last_reason = reason
        await self.async_request_refresh()

    async def _build_plan(self, reason: str) -> None:
        self.settings = _merged(self.entry)
        now = dt_util.now()
        start = _round_slot(now)
        starts = [start + timedelta(minutes=_SLOT_MINUTES * index) for index in range(72)]
        initial_soc = self._required_float(CONF_BATTERY_SOC_ENTITY)
        hard_reserve = self._optional_float(CONF_MIN_SOC_ENTITY)
        configured_reserve = float(self.settings[CONF_RESERVE_SOC])
        battery = BatterySpec(
            capacity_kwh=float(self.settings[CONF_CAPACITY_KWH]),
            min_soc_percent=configured_reserve,
            max_soc_percent=100.0,
            max_charge_kw=float(self.settings[CONF_MAX_CHARGE_KW]),
            max_discharge_kw=float(self.settings[CONF_MAX_DISCHARGE_KW]),
            charge_efficiency=float(self.settings[CONF_CHARGE_EFFICIENCY]),
            discharge_efficiency=float(self.settings[CONF_DISCHARGE_EFFICIENCY]),
        )
        if hard_reserve is not None:
            battery = with_hard_reserve(battery, hard_reserve)

        history_confidence = await self._async_learn_load()
        if self.load_model is not None:
            load_values = forecast_load(self.load_model, starts)
        else:
            current_load_kw = self._required_power(CONF_GROSS_LOAD_ENTITY)
            load_values = [max(0.0, current_load_kw) * 0.5] * len(starts)

        solar_values, solar_coverage = self._solar_forecast(starts)
        import_prices, import_coverage = self._price_forecast(CONF_IMPORT_PRICE_ENTITY, starts)
        export_prices, export_coverage = self._price_forecast(
            CONF_EXPORT_PRICE_ENTITY, starts, optional=True
        )
        confidence = (
            0.50 * history_confidence
            + 0.20 * solar_coverage
            + 0.15 * import_coverage
            + 0.15 * export_coverage
        )
        forecasts = [
            SlotForecast(slot, load, solar, import_price, export_price)
            for slot, load, solar, import_price, export_price in zip(
                starts, load_values, solar_values, import_prices, export_prices, strict=True
            )
        ]
        config = OptimizerConfig(
            slot_minutes=_SLOT_MINUTES,
            energy_step_kwh=0.25,
            cheap_start_hour=_hour(self.settings[CONF_CHEAP_START]),
            cheap_end_hour=_hour(self.settings[CONF_CHEAP_END]),
            allow_grid_charge=True,
            allow_grid_charge_outside_cheap=False,
            allow_battery_export=bool(self.settings[CONF_ALLOW_BATTERY_EXPORT]),
        )
        self.result = await self.hass.async_add_executor_job(
            optimize_schedule, forecasts, initial_soc, battery, config, confidence
        )
        self.last_plan_at = now
        self.last_error = None
        _LOGGER.info(
            "Plan rebuilt (%s): 05:00 target %.1f%%, cheap import %.2fkWh, net cost %.3f, confidence %.2f, advisory=%s",
            reason,
            self.result.target_soc_0500_percent,
            self.result.cheap_window_import_kwh,
            self.result.expected_cost,
            self.result.confidence,
            self.advisory_only,
        )

    async def _async_learn_load(self) -> float:
        entities = [self.settings[CONF_GROSS_LOAD_ENTITY], *self.settings.get(CONF_MONITORED_DEVICE_ENTITIES, [])]
        end = dt_util.utcnow()
        start = end - timedelta(days=int(self.settings[CONF_HISTORY_DAYS]))
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.history import get_significant_states

            history = await get_instance(self.hass).async_add_executor_job(
                partial(
                    get_significant_states,
                    self.hass,
                    start,
                    end,
                    entities,
                    include_start_time_state=True,
                    significant_changes_only=False,
                    minimal_response=False,
                    no_attributes=False,
                )
            )
            gross = self._states_to_power_samples(history.get(entities[0], []))
            devices = {
                entity_id: self._states_to_power_samples(history.get(entity_id, []))
                for entity_id in entities[1:]
            }
            if gross:
                self.load_model = await self.hass.async_add_executor_job(
                    partial(
                        learn_load_model,
                        gross,
                        devices,
                        _SLOT_MINUTES,
                        float(self.settings[CONF_EVENT_ON_KW]),
                        float(self.settings[CONF_EVENT_OFF_KW]),
                    )
                )
                return self.load_model.confidence
        except Exception as err:
            _LOGGER.warning("Recorder load learning unavailable; using current load: %s", err)
        self.load_model = None
        return 0.15

    def _states_to_power_samples(self, states: Iterable[State]) -> list[PowerSample]:
        output: list[PowerSample] = []
        for state in states:
            value = _float_state(state)
            if value is None:
                continue
            output.append(
                PowerSample(
                    dt_util.as_local(state.last_updated),
                    _power_kw(value, state.attributes.get("unit_of_measurement")),
                )
            )
        return output

    def _solar_forecast(self, starts: list[datetime]) -> tuple[list[float], float]:
        by_slot = {_round_slot(start): 0.0 for start in starts}
        covered: set[datetime] = set()
        for entity_id in self.settings.get(CONF_SOLAR_FORECAST_ENTITIES, []):
            state = self.hass.states.get(entity_id)
            rows = _attribute_rows(state)
            for row in rows:
                row_start = _row_start(row)
                if row_start is None:
                    continue
                slot = _round_slot(row_start)
                if slot not in by_slot:
                    continue
                value, key = _row_number(row, (*_SOLAR_ENERGY_KEYS, *_SOLAR_POWER_KEYS))
                if value is None or key is None:
                    continue
                unit = row.get("unit") or row.get("unit_of_measurement")
                if key in _SOLAR_POWER_KEYS:
                    energy = _power_kw(value, unit) * 0.5
                else:
                    energy = _energy_kwh(value, unit)
                by_slot[slot] += max(0.0, energy)
                covered.add(slot)
            # Also support a set of individual interval sensors rather than one
            # entity carrying a list attribute.
            if state is not None and not rows:
                value = _float_state(state)
                row_start = _row_start(dict(state.attributes)) or dt_util.as_local(state.last_updated)
                if value is not None:
                    slot = _round_slot(row_start)
                    if slot in by_slot:
                        unit = state.attributes.get("unit_of_measurement")
                        device_class = state.attributes.get("device_class")
                        energy = _energy_kwh(value, unit) if device_class == "energy" else _power_kw(value, unit) * 0.5
                        by_slot[slot] += max(0.0, energy)
                        covered.add(slot)
        if not covered:
            current = self._optional_power(CONF_PV_POWER_ENTITY) or 0.0
            if current > 0:
                by_slot[starts[0]] = current * 0.5
        return [by_slot[start] for start in starts], len(covered) / len(starts)

    def _price_forecast(
        self, key: str, starts: list[datetime], *, optional: bool = False
    ) -> tuple[list[float], float]:
        entity_id = self.settings.get(key)
        if not entity_id:
            if optional:
                return [0.0] * len(starts), 0.0
            raise ValueError(f"required entity for {key} is not configured")
        state = self.hass.states.get(entity_id)
        current = _float_state(state)
        if current is None:
            if optional:
                _LOGGER.warning("Optional %s is unavailable; using zero export value", key)
                return [0.0] * len(starts), 0.0
            raise ValueError(f"{key} has no numeric state")
        by_slot: dict[datetime, float] = {}
        for row in _attribute_rows(state):
            row_start = _row_start(row)
            value, _ = _row_number(row, _VALUE_KEYS)
            if row_start is not None and value is not None:
                by_slot[_round_slot(row_start)] = value
        return [by_slot.get(start, current) for start in starts], sum(start in by_slot for start in starts) / len(starts)

    def _required_float(self, key: str) -> float:
        entity_id = self.settings.get(key)
        state = self.hass.states.get(entity_id) if entity_id else None
        value = _float_state(state)
        if value is None:
            raise ValueError(f"required entity for {key} is missing or non-numeric")
        return value

    def _optional_float(self, key: str) -> float | None:
        entity_id = self.settings.get(key)
        return _float_state(self.hass.states.get(entity_id)) if entity_id else None

    def _required_power(self, key: str) -> float:
        entity_id = self.settings.get(key)
        state = self.hass.states.get(entity_id) if entity_id else None
        value = _float_state(state)
        if value is None:
            raise ValueError(f"required entity for {key} is missing or non-numeric")
        return _power_kw(value, state.attributes.get("unit_of_measurement"))

    def _optional_power(self, key: str) -> float | None:
        entity_id = self.settings.get(key)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        value = _float_state(state)
        return _power_kw(value, state.attributes.get("unit_of_measurement")) if value is not None and state else None

    @property
    def summary(self) -> dict[str, Any]:
        if self.result is None:
            return {"available": False, "advisory_only": self.advisory_only, "last_error": self.last_error}
        return {
            "available": True,
            "advisory_only": self.advisory_only,
            "last_plan_at": self.last_plan_at.isoformat() if self.last_plan_at else None,
            "last_reason": self.last_reason,
            "control_fault": self.control_fault,
            "battery_export_advisory": bool(self.settings.get(CONF_ALLOW_BATTERY_EXPORT, False)),
            **self.result.schedule_dict()["summary"],
        }

    @property
    def schedule_json(self) -> str:
        return json.dumps(self.result.schedule_dict(), separators=(",", ":")) if self.result else "{}"

    def _in_cheap_window(self, now: datetime) -> bool:
        hour = now.hour + now.minute / 60.0
        start = _hour(self.settings[CONF_CHEAP_START])
        end = _hour(self.settings[CONF_CHEAP_END])
        return start <= hour < end if start < end else hour >= start or hour < end

    def _assert_control_safe(self) -> None:
        if self.settings.get(CONF_ALLOW_BATTERY_EXPORT, False):
            raise HomeAssistantError(
                "Battery export is advisory-only; disable allow_battery_export before enabling execution"
            )
        if not self.execution_enabled:
            raise HomeAssistantError("Execution is disabled; set advisory mode false first")
        if self.result is None or self.last_plan_at is None:
            raise HomeAssistantError("No plan is available")
        if dt_util.now() - self.last_plan_at > timedelta(minutes=90):
            raise HomeAssistantError("Plan is stale; optimize again before applying")
        if not self._in_cheap_window(dt_util.now()):
            raise HomeAssistantError("Plan can only be applied inside the configured cheap window")
        required_controls = (CONF_MIN_SOC_ENTITY, CONF_MAX_SOC_ENTITY, CONF_GRID_CHARGE_ENTITY)
        for key in required_controls:
            if not self.settings.get(key):
                raise HomeAssistantError(f"{key} must be configured for execution")
        service_keys = [
            CONF_TARGET_SOC_SERVICE,
            CONF_GRID_CHARGE_ON_SERVICE,
            CONF_GRID_CHARGE_OFF_SERVICE,
        ]
        if self.settings.get(CONF_OPERATING_MODE_ENTITY):
            service_keys.append(CONF_MODE_SERVICE)
        if self.settings.get(CONF_CHARGE_POWER_ENTITY):
            service_keys.append(CONF_CHARGE_POWER_SERVICE)
        try:
            for service_key in service_keys:
                parse_service(str(self.settings[service_key]))
        except ValueError as err:
            raise HomeAssistantError(f"invalid control service mapping: {err}") from err
        stale_after = timedelta(minutes=float(self.settings[CONF_STALE_MINUTES]))
        critical_keys = (
            CONF_BATTERY_SOC_ENTITY,
            CONF_MIN_SOC_ENTITY,
            CONF_MAX_SOC_ENTITY,
            CONF_GRID_CHARGE_ENTITY,
            CONF_OPERATING_MODE_ENTITY,
            CONF_CHARGE_POWER_ENTITY,
        )
        for key in critical_keys:
            configured = self.settings.get(key)
            if not configured:
                continue
            state = self.hass.states.get(configured)
            if state is None or state.state.lower() in _INVALID_STATES:
                raise HomeAssistantError(f"{key} is missing or unavailable; no writes issued")
            if dt_util.utcnow() - state.last_updated > stale_after:
                raise HomeAssistantError(f"{key} is stale; no writes issued")

    async def async_apply_plan(self) -> None:
        """Apply only the target needed for the active cheap window."""
        self._assert_control_safe()
        reserve = max(float(self.settings[CONF_RESERVE_SOC]), self._optional_float(CONF_MIN_SOC_ENTITY) or 0.0)
        target = max(reserve, min(100.0, self.result.target_soc_0500_percent))
        max_soc_entity = self.settings[CONF_MAX_SOC_ENTITY]
        charge_entity = self.settings[CONF_GRID_CHARGE_ENTITY]
        control_ids = [max_soc_entity, charge_entity]
        mode_entity = self.settings.get(CONF_OPERATING_MODE_ENTITY)
        power_entity = self.settings.get(CONF_CHARGE_POWER_ENTITY)
        if mode_entity:
            control_ids.append(mode_entity)
        if power_entity:
            control_ids.append(power_entity)
        self._restore_states = {
            entity_id: self.hass.states[entity_id].state
            for entity_id in control_ids
            if self.hass.states.get(entity_id) is not None
        }
        self._expected_controls = {}
        try:
            # All validation occurs before this first write. Every command is
            # read back after the configured telemetry delay before continuing.
            await self._async_write_and_verify(
                max_soc_entity,
                self.settings[CONF_TARGET_SOC_SERVICE],
                round(target, 1),
                self.settings[CONF_TARGET_SOC_FIELD],
            )
            await self._async_write_and_verify(
                charge_entity,
                self.settings[CONF_GRID_CHARGE_ON_SERVICE],
                "on",
            )
            if mode_entity:
                await self._async_write_and_verify(
                    mode_entity,
                    self.settings[CONF_MODE_SERVICE],
                    self.settings[CONF_CHARGE_MODE_OPTION],
                    self.settings[CONF_MODE_FIELD],
                )
            if power_entity:
                charge_power = max(0.0, min(float(self.settings[CONF_MAX_CHARGE_KW]), self.result.required_charge_power_kw))
                power_state = self.hass.states.get(power_entity)
                unit = power_state.attributes.get("unit_of_measurement") if power_state else None
                command_power = charge_power * 1000.0 if (unit or "").lower().replace(" ", "") == "w" else charge_power
                await self._async_write_and_verify(
                    power_entity,
                    self.settings[CONF_CHARGE_POWER_SERVICE],
                    round(command_power, 2),
                    self.settings[CONF_CHARGE_POWER_FIELD],
                )
        except Exception as err:
            self._trip_control_interlock(f"command verification failed: {err}")
            try:
                await self._async_call_control(charge_entity, self.settings[CONF_GRID_CHARGE_OFF_SERVICE])
            except Exception as stop_err:
                _LOGGER.error("Fail-safe grid-charge stop also failed: %s", stop_err)
            raise HomeAssistantError(self.control_fault) from err
        _LOGGER.warning(
            "EXECUTION applied configured controls: target %.1f%%, grid charging enabled; reason=%s",
            target,
            self.last_reason,
        )

    async def async_restore_controls(self) -> None:
        """Restore only previously captured configured values at cheap-window end."""
        if not self._restore_states:
            return
        reserve = max(float(self.settings[CONF_RESERVE_SOC]), self._optional_float(CONF_MIN_SOC_ENTITY) or 0.0)
        max_soc_entity = self.settings.get(CONF_MAX_SOC_ENTITY)
        if max_soc_entity in self._restore_states:
            try:
                previous = max(reserve, min(100.0, float(self._restore_states[max_soc_entity])))
                await self._async_call_control(max_soc_entity, self.settings[CONF_TARGET_SOC_SERVICE], self.settings[CONF_TARGET_SOC_FIELD], previous)
            except (TypeError, ValueError):
                _LOGGER.error("Could not restore non-numeric max SoC value")
        charge_entity = self.settings.get(CONF_GRID_CHARGE_ENTITY)
        if charge_entity in self._restore_states:
            service = self.settings[CONF_GRID_CHARGE_ON_SERVICE] if self._restore_states[charge_entity] == "on" else self.settings[CONF_GRID_CHARGE_OFF_SERVICE]
            await self._async_call_control(charge_entity, service)
        mode_entity = self.settings.get(CONF_OPERATING_MODE_ENTITY)
        if mode_entity in self._restore_states:
            await self._async_call_control(
                mode_entity,
                self.settings[CONF_MODE_SERVICE],
                self.settings[CONF_MODE_FIELD],
                self.settings[CONF_NORMAL_MODE_OPTION],
            )
        power_entity = self.settings.get(CONF_CHARGE_POWER_ENTITY)
        if power_entity in self._restore_states:
            try:
                previous_power = float(self._restore_states[power_entity])
                await self._async_call_control(power_entity, self.settings[CONF_CHARGE_POWER_SERVICE], self.settings[CONF_CHARGE_POWER_FIELD], previous_power)
            except (TypeError, ValueError):
                _LOGGER.error("Could not restore non-numeric charge power value")
        self._restore_states = {}
        self._expected_controls = {}
        _LOGGER.warning("EXECUTION restored configured controls at cheap-window end")

    async def _async_call_control(self, entity_id: str, service_spec: str, field: str | None = None, value: str | float | None = None) -> None:
        domain, service = parse_service(service_spec)
        data: dict[str, Any] = {"entity_id": entity_id}
        if field and value is not None:
            data[field] = value
        await self.hass.services.async_call(domain, service, data, blocking=True)

    async def _async_write_and_verify(self, entity_id: str, service_spec: str, expected: str | float, field: str | None = None) -> None:
        await self._async_call_control(entity_id, service_spec, field, expected if field else None)
        await asyncio.sleep(float(self.settings[CONF_VERIFY_DELAY_SECONDS]))
        state = self.hass.states.get(entity_id)
        if state is None or state.state.lower() in _INVALID_STATES:
            raise HomeAssistantError(f"{entity_id} unavailable after command")
        tolerance = float(self.settings[CONF_COMMAND_TOLERANCE])
        if not state_matches(state.state, expected, tolerance):
            raise HomeAssistantError(
                f"{entity_id} returned {state.state!r}, expected {expected!r}; a device override or stale command is likely"
            )
        self._expected_controls[entity_id] = expected

    async def async_verify_active_controls(self) -> None:
        """Detect later device-side overrides without fighting protective logic."""
        if not self._expected_controls or self._execution_interlocked:
            return
        tolerance = float(self.settings[CONF_COMMAND_TOLERANCE])
        for entity_id, expected in self._expected_controls.items():
            state = self.hass.states.get(entity_id)
            if state is None or state.state.lower() in _INVALID_STATES:
                self._trip_control_interlock(f"active control {entity_id} became unavailable")
                return
            if not state_matches(state.state, expected, tolerance):
                self._trip_control_interlock(
                    f"active control {entity_id} changed to {state.state!r}; expected {expected!r}"
                )
                return

    def _trip_control_interlock(self, reason: str) -> None:
        self._execution_interlocked = True
        self.control_fault = reason
        self._expected_controls = {}
        _LOGGER.error("EXECUTION INTERLOCKED; advisory-only until explicitly re-enabled: %s", reason)

    def set_advisory_mode(self, advisory: bool) -> None:
        if advisory:
            self._execution_interlocked = False
            self.control_fault = None
        elif self._execution_interlocked:
            # Explicit re-enable acknowledges and clears the prior fault.
            self._execution_interlocked = False
            self.control_fault = None
