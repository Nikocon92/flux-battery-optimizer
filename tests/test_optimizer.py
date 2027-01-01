from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pathlib
import sys
import unittest

CORE_PARENT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "flux_battery_optimizer"
sys.path.insert(0, str(CORE_PARENT))

from core import BatterySpec, OptimizerConfig, SlotForecast, optimize_schedule, parse_service, state_matches, with_hard_reserve  # noqa: E402


class OptimizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = datetime(2027, 1, 4, tzinfo=timezone.utc)

    def test_flux_arbitrage_respects_limits_and_reserve(self) -> None:
        cheap_total = 1.8777
        outside_total = 19.1928
        slots = []
        for index in range(48):
            cheap = 4 <= index < 10
            load = cheap_total / 6 if cheap else outside_total / 42
            slots.append(
                SlotForecast(
                    start=self.start + timedelta(minutes=30 * index),
                    load_kwh=load,
                    solar_kwh=0.0,
                    import_price=0.10 if cheap else 0.35,
                    export_price=0.05,
                )
            )
        battery = BatterySpec(
            capacity_kwh=21.0,
            min_soc_percent=5.0,
            max_soc_percent=100.0,
            max_charge_kw=8.0,
            max_discharge_kw=8.0,
            charge_efficiency=0.948683298,
            discharge_efficiency=0.948683298,
        )
        result = optimize_schedule(slots, 5.0, battery, OptimizerConfig(energy_step_kwh=0.25))
        self.assertAlmostEqual(sum(slot.load_kwh for slot in slots), 21.0705, places=4)
        self.assertGreater(result.target_soc_0500_percent, 5.0)
        self.assertGreater(result.cheap_window_import_kwh, cheap_total)
        self.assertGreater(result.required_charge_power_kw, 0.0)
        self.assertLessEqual(result.required_charge_power_kw, 8.0 + 1e-6)
        self.assertGreaterEqual(result.forecast_min_soc_percent, 5.0 - 1e-6)
        self.assertTrue(all(5.0 - 1e-6 <= slot.end_soc_percent <= 100.0 + 1e-6 for slot in result.slots))

    def test_solar_surplus_can_charge_when_grid_charge_disabled(self) -> None:
        slots = [
            SlotForecast(self.start, 0.0, 4.0, 0.30, 0.02),
            SlotForecast(self.start + timedelta(minutes=30), 3.0, 0.0, 0.30, 0.02),
        ]
        result = optimize_schedule(
            slots,
            20.0,
            BatterySpec(capacity_kwh=10, min_soc_percent=10, max_charge_kw=4, max_discharge_kw=4),
            OptimizerConfig(allow_grid_charge=False, energy_step_kwh=0.1),
        )
        self.assertEqual(result.slots[0].action, "charge")
        self.assertEqual(result.slots[1].action, "discharge")
        self.assertAlmostEqual(result.slots[0].grid_import_kwh, 0.0, places=6)

    def test_grid_battery_charging_is_limited_to_cheap_window_by_default(self) -> None:
        slots = [
            SlotForecast(self.start.replace(hour=12), 0.0, 0.0, 0.01, 0.0),
            SlotForecast(self.start.replace(hour=12, minute=30), 2.0, 0.0, 0.50, 0.0),
        ]
        battery = BatterySpec(capacity_kwh=10, min_soc_percent=10, max_charge_kw=4, max_discharge_kw=4, charge_efficiency=1.0, discharge_efficiency=1.0)
        constrained = optimize_schedule(slots, 10.0, battery, OptimizerConfig(energy_step_kwh=0.1))
        self.assertGreaterEqual(constrained.slots[0].battery_ac_kwh, 0.0)
        enabled = optimize_schedule(
            slots,
            10.0,
            battery,
            OptimizerConfig(energy_step_kwh=0.1, allow_grid_charge_outside_cheap=True),
        )
        self.assertLess(enabled.slots[0].battery_ac_kwh, 0.0)

    def test_battery_export_is_disabled_by_default_and_explicit_when_enabled(self) -> None:
        slot = SlotForecast(self.start.replace(hour=12), 0.0, 0.0, 0.10, 0.80)
        battery = BatterySpec(capacity_kwh=10, min_soc_percent=10, max_charge_kw=4, max_discharge_kw=4, charge_efficiency=1.0, discharge_efficiency=1.0)
        constrained = optimize_schedule([slot], 100.0, battery, OptimizerConfig(energy_step_kwh=0.1))
        self.assertAlmostEqual(constrained.slots[0].battery_ac_kwh, 0.0)
        self.assertAlmostEqual(constrained.slots[0].grid_export_kwh, 0.0)
        enabled = optimize_schedule(
            [slot],
            100.0,
            battery,
            OptimizerConfig(energy_step_kwh=0.1, allow_battery_export=True),
        )
        self.assertGreater(enabled.slots[0].battery_ac_kwh, 0.0)
        self.assertGreater(enabled.slots[0].grid_export_kwh, 0.0)

    def test_natural_solar_export_remains_allowed(self) -> None:
        slot = SlotForecast(self.start.replace(hour=12), 0.0, 2.0, 0.30, 0.10)
        battery = BatterySpec(capacity_kwh=10, min_soc_percent=10, max_soc_percent=20, max_charge_kw=0, max_discharge_kw=4)
        result = optimize_schedule([slot], 20.0, battery, OptimizerConfig(energy_step_kwh=0.1))
        self.assertAlmostEqual(result.slots[0].battery_ac_kwh, 0.0)
        self.assertAlmostEqual(result.slots[0].grid_export_kwh, 2.0)

    def test_zero_export_price_supports_self_consumption_planning(self) -> None:
        slots = [
            SlotForecast(self.start.replace(hour=12), 0.0, 2.0, 0.30, 0.0),
            SlotForecast(self.start.replace(hour=12, minute=30), 1.0, 0.0, 0.30, 0.0),
        ]
        battery = BatterySpec(
            capacity_kwh=10,
            min_soc_percent=10,
            max_charge_kw=4,
            max_discharge_kw=4,
            charge_efficiency=1.0,
            discharge_efficiency=1.0,
        )
        result = optimize_schedule(
            slots,
            10.0,
            battery,
            OptimizerConfig(allow_grid_charge=False, energy_step_kwh=0.1),
        )
        self.assertEqual(result.slots[0].action, "charge")
        self.assertEqual(result.slots[1].action, "discharge")
        self.assertAlmostEqual(result.expected_export_credit, 0.0)
        self.assertAlmostEqual(result.slots[1].grid_import_kwh, 0.0)

    def test_hard_reserve_only_raises_reserve(self) -> None:
        battery = BatterySpec(min_soc_percent=10)
        self.assertEqual(with_hard_reserve(battery, 5).min_soc_percent, 10)
        self.assertEqual(with_hard_reserve(battery, 20).min_soc_percent, 20)

    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            optimize_schedule([], 50, BatterySpec())
        with self.assertRaises(ValueError):
            BatterySpec(charge_efficiency=0).validate()

    def test_generic_control_mapping_and_verification(self) -> None:
        self.assertEqual(parse_service("number.set_value"), ("number", "set_value"))
        with self.assertRaises(ValueError):
            parse_service("not-a-service")
        self.assertTrue(state_matches("79.9", 80.0, tolerance=0.2))
        self.assertFalse(state_matches("79.0", 80.0, tolerance=0.2))
        self.assertTrue(state_matches("Third-Party Controlled", "third-party controlled"))


if __name__ == "__main__":
    unittest.main()
