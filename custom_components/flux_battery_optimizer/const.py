"""Constants for Flux Battery Optimizer."""
from __future__ import annotations

from typing import Final

DOMAIN: Final = "flux_battery_optimizer"
PLATFORMS: Final = ["sensor"]

CONF_NAME = "name"
CONF_SOLAR_FORECAST_ENTITIES = "solar_forecast_entities"
CONF_PV_POWER_ENTITY = "pv_power_entity"
CONF_PV_ENERGY_ENTITY = "pv_energy_entity"
CONF_GROSS_LOAD_ENTITY = "gross_load_entity"
CONF_GRID_POWER_ENTITY = "grid_power_entity"
CONF_BATTERY_SOC_ENTITY = "battery_soc_entity"
CONF_BATTERY_POWER_ENTITY = "battery_power_entity"
CONF_IMPORT_PRICE_ENTITY = "import_price_entity"
CONF_EXPORT_PRICE_ENTITY = "export_price_entity"
CONF_MIN_SOC_ENTITY = "min_soc_entity"
CONF_MAX_SOC_ENTITY = "max_soc_entity"
CONF_GRID_CHARGE_ENTITY = "grid_charge_entity"
CONF_OPERATING_MODE_ENTITY = "operating_mode_entity"
CONF_CHARGE_POWER_ENTITY = "charge_power_entity"
CONF_MONITORED_DEVICE_ENTITIES = "monitored_device_entities"
CONF_CHARGE_MODE_OPTION = "charge_mode_option"
CONF_NORMAL_MODE_OPTION = "normal_mode_option"
CONF_TARGET_SOC_SERVICE = "target_soc_service"
CONF_TARGET_SOC_FIELD = "target_soc_field"
CONF_GRID_CHARGE_ON_SERVICE = "grid_charge_on_service"
CONF_GRID_CHARGE_OFF_SERVICE = "grid_charge_off_service"
CONF_MODE_SERVICE = "mode_service"
CONF_MODE_FIELD = "mode_field"
CONF_CHARGE_POWER_SERVICE = "charge_power_service"
CONF_CHARGE_POWER_FIELD = "charge_power_field"
CONF_VERIFY_DELAY_SECONDS = "verify_delay_seconds"
CONF_COMMAND_TOLERANCE = "command_tolerance"

CONF_CAPACITY_KWH = "capacity_kwh"
CONF_RESERVE_SOC = "reserve_soc_percent"
CONF_MAX_CHARGE_KW = "max_charge_kw"
CONF_MAX_DISCHARGE_KW = "max_discharge_kw"
CONF_CHARGE_EFFICIENCY = "charge_efficiency"
CONF_DISCHARGE_EFFICIENCY = "discharge_efficiency"
CONF_CHEAP_START = "cheap_start"
CONF_CHEAP_END = "cheap_end"
CONF_REPLAN_TIME = "replan_time"
CONF_HISTORY_DAYS = "history_days"
CONF_STALE_MINUTES = "stale_minutes"
CONF_EVENT_ON_KW = "event_on_kw"
CONF_EVENT_OFF_KW = "event_off_kw"
CONF_EXECUTION_ENABLED = "execution_enabled"
CONF_ALLOW_BATTERY_EXPORT = "allow_battery_export"

DEFAULTS = {
    CONF_NAME: "Flux Battery Optimizer",
    CONF_CAPACITY_KWH: 21.0,
    CONF_RESERVE_SOC: 5.0,
    CONF_MAX_CHARGE_KW: 8.0,
    CONF_MAX_DISCHARGE_KW: 8.0,
    CONF_CHARGE_EFFICIENCY: 0.948683298,
    CONF_DISCHARGE_EFFICIENCY: 0.948683298,
    CONF_CHEAP_START: "02:00:00",
    CONF_CHEAP_END: "05:00:00",
    CONF_REPLAN_TIME: "01:30:00",
    CONF_HISTORY_DAYS: 28,
    CONF_STALE_MINUTES: 360,
    CONF_EVENT_ON_KW: 2.0,
    CONF_EVENT_OFF_KW: 1.0,
    CONF_EXECUTION_ENABLED: False,
    CONF_ALLOW_BATTERY_EXPORT: False,
    CONF_CHARGE_MODE_OPTION: "charge",
    CONF_NORMAL_MODE_OPTION: "self_consumption",
    CONF_TARGET_SOC_SERVICE: "number.set_value",
    CONF_TARGET_SOC_FIELD: "value",
    CONF_GRID_CHARGE_ON_SERVICE: "switch.turn_on",
    CONF_GRID_CHARGE_OFF_SERVICE: "switch.turn_off",
    CONF_MODE_SERVICE: "select.select_option",
    CONF_MODE_FIELD: "option",
    CONF_CHARGE_POWER_SERVICE: "number.set_value",
    CONF_CHARGE_POWER_FIELD: "value",
    CONF_VERIFY_DELAY_SECONDS: 15,
    CONF_COMMAND_TOLERANCE: 0.2,
}

ENTITY_ID_KEYS = {
    CONF_SOLAR_FORECAST_ENTITIES,
    CONF_PV_POWER_ENTITY,
    CONF_PV_ENERGY_ENTITY,
    CONF_GROSS_LOAD_ENTITY,
    CONF_GRID_POWER_ENTITY,
    CONF_BATTERY_SOC_ENTITY,
    CONF_BATTERY_POWER_ENTITY,
    CONF_IMPORT_PRICE_ENTITY,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_MIN_SOC_ENTITY,
    CONF_MAX_SOC_ENTITY,
    CONF_GRID_CHARGE_ENTITY,
    CONF_OPERATING_MODE_ENTITY,
    CONF_CHARGE_POWER_ENTITY,
    CONF_MONITORED_DEVICE_ENTITIES,
}

SERVICE_OPTIMIZE_NOW = "optimize_now"
SERVICE_APPLY_PLAN = "apply_plan"
SERVICE_SET_ADVISORY_MODE = "set_advisory_mode"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_ADVISORY = "advisory"
