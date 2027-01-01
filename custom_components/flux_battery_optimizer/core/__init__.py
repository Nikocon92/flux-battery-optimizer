"""Pure-Python optimization and learning core."""

from .learning import (
    DeviceEvent,
    EventModel,
    LoadModel,
    PowerSample,
    detect_events,
    expected_event_kwh,
    forecast_load,
    learn_event_model,
    learn_load_model,
)
from .control import parse_service, state_matches
from .models import BatterySpec, OptimizationResult, OptimizerConfig, ScheduleSlot, SlotForecast
from .optimizer import optimize_schedule, with_hard_reserve

__all__ = [
    "BatterySpec",
    "DeviceEvent",
    "EventModel",
    "LoadModel",
    "OptimizationResult",
    "OptimizerConfig",
    "PowerSample",
    "ScheduleSlot",
    "SlotForecast",
    "detect_events",
    "expected_event_kwh",
    "forecast_load",
    "learn_event_model",
    "learn_load_model",
    "optimize_schedule",
    "parse_service",
    "state_matches",
    "with_hard_reserve",
]
