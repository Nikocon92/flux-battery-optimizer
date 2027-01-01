"""Sensors exposed by Flux Battery Optimizer."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FluxBatteryOptimizerCoordinator


@dataclass(frozen=True, kw_only=True)
class FluxSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Any], Any]


SENSORS = (
    FluxSensorDescription(key="target_soc_0500", translation_key="target_soc_0500", native_unit_of_measurement=PERCENTAGE, suggested_display_precision=1, value_fn=lambda result: result.target_soc_0500_percent),
    FluxSensorDescription(key="cheap_window_import", translation_key="cheap_window_import", native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR, device_class="energy", state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=2, value_fn=lambda result: result.cheap_window_import_kwh),
    FluxSensorDescription(key="average_charge_power", translation_key="average_charge_power", native_unit_of_measurement=UnitOfPower.KILO_WATT, device_class="power", state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=2, value_fn=lambda result: result.average_charge_power_kw),
    FluxSensorDescription(key="required_charge_power", translation_key="required_charge_power", native_unit_of_measurement=UnitOfPower.KILO_WATT, device_class="power", state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=2, value_fn=lambda result: result.required_charge_power_kw),
    FluxSensorDescription(key="forecast_min_soc", translation_key="forecast_min_soc", native_unit_of_measurement=PERCENTAGE, suggested_display_precision=1, value_fn=lambda result: result.forecast_min_soc_percent),
    FluxSensorDescription(key="expected_import_cost", translation_key="expected_import_cost", native_unit_of_measurement="tariff units", suggested_display_precision=3, value_fn=lambda result: result.expected_import_cost),
    FluxSensorDescription(key="expected_export_credit", translation_key="expected_export_credit", native_unit_of_measurement="tariff units", suggested_display_precision=3, value_fn=lambda result: result.expected_export_credit),
    FluxSensorDescription(key="expected_net_cost", translation_key="expected_net_cost", native_unit_of_measurement="tariff units", suggested_display_precision=3, value_fn=lambda result: result.expected_cost),
    FluxSensorDescription(key="confidence", translation_key="confidence", native_unit_of_measurement=PERCENTAGE, suggested_display_precision=0, value_fn=lambda result: result.confidence * 100.0),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [FluxPlanSensor(coordinator, entry, description) for description in SENSORS]
    entities.append(FluxScheduleSensor(coordinator, entry))
    async_add_entities(entities)


class FluxPlanSensor(CoordinatorEntity[FluxBatteryOptimizerCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, description: FluxSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": entry.title, "manufacturer": "Flux Battery Optimizer", "model": "Advisory planner"}

    @property
    def native_value(self):
        if self.coordinator.result is None:
            return None
        return self.entity_description.value_fn(self.coordinator.result)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "advisory_only": self.coordinator.advisory_only,
            "last_plan_at": self.coordinator.last_plan_at.isoformat() if self.coordinator.last_plan_at else None,
            "last_reason": self.coordinator.last_reason,
            "control_fault": self.coordinator.control_fault,
            "battery_export_advisory": bool(self.coordinator.settings.get("allow_battery_export", False)),
        }


class FluxScheduleSensor(CoordinatorEntity[FluxBatteryOptimizerCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "schedule"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_schedule"
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": entry.title, "manufacturer": "Flux Battery Optimizer", "model": "Advisory planner"}

    @property
    def native_value(self) -> str | None:
        if self.coordinator.result is None:
            return None
        state_summary = {
            "slots": len(self.coordinator.result.slots),
            "advisory": self.coordinator.advisory_only,
        }
        return json.dumps(state_summary, separators=(",", ":"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.coordinator.result is None:
            return {"advisory_only": self.coordinator.advisory_only}
        return {
            "schedule_json": self.coordinator.schedule_json,
            "schedule": [slot.as_dict() for slot in self.coordinator.result.slots],
            "explanation": list(self.coordinator.result.explanation),
            "advisory_only": self.coordinator.advisory_only,
            "last_plan_at": self.coordinator.last_plan_at.isoformat() if self.coordinator.last_plan_at else None,
            "control_fault": self.coordinator.control_fault,
            "battery_export_advisory": bool(self.coordinator.settings.get("allow_battery_export", False)),
        }
