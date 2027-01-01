"""Pure-Python data models for battery planning."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class SlotForecast:
    """Forecast and tariff data for one fixed-length slot."""

    start: datetime
    load_kwh: float
    solar_kwh: float
    import_price: float
    export_price: float


@dataclass(frozen=True)
class BatterySpec:
    """Usable battery and inverter constraints."""

    capacity_kwh: float = 21.0
    min_soc_percent: float = 5.0
    max_soc_percent: float = 100.0
    max_charge_kw: float = 8.0
    max_discharge_kw: float = 8.0
    charge_efficiency: float = 0.948683298
    discharge_efficiency: float = 0.948683298

    def validate(self) -> None:
        if self.capacity_kwh <= 0:
            raise ValueError("capacity_kwh must be positive")
        if not 0 <= self.min_soc_percent < self.max_soc_percent <= 100:
            raise ValueError("SoC limits must satisfy 0 <= min < max <= 100")
        if self.max_charge_kw < 0 or self.max_discharge_kw < 0:
            raise ValueError("power limits cannot be negative")
        if not 0 < self.charge_efficiency <= 1:
            raise ValueError("charge_efficiency must be in (0, 1]")
        if not 0 < self.discharge_efficiency <= 1:
            raise ValueError("discharge_efficiency must be in (0, 1]")


@dataclass(frozen=True)
class OptimizerConfig:
    """Planner settings independent of Home Assistant."""

    slot_minutes: int = 30
    energy_step_kwh: float = 0.25
    cheap_start_hour: float = 2.0
    cheap_end_hour: float = 5.0
    terminal_value_per_kwh: float = 0.0
    allow_grid_charge: bool = True
    allow_grid_charge_outside_cheap: bool = False
    allow_battery_export: bool = False

    def validate(self) -> None:
        if self.slot_minutes <= 0 or 60 % self.slot_minutes:
            raise ValueError("slot_minutes must be a positive divisor of 60")
        if self.energy_step_kwh <= 0:
            raise ValueError("energy_step_kwh must be positive")
        if not 0 <= self.cheap_start_hour < 24 or not 0 < self.cheap_end_hour <= 24:
            raise ValueError("cheap window hours must be within one day")


@dataclass(frozen=True)
class ScheduleSlot:
    """One optimized schedule row."""

    start: datetime
    load_kwh: float
    solar_kwh: float
    import_price: float
    export_price: float
    start_soc_percent: float
    end_soc_percent: float
    battery_ac_kwh: float
    grid_import_kwh: float
    grid_export_kwh: float
    cost: float
    action: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "load_kwh": round(self.load_kwh, 4),
            "solar_kwh": round(self.solar_kwh, 4),
            "import_price": round(self.import_price, 6),
            "export_price": round(self.export_price, 6),
            "start_soc_percent": round(self.start_soc_percent, 2),
            "end_soc_percent": round(self.end_soc_percent, 2),
            "battery_ac_kwh": round(self.battery_ac_kwh, 4),
            "grid_import_kwh": round(self.grid_import_kwh, 4),
            "grid_export_kwh": round(self.grid_export_kwh, 4),
            "cost": round(self.cost, 4),
            "action": self.action,
        }


@dataclass(frozen=True)
class OptimizationResult:
    """Explainable planner output."""

    slots: tuple[ScheduleSlot, ...]
    expected_cost: float
    expected_import_cost: float
    expected_export_credit: float
    forecast_min_soc_percent: float
    target_soc_0500_percent: float
    cheap_window_import_kwh: float
    required_charge_power_kw: float
    average_charge_power_kw: float
    confidence: float
    explanation: tuple[str, ...] = field(default_factory=tuple)

    def schedule_dict(self) -> dict[str, Any]:
        return {
            "summary": {
                "expected_cost": round(self.expected_cost, 4),
                "expected_import_cost": round(self.expected_import_cost, 4),
                "expected_export_credit": round(self.expected_export_credit, 4),
                "forecast_min_soc_percent": round(self.forecast_min_soc_percent, 2),
                "target_soc_0500_percent": round(self.target_soc_0500_percent, 2),
                "cheap_window_import_kwh": round(self.cheap_window_import_kwh, 4),
                "required_charge_power_kw": round(self.required_charge_power_kw, 3),
                "average_charge_power_kw": round(self.average_charge_power_kw, 3),
                "confidence": round(self.confidence, 3),
            },
            "explanation": list(self.explanation),
            "slots": [slot.as_dict() for slot in self.slots],
        }
