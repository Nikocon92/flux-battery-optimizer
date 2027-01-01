"""Deterministic least-cost battery optimizer with no external dependencies."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
import math

from .models import (
    BatterySpec,
    OptimizationResult,
    OptimizerConfig,
    ScheduleSlot,
    SlotForecast,
)

_EPS = 1e-9


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _cheap(start_hour: float, end_hour: float, hour: float) -> bool:
    if start_hour < end_hour:
        return start_hour <= hour < end_hour
    return hour >= start_hour or hour < end_hour


def optimize_schedule(
    forecasts: list[SlotForecast],
    initial_soc_percent: float,
    battery: BatterySpec,
    config: OptimizerConfig | None = None,
    confidence: float = 1.0,
) -> OptimizationResult:
    """Return the globally least-cost feasible trajectory on a quantized energy grid.

    Positive ``battery_ac_kwh`` means discharge; negative means charging. By
    default grid-supplied charging is limited to the configured cheap window and
    battery discharge cannot exceed house net demand. Solar-surplus charging and
    natural solar export remain available in every slot.
    """
    if not forecasts:
        raise ValueError("at least one forecast slot is required")
    config = config or OptimizerConfig()
    battery.validate()
    config.validate()

    hours = config.slot_minutes / 60.0
    min_energy = battery.capacity_kwh * battery.min_soc_percent / 100.0
    max_energy = battery.capacity_kwh * battery.max_soc_percent / 100.0
    initial_energy = battery.capacity_kwh * _clamp(
        initial_soc_percent, battery.min_soc_percent, battery.max_soc_percent
    ) / 100.0

    # Include exact boundaries and initial energy alongside the regular grid.
    levels = {min_energy, max_energy, initial_energy}
    count = int(math.ceil((max_energy - min_energy) / config.energy_step_kwh))
    for index in range(count + 1):
        levels.add(min(max_energy, min_energy + index * config.energy_step_kwh))
    energy_levels = sorted(levels)

    max_charge_energy = battery.max_charge_kw * hours
    max_discharge_energy = battery.max_discharge_kw * hours
    costs: dict[float, float] = {initial_energy: 0.0}
    parents: list[dict[float, tuple[float, float, float, float]]] = []

    for forecast in forecasts:
        next_costs: dict[float, float] = {}
        parent: dict[float, tuple[float, float, float, float]] = {}
        net_demand = forecast.load_kwh - forecast.solar_kwh
        local_hour = forecast.start.hour + forecast.start.minute / 60.0
        is_cheap = _cheap(config.cheap_start_hour, config.cheap_end_hour, local_hour)
        for before, accumulated in costs.items():
            for after in energy_levels:
                delta = after - before
                if delta > max_charge_energy * battery.charge_efficiency + _EPS:
                    continue
                if -delta > max_discharge_energy / battery.discharge_efficiency + _EPS:
                    continue
                if delta > _EPS:
                    charge_ac = delta / battery.charge_efficiency
                    solar_surplus = max(0.0, -net_demand)
                    grid_charge_allowed = config.allow_grid_charge and (
                        is_cheap or config.allow_grid_charge_outside_cheap
                    )
                    if charge_ac > solar_surplus + _EPS and not grid_charge_allowed:
                        continue
                    battery_ac = -charge_ac
                elif delta < -_EPS:
                    battery_ac = (-delta) * battery.discharge_efficiency
                    if not config.allow_battery_export and battery_ac > max(0.0, net_demand) + _EPS:
                        continue
                else:
                    battery_ac = 0.0
                grid = net_demand - battery_ac
                imported = max(0.0, grid)
                exported = max(0.0, -grid)
                slot_cost = imported * forecast.import_price - exported * forecast.export_price
                candidate = accumulated + slot_cost
                previous_best = next_costs.get(after)
                # Stable tie-break: prefer less battery movement.
                if previous_best is None or candidate < previous_best - _EPS:
                    next_costs[after] = candidate
                    parent[after] = (before, battery_ac, imported, exported)
                elif abs(candidate - previous_best) <= _EPS:
                    old_before = parent[after][0]
                    if abs(after - before) < abs(after - old_before):
                        parent[after] = (before, battery_ac, imported, exported)
        if not next_costs:
            raise ValueError("no feasible battery trajectory")
        costs = next_costs
        parents.append(parent)

    terminal_energy = min(
        costs,
        key=lambda energy: costs[energy] - energy * config.terminal_value_per_kwh,
    )
    energy_path = [terminal_energy]
    transitions: list[tuple[float, float, float, float]] = []
    for parent in reversed(parents):
        transition = parent[energy_path[-1]]
        transitions.append(transition)
        energy_path.append(transition[0])
    energy_path.reverse()
    transitions.reverse()

    schedule: list[ScheduleSlot] = []
    import_cost = 0.0
    export_credit = 0.0
    cheap_import = 0.0
    cheap_charge_ac = 0.0
    cheap_charge_slots = 0
    first_cheap_seen = False
    first_cheap_done = False
    first_cheap_indices: list[int] = []
    target_0500_energy: float | None = None
    for index, (forecast, transition) in enumerate(zip(forecasts, transitions, strict=True)):
        before, battery_ac, imported, exported = transition
        after = energy_path[index + 1]
        slot_import_cost = imported * forecast.import_price
        slot_export_credit = exported * forecast.export_price
        import_cost += slot_import_cost
        export_credit += slot_export_credit
        local_hour = forecast.start.hour + forecast.start.minute / 60.0
        is_cheap = _cheap(config.cheap_start_hour, config.cheap_end_hour, local_hour)
        if is_cheap and not first_cheap_done:
            first_cheap_seen = True
            first_cheap_indices.append(index)
            cheap_import += imported
            cheap_charge_slots += 1
            cheap_charge_ac += max(0.0, -battery_ac)
        elif first_cheap_seen:
            first_cheap_done = True
        end = forecast.start + timedelta(minutes=config.slot_minutes)
        if target_0500_energy is None and end.hour == int(config.cheap_end_hour) and end.minute == int(
            round((config.cheap_end_hour % 1) * 60)
        ):
            target_0500_energy = after
        action = "hold"
        if battery_ac > 1e-5:
            action = "discharge"
        elif battery_ac < -1e-5:
            action = "charge"
        schedule.append(
            ScheduleSlot(
                start=forecast.start,
                load_kwh=forecast.load_kwh,
                solar_kwh=forecast.solar_kwh,
                import_price=forecast.import_price,
                export_price=forecast.export_price,
                start_soc_percent=before / battery.capacity_kwh * 100.0,
                end_soc_percent=after / battery.capacity_kwh * 100.0,
                battery_ac_kwh=battery_ac,
                grid_import_kwh=imported,
                grid_export_kwh=exported,
                cost=slot_import_cost - slot_export_credit,
                action=action,
            )
        )

    if target_0500_energy is None:
        target_0500_energy = energy_path[0]
        for index, forecast in enumerate(forecasts):
            local_hour = forecast.start.hour + forecast.start.minute / 60.0
            if local_hour < config.cheap_end_hour:
                target_0500_energy = energy_path[index + 1]

    average_charge_power = cheap_charge_ac / (cheap_charge_slots * hours) if cheap_charge_slots else 0.0
    # Required power is the peak scheduled cheap-window AC charge rate.
    required_charge_power = max(
        (
            max(0.0, -slot.battery_ac_kwh) / hours
            for index, slot in enumerate(schedule)
            if index in first_cheap_indices
        ),
        default=0.0,
    )
    min_soc = min(slot.end_soc_percent for slot in schedule)
    explanation = (
        f"Minimized import cost minus export credit across {len(schedule)} half-hour slots.",
        f"Battery energy was constrained to {battery.min_soc_percent:.1f}%–{battery.max_soc_percent:.1f}% SoC.",
        f"Charge/discharge efficiencies were {battery.charge_efficiency:.3f}/{battery.discharge_efficiency:.3f}.",
        "Grid-supplied battery charging was limited to the cheap window."
        if not config.allow_grid_charge_outside_cheap
        else "Grid-supplied battery charging outside the cheap window was allowed.",
        "Battery export was allowed; export actions are advisory unless a separate export controller is configured."
        if config.allow_battery_export
        else "Battery discharge was limited to house net demand; only natural solar surplus was exported.",
        "Positive battery energy in the schedule is discharge; negative is charge.",
    )
    return OptimizationResult(
        slots=tuple(schedule),
        expected_cost=import_cost - export_credit,
        expected_import_cost=import_cost,
        expected_export_credit=export_credit,
        forecast_min_soc_percent=min_soc,
        target_soc_0500_percent=target_0500_energy / battery.capacity_kwh * 100.0,
        cheap_window_import_kwh=cheap_import,
        required_charge_power_kw=required_charge_power,
        average_charge_power_kw=average_charge_power,
        confidence=_clamp(confidence, 0.0, 1.0),
        explanation=explanation,
    )


def with_hard_reserve(battery: BatterySpec, hard_reserve_percent: float) -> BatterySpec:
    """Raise, but never lower, the configured battery reserve."""
    return replace(
        battery,
        min_soc_percent=max(battery.min_soc_percent, _clamp(hard_reserve_percent, 0.0, 100.0)),
    )
