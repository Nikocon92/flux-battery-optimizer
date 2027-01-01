"""Recorder-independent half-hour load profile and recurring-event learning."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
from statistics import fmean, pstdev
from typing import Iterable


@dataclass(frozen=True)
class PowerSample:
    timestamp: datetime
    power_kw: float


@dataclass(frozen=True)
class DeviceEvent:
    start: datetime
    end: datetime
    energy_kwh: float
    peak_kw: float

    @property
    def duration_minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60.0


@dataclass(frozen=True)
class EventModel:
    probability_weekday: float
    probability_weekend: float
    expected_count_weekday: float
    expected_count_weekend: float
    weekday_start_distribution: tuple[float, ...]
    weekend_start_distribution: tuple[float, ...]
    mean_duration_minutes: float
    mean_energy_kwh: float
    observed_events: int


@dataclass(frozen=True)
class LoadModel:
    weekday_kwh: tuple[float, ...]
    weekend_kwh: tuple[float, ...]
    confidence: float
    observed_days: int
    event_models: dict[str, EventModel]


def _slot_index(timestamp: datetime, slot_minutes: int) -> int:
    return (timestamp.hour * 60 + timestamp.minute) // slot_minutes


def _is_weekend(day: date) -> bool:
    return day.weekday() >= 5


def detect_events(
    samples: Iterable[PowerSample],
    on_threshold_kw: float = 2.0,
    off_threshold_kw: float = 1.0,
    minimum_duration_minutes: float = 2.0,
    maximum_gap_minutes: float = 10.0,
) -> list[DeviceEvent]:
    """Detect events using stateful threshold hysteresis and trapezoidal energy."""
    if off_threshold_kw >= on_threshold_kw:
        raise ValueError("off_threshold_kw must be below on_threshold_kw")
    ordered = sorted(samples, key=lambda sample: sample.timestamp)
    events: list[DeviceEvent] = []
    active: list[PowerSample] = []
    for sample in ordered:
        power = max(0.0, sample.power_kw)
        normalized = PowerSample(sample.timestamp, power)
        if active and (sample.timestamp - active[-1].timestamp).total_seconds() / 60 > maximum_gap_minutes:
            _finish_event(active, events, minimum_duration_minutes)
            active = []
        if not active:
            if power >= on_threshold_kw:
                active = [normalized]
        else:
            active.append(normalized)
            if power <= off_threshold_kw:
                _finish_event(active, events, minimum_duration_minutes)
                active = []
    if active:
        _finish_event(active, events, minimum_duration_minutes)
    return events


def _finish_event(active: list[PowerSample], events: list[DeviceEvent], minimum_minutes: float) -> None:
    if len(active) < 2:
        return
    duration = (active[-1].timestamp - active[0].timestamp).total_seconds() / 60.0
    if duration < minimum_minutes:
        return
    energy = 0.0
    for left, right in zip(active, active[1:]):
        hours = (right.timestamp - left.timestamp).total_seconds() / 3600.0
        energy += (left.power_kw + right.power_kw) * 0.5 * max(0.0, hours)
    events.append(
        DeviceEvent(
            start=active[0].timestamp,
            end=active[-1].timestamp,
            energy_kwh=energy,
            peak_kw=max(sample.power_kw for sample in active),
        )
    )


def learn_event_model(events: Iterable[DeviceEvent], observed_dates: Iterable[date], slot_minutes: int = 30) -> EventModel:
    """Learn day-type occurrence, daily count, timing, duration, and energy."""
    slots = 24 * 60 // slot_minutes
    event_list = list(events)
    observed = set(observed_dates)
    weekday_days = {day for day in observed if not _is_weekend(day)}
    weekend_days = observed - weekday_days
    weekday_event_days = {event.start.date() for event in event_list if not _is_weekend(event.start.date())}
    weekend_event_days = {event.start.date() for event in event_list if _is_weekend(event.start.date())}
    weekday_counts = [0.0] * slots
    weekend_counts = [0.0] * slots
    for event in event_list:
        target = weekend_counts if _is_weekend(event.start.date()) else weekday_counts
        target[_slot_index(event.start, slot_minutes)] += 1.0

    def normalize(values: list[float]) -> tuple[float, ...]:
        total = sum(values)
        return tuple(value / total for value in values) if total else tuple(0.0 for _ in values)

    return EventModel(
        probability_weekday=len(weekday_event_days) / len(weekday_days) if weekday_days else 0.0,
        probability_weekend=len(weekend_event_days) / len(weekend_days) if weekend_days else 0.0,
        expected_count_weekday=sum(weekday_counts) / len(weekday_days) if weekday_days else 0.0,
        expected_count_weekend=sum(weekend_counts) / len(weekend_days) if weekend_days else 0.0,
        weekday_start_distribution=normalize(weekday_counts),
        weekend_start_distribution=normalize(weekend_counts),
        mean_duration_minutes=fmean(event.duration_minutes for event in event_list) if event_list else 0.0,
        mean_energy_kwh=fmean(event.energy_kwh for event in event_list) if event_list else 0.0,
        observed_events=len(event_list),
    )


def learn_load_model(
    gross_samples: Iterable[PowerSample],
    device_samples: dict[str, Iterable[PowerSample]] | None = None,
    slot_minutes: int = 30,
    event_on_threshold_kw: float = 2.0,
    event_off_threshold_kw: float = 1.0,
) -> LoadModel:
    """Build separate weekday/weekend base profiles and recurring event models.

    Input values are gross power in kW. Monitored-device power is subtracted
    slot-by-slot from gross history before the base profile is learned. Its
    expected event energy is then added probabilistically by ``forecast_load``.
    """
    gross = sorted(gross_samples, key=lambda sample: sample.timestamp)
    slots = 24 * 60 // slot_minutes
    buckets: dict[tuple[bool, int], list[float]] = defaultdict(list)
    dates: set[date] = set()
    daily_slots: dict[tuple[date, int], list[float]] = defaultdict(list)
    for sample in gross:
        if not math.isfinite(sample.power_kw) or sample.power_kw < 0:
            continue
        day = sample.timestamp.date()
        slot = _slot_index(sample.timestamp, slot_minutes)
        dates.add(day)
        daily_slots[(day, slot)].append(sample.power_kw)

    device_slot_power: dict[tuple[date, int], float] = defaultdict(float)
    event_models: dict[str, EventModel] = {}
    for entity_id, raw_samples in (device_samples or {}).items():
        samples = [sample for sample in raw_samples if math.isfinite(sample.power_kw) and sample.power_kw >= 0]
        events = detect_events(samples, event_on_threshold_kw, event_off_threshold_kw)
        event_model = learn_event_model(events, dates, slot_minutes)
        event_models[entity_id] = event_model
        # Subtract a monitored device from the aggregate baseline only when its
        # detected events will be added back by the event forecast. A steady or
        # under-threshold device remains represented by gross load.
        if event_model.observed_events:
            per_slot: dict[tuple[date, int], list[float]] = defaultdict(list)
            for sample in samples:
                per_slot[(sample.timestamp.date(), _slot_index(sample.timestamp, slot_minutes))].append(sample.power_kw)
            for key, powers in per_slot.items():
                device_slot_power[key] += fmean(powers)

    slot_hours = slot_minutes / 60.0
    for (day, slot), powers in daily_slots.items():
        base_power = max(0.0, fmean(powers) - device_slot_power[(day, slot)])
        buckets[(_is_weekend(day), slot)].append(base_power * slot_hours)

    all_values = [value for values in buckets.values() for value in values]
    fallback = fmean(all_values) if all_values else 0.0

    def profile(weekend: bool) -> tuple[float, ...]:
        return tuple(fmean(buckets[(weekend, slot)]) if buckets[(weekend, slot)] else fallback for slot in range(slots))

    day_coverage = min(1.0, len(dates) / 28.0)
    covered_slots = sum(1 for values in buckets.values() if values)
    slot_coverage = covered_slots / (slots * 2)
    variability = pstdev(all_values) / fmean(all_values) if len(all_values) > 1 and fmean(all_values) > 0 else 1.0
    stability = 1.0 / (1.0 + variability)
    confidence = max(0.0, min(1.0, 0.5 * day_coverage + 0.3 * slot_coverage + 0.2 * stability))
    return LoadModel(
        weekday_kwh=profile(False),
        weekend_kwh=profile(True),
        confidence=confidence,
        observed_days=len(dates),
        event_models=event_models,
    )


def expected_event_kwh(model: EventModel, target_day: date, slot_minutes: int = 30) -> tuple[float, ...]:
    """Spread expected daily event count and energy across learned start slots."""
    distribution = model.weekend_start_distribution if _is_weekend(target_day) else model.weekday_start_distribution
    expected_count = model.expected_count_weekend if _is_weekend(target_day) else model.expected_count_weekday
    slots = len(distribution)
    output = [0.0] * slots
    duration_slots = max(1, math.ceil(model.mean_duration_minutes / slot_minutes))
    for start_slot, start_probability in enumerate(distribution):
        event_energy = expected_count * start_probability * model.mean_energy_kwh
        for offset in range(duration_slots):
            output[(start_slot + offset) % slots] += event_energy / duration_slots
    return tuple(output)


def forecast_load(model: LoadModel, starts: Iterable[datetime], slot_minutes: int = 30) -> list[float]:
    """Return profile load for arbitrary local slot starts."""
    result: list[float] = []
    event_cache: dict[date, tuple[float, ...]] = {}
    for start in starts:
        slot = _slot_index(start, slot_minutes)
        base = model.weekend_kwh[slot] if _is_weekend(start.date()) else model.weekday_kwh[slot]
        if start.date() not in event_cache:
            combined = [0.0] * len(model.weekday_kwh)
            for event_model in model.event_models.values():
                expected = expected_event_kwh(event_model, start.date(), slot_minutes)
                for index, value in enumerate(expected):
                    combined[index] += value
            event_cache[start.date()] = tuple(combined)
        result.append(max(0.0, base + event_cache[start.date()][slot]))
    return result
