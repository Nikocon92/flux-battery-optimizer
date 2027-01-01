from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pathlib
import sys
import unittest

CORE_PARENT = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "flux_battery_optimizer"
sys.path.insert(0, str(CORE_PARENT))

from core import PowerSample, detect_events, expected_event_kwh, forecast_load, learn_event_model, learn_load_model  # noqa: E402


class LearningTests(unittest.TestCase):
    def test_hysteresis_detects_one_device_event(self) -> None:
        start = datetime(2027, 1, 4, 7, 0, tzinfo=timezone.utc)
        powers = [0.0, 3.0, 3.2, 2.9, 2.8, 0.8, 0.2]
        samples = [PowerSample(start + timedelta(minutes=2 * index), value) for index, value in enumerate(powers)]
        events = detect_events(samples, on_threshold_kw=2.0, off_threshold_kw=1.0, minimum_duration_minutes=2)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].start, start + timedelta(minutes=2))
        self.assertGreater(events[0].energy_kwh, 0.0)
        self.assertGreaterEqual(events[0].peak_kw, 3.2)

    def test_event_model_probability_distribution_duration_and_energy(self) -> None:
        monday = datetime(2027, 1, 4, 7, 0, tzinfo=timezone.utc)
        observed = [(monday + timedelta(days=index)).date() for index in range(7)]
        events = []
        for day_offset in (0, 2):
            samples = [
                PowerSample(monday + timedelta(days=day_offset), 3.0),
                PowerSample(monday + timedelta(days=day_offset, minutes=10), 3.0),
                PowerSample(monday + timedelta(days=day_offset, minutes=12), 0.0),
            ]
            events.extend(detect_events(samples, 2.0, 1.0))
        model = learn_event_model(events, observed)
        self.assertEqual(model.observed_events, 2)
        self.assertAlmostEqual(model.probability_weekday, 2 / 5)
        self.assertAlmostEqual(model.expected_count_weekday, 2 / 5)
        self.assertAlmostEqual(sum(model.weekday_start_distribution), 1.0)
        self.assertGreater(model.mean_duration_minutes, 0)
        self.assertGreater(model.mean_energy_kwh, 0)
        expected = expected_event_kwh(model, monday.date())
        self.assertAlmostEqual(sum(expected), model.expected_count_weekday * model.mean_energy_kwh)

    def test_multiple_daily_events_and_zero_day_dilution(self) -> None:
        monday = datetime(2027, 1, 4, tzinfo=timezone.utc)
        samples = []
        for day_offset in (0, 1):
            day = monday + timedelta(days=day_offset)
            for hour in (7, 12, 19):
                samples.extend(
                    [
                        PowerSample(day.replace(hour=hour, minute=0), 3.0),
                        PowerSample(day.replace(hour=hour, minute=5), 3.0),
                        PowerSample(day.replace(hour=hour, minute=7), 0.0),
                    ]
                )
        events = detect_events(samples, 2.0, 1.0)
        self.assertEqual(len(events), 6)

        two_active_days = learn_event_model(
            events, [(monday + timedelta(days=offset)).date() for offset in (0, 1)]
        )
        self.assertAlmostEqual(two_active_days.expected_count_weekday, 3.0)
        self.assertAlmostEqual(
            sum(expected_event_kwh(two_active_days, monday.date())),
            3.0 * two_active_days.mean_energy_kwh,
        )

        with_zero_day = learn_event_model(
            events, [(monday + timedelta(days=offset)).date() for offset in (0, 1, 2)]
        )
        self.assertAlmostEqual(with_zero_day.probability_weekday, 2 / 3)
        self.assertAlmostEqual(with_zero_day.expected_count_weekday, 2.0)
        self.assertAlmostEqual(
            sum(expected_event_kwh(with_zero_day, monday.date())),
            2.0 * with_zero_day.mean_energy_kwh,
        )

    def test_weekday_weekend_profiles_reproduce_known_daily_totals(self) -> None:
        start = datetime(2027, 1, 4, tzinfo=timezone.utc)
        cheap_total = 1.8777
        outside_total = 19.1928
        samples = []
        for day_offset in range(14):
            day_start = start + timedelta(days=day_offset)
            multiplier = 1.2 if day_start.weekday() >= 5 else 1.0
            for slot in range(48):
                kwh = (cheap_total / 6 if 4 <= slot < 10 else outside_total / 42) * multiplier
                samples.append(PowerSample(day_start + timedelta(minutes=30 * slot), kwh / 0.5))
        model = learn_load_model(samples)
        self.assertAlmostEqual(sum(model.weekday_kwh), 21.0705, places=4)
        self.assertAlmostEqual(sum(model.weekend_kwh), 21.0705 * 1.2, places=4)
        self.assertEqual(model.observed_days, 14)
        self.assertGreater(model.confidence, 0.4)

    def test_monitored_event_is_separated_then_added_probabilistically(self) -> None:
        monday = datetime(2027, 1, 4, tzinfo=timezone.utc)
        gross = []
        device = []
        for day_offset in range(5):
            day = monday + timedelta(days=day_offset)
            for slot in range(48):
                gross.append(PowerSample(day + timedelta(minutes=30 * slot), 1.0))
            # A daily 3 kW shower around 07:00 is included in gross load.
            for minute, power in ((0, 3.0), (10, 3.0), (12, 0.0)):
                stamp = day.replace(hour=7, minute=minute)
                device.append(PowerSample(stamp, power))
                gross.append(PowerSample(stamp, 1.0 + power))
        model = learn_load_model(gross, {"sensor.shower": device})
        self.assertEqual(model.event_models["sensor.shower"].observed_events, 5)
        self.assertLess(model.weekday_kwh[14], 2.0)
        predicted = forecast_load(model, [monday.replace(hour=7, minute=0)])
        self.assertGreater(predicted[0], model.weekday_kwh[14])

    def test_under_threshold_monitored_device_remains_in_aggregate_profile(self) -> None:
        monday = datetime(2027, 1, 4, tzinfo=timezone.utc)
        gross = []
        device = []
        starts = []
        for day_offset in range(5):
            day = monday + timedelta(days=day_offset)
            for slot in range(48):
                stamp = day + timedelta(minutes=30 * slot)
                gross.append(PowerSample(stamp, 1.5))
                device.append(PowerSample(stamp, 0.5))
                if day_offset == 0:
                    starts.append(stamp)
        model = learn_load_model(
            gross,
            {"sensor.low_power_device": device},
            event_on_threshold_kw=2.0,
            event_off_threshold_kw=1.0,
        )
        self.assertEqual(model.event_models["sensor.low_power_device"].observed_events, 0)
        # 1.5 kW for each 30-minute slot remains in the aggregate forecast.
        self.assertAlmostEqual(sum(model.weekday_kwh), 36.0)
        self.assertAlmostEqual(sum(forecast_load(model, starts)), 36.0)

    def test_threshold_validation(self) -> None:
        with self.assertRaises(ValueError):
            detect_events([], on_threshold_kw=1, off_threshold_kw=1)


if __name__ == "__main__":
    unittest.main()
