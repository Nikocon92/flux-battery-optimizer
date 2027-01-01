from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest


ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "flux_battery_optimizer"
_UNSET = object()


class _Marker:
    def __init__(self, key, default=_UNSET, description=None):
        self.key = key
        self.default = default
        self.description = description or {}


class _Required(_Marker):
    pass


class _Optional(_Marker):
    pass


class _Schema:
    def __init__(self, schema):
        self.schema = schema


class _Selector:
    def __init__(self, config=None):
        self.config = config


class _SelectorConfig:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _FlowBase:
    def async_show_form(self, *, step_id, data_schema, errors=None):
        return {
            "type": "form",
            "step_id": step_id,
            "data_schema": data_schema,
            "errors": errors or {},
        }

    def async_create_entry(self, *, title, data):
        return {"type": "create_entry", "title": title, "data": data}


class _ConfigFlow(_FlowBase):
    def __init_subclass__(cls, *, domain=None, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.domain = domain


class _OptionsFlow(_FlowBase):
    @property
    def config_entry(self):
        """Model the read-only config entry property supplied by current HA."""
        return self.hass.config_entries.entry


class _ConfigEntries:
    ConfigFlow = _ConfigFlow
    OptionsFlow = _OptionsFlow


class _EntryManager:
    def __init__(self, entry):
        self.entry = entry
        self.updates = []

    def async_update_entry(self, entry, **changes):
        self.updates.append(changes)
        for key, value in changes.items():
            setattr(entry, key, value)
        return True


def _callback(func):
    return func


def _install_stubs():
    voluptuous = ModuleType("voluptuous")
    voluptuous.Required = _Required
    voluptuous.Optional = _Optional
    voluptuous.Schema = _Schema
    sys.modules["voluptuous"] = voluptuous

    selector = ModuleType("homeassistant.helpers.selector")
    selector.EntitySelector = _Selector
    selector.EntitySelectorConfig = _SelectorConfig
    selector.NumberSelector = _Selector
    selector.NumberSelectorConfig = _SelectorConfig
    selector.NumberSelectorMode = SimpleNamespace(BOX="box")
    selector.TimeSelector = _Selector

    homeassistant = ModuleType("homeassistant")
    homeassistant.config_entries = _ConfigEntries
    const = ModuleType("homeassistant.const")
    const.CONF_NAME = "name"
    core = ModuleType("homeassistant.core")
    core.callback = _callback
    helpers = ModuleType("homeassistant.helpers")
    helpers.selector = selector
    sys.modules.update(
        {
            "homeassistant": homeassistant,
            "homeassistant.const": const,
            "homeassistant.core": core,
            "homeassistant.helpers": helpers,
            "homeassistant.helpers.selector": selector,
        }
    )

    custom_components = sys.modules.setdefault(
        "custom_components", ModuleType("custom_components")
    )
    custom_components.__path__ = [str(ROOT / "custom_components")]
    package_name = "custom_components.flux_battery_optimizer"
    package = ModuleType(package_name)
    package.__path__ = [str(INTEGRATION)]
    sys.modules[package_name] = package

    const_name = f"{package_name}.const"
    const_spec = importlib.util.spec_from_file_location(const_name, INTEGRATION / "const.py")
    const_module = importlib.util.module_from_spec(const_spec)
    sys.modules[const_name] = const_module
    assert const_spec.loader is not None
    const_spec.loader.exec_module(const_module)

    core_module = ModuleType(f"{package_name}.core")

    def parse_service(value):
        if not isinstance(value, str) or value.count(".") != 1:
            raise ValueError("service must be domain.service")
        domain, service = value.split(".")
        if not domain or not service or " " in value:
            raise ValueError("service must be domain.service")
        return domain, service

    core_module.parse_service = parse_service
    sys.modules[core_module.__name__] = core_module

    flow_name = f"{package_name}.config_flow"
    flow_spec = importlib.util.spec_from_file_location(
        flow_name, INTEGRATION / "config_flow.py"
    )
    flow_module = importlib.util.module_from_spec(flow_spec)
    sys.modules[flow_name] = flow_module
    assert flow_spec.loader is not None
    flow_spec.loader.exec_module(flow_module)
    return flow_module, const_module


FLOW, CONST = _install_stubs()


def _schema_value(schema, key):
    for marker in schema.schema:
        if marker.key != key:
            continue
        if "suggested_value" in marker.description:
            return marker.description["suggested_value"]
        if marker.default is not _UNSET:
            return marker.default
        return _UNSET
    raise AssertionError(f"{key} is absent from schema")


def _entity_data(name="House battery"):
    return {
        CONST.CONF_NAME: name,
        CONST.CONF_GROSS_LOAD_ENTITY: "sensor.gross_load",
        CONST.CONF_BATTERY_SOC_ENTITY: "sensor.battery_soc",
        CONST.CONF_IMPORT_PRICE_ENTITY: "sensor.import_price",
        CONST.CONF_EXPORT_PRICE_ENTITY: "sensor.export_price",
        CONST.CONF_SOLAR_FORECAST_ENTITIES: ["sensor.solar_forecast"],
        CONST.CONF_PV_POWER_ENTITY: "sensor.pv_power",
        CONST.CONF_PV_ENERGY_ENTITY: "sensor.pv_energy",
        CONST.CONF_GRID_POWER_ENTITY: "sensor.grid_power",
        CONST.CONF_BATTERY_POWER_ENTITY: "sensor.battery_power",
        CONST.CONF_MIN_SOC_ENTITY: "number.minimum_soc",
        CONST.CONF_MAX_SOC_ENTITY: "number.maximum_soc",
        CONST.CONF_GRID_CHARGE_ENTITY: "switch.grid_charge",
        CONST.CONF_OPERATING_MODE_ENTITY: "select.operating_mode",
        CONST.CONF_CHARGE_POWER_ENTITY: "number.charge_power",
        CONST.CONF_MONITORED_DEVICE_ENTITIES: ["sensor.shower"],
    }


def _option_data():
    return {key: value for key, value in CONST.DEFAULTS.items() if key != CONST.CONF_NAME}


def _new_flow(data=None, options=None):
    entry = SimpleNamespace(
        data=dict(data or _entity_data()),
        options=dict(options or _option_data()),
        title="Old title",
    )
    manager = _EntryManager(entry)
    flow = FLOW.FluxBatteryOptimizerConfigFlow.async_get_options_flow(entry)
    flow.hass = SimpleNamespace(config_entries=manager)
    return flow, entry, manager


class OptionsFlowRegressionTests(unittest.TestCase):
    def test_factory_uses_ha_injected_read_only_config_entry(self):
        flow, entry, _ = _new_flow()

        self.assertIsInstance(flow, FLOW.FluxBatteryOptimizerOptionsFlow)
        self.assertIs(flow.config_entry, entry)
        self.assertNotIn("config_entry", flow.__dict__)
        self.assertNotIn("__init__", FLOW.FluxBatteryOptimizerOptionsFlow.__dict__)

    def test_all_entity_and_option_values_are_prepopulated(self):
        flow, entry, manager = _new_flow()

        entity_form = asyncio.run(flow.async_step_init())
        self.assertEqual(entity_form["step_id"], "init")
        for key, value in entry.data.items():
            self.assertEqual(_schema_value(entity_form["data_schema"], key), value)

        settings_form = asyncio.run(flow.async_step_init(dict(entry.data)))
        self.assertEqual(settings_form["step_id"], "settings")
        self.assertEqual(manager.updates, [])
        for key, value in entry.options.items():
            self.assertEqual(_schema_value(settings_form["data_schema"], key), value)

    def test_only_final_valid_submission_updates_data_options_and_title(self):
        flow, entry, manager = _new_flow()
        changed_entities = _entity_data("Renamed optimizer")
        changed_entities[CONST.CONF_EXPORT_PRICE_ENTITY] = ""

        settings_form = asyncio.run(flow.async_step_init(changed_entities))
        self.assertEqual(settings_form["step_id"], "settings")
        self.assertEqual(manager.updates, [])

        invalid_options = _option_data()
        invalid_options[CONST.CONF_EVENT_OFF_KW] = 3.0
        invalid_options[CONST.CONF_EVENT_ON_KW] = 2.0
        invalid_options[CONST.CONF_CHARGE_MODE_OPTION] = "custom_charge"
        invalid_form = asyncio.run(flow.async_step_settings(invalid_options))
        self.assertEqual(
            invalid_form["errors"],
            {CONST.CONF_EVENT_OFF_KW: "off_not_below_on"},
        )
        self.assertEqual(
            _schema_value(
                invalid_form["data_schema"], CONST.CONF_CHARGE_MODE_OPTION
            ),
            "custom_charge",
        )
        self.assertEqual(manager.updates, [])
        self.assertEqual(entry.title, "Old title")

        valid_options = _option_data()
        valid_options[CONST.CONF_CAPACITY_KWH] = 24.5
        valid_options[CONST.CONF_CHARGE_MODE_OPTION] = ""
        result = asyncio.run(flow.async_step_settings(valid_options))

        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"], valid_options)
        self.assertEqual(len(manager.updates), 1)
        self.assertEqual(
            manager.updates[0],
            {
                "title": "Renamed optimizer",
                "data": changed_entities,
                "options": valid_options,
            },
        )
        self.assertEqual(entry.title, "Renamed optimizer")
        self.assertEqual(entry.data[CONST.CONF_EXPORT_PRICE_ENTITY], "")
        self.assertEqual(entry.options[CONST.CONF_CHARGE_MODE_OPTION], "")

    def test_validation_preserves_service_input_without_committing(self):
        flow, entry, manager = _new_flow()
        asyncio.run(flow.async_step_init(dict(entry.data)))
        invalid_options = _option_data()
        invalid_options[CONST.CONF_MODE_SERVICE] = "not-a-service"

        result = asyncio.run(flow.async_step_settings(invalid_options))

        self.assertEqual(
            result["errors"], {CONST.CONF_MODE_SERVICE: "invalid_service"}
        )
        self.assertEqual(
            _schema_value(result["data_schema"], CONST.CONF_MODE_SERVICE),
            "not-a-service",
        )
        self.assertEqual(manager.updates, [])

    def test_too_many_devices_does_not_advance_or_commit(self):
        flow, _, manager = _new_flow()
        entities = _entity_data()
        entities[CONST.CONF_MONITORED_DEVICE_ENTITIES] = [
            f"sensor.device_{index}" for index in range(31)
        ]

        result = asyncio.run(flow.async_step_init(entities))

        self.assertEqual(result["step_id"], "init")
        self.assertEqual(
            result["errors"],
            {CONST.CONF_MONITORED_DEVICE_ENTITIES: "too_many_devices"},
        )
        self.assertEqual(
            _schema_value(
                result["data_schema"], CONST.CONF_MONITORED_DEVICE_ENTITIES
            ),
            entities[CONST.CONF_MONITORED_DEVICE_ENTITIES],
        )
        self.assertEqual(manager.updates, [])

    def test_no_duplicate_native_reconfigure_flow_is_exposed(self):
        self.assertFalse(
            hasattr(FLOW.FluxBatteryOptimizerConfigFlow, "async_step_reconfigure")
        )


if __name__ == "__main__":
    unittest.main()
