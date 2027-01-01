"""Redacted diagnostics for Flux Battery Optimizer."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, ENTITY_ID_KEYS


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    redacted = async_redact_data({"data": dict(entry.data), "options": dict(entry.options)}, ENTITY_ID_KEYS)
    load_summary = None
    if coordinator.load_model is not None:
        load_summary = {
            "observed_days": coordinator.load_model.observed_days,
            "confidence": coordinator.load_model.confidence,
            "weekday_total_kwh": sum(coordinator.load_model.weekday_kwh),
            "weekend_total_kwh": sum(coordinator.load_model.weekend_kwh),
            "device_event_models": [
                {
                    "entity_id": "REDACTED",
                    "observed_events": model.observed_events,
                    "probability_weekday": model.probability_weekday,
                    "probability_weekend": model.probability_weekend,
                    "expected_count_weekday": model.expected_count_weekday,
                    "expected_count_weekend": model.expected_count_weekend,
                    "mean_duration_minutes": model.mean_duration_minutes,
                    "mean_energy_kwh": model.mean_energy_kwh,
                }
                for model in coordinator.load_model.event_models.values()
            ],
        }
    return {
        "entry": redacted,
        "summary": coordinator.summary,
        "load_model": load_summary,
        "plan_explanation": list(coordinator.result.explanation) if coordinator.result else None,
        "slot_count": len(coordinator.result.slots) if coordinator.result else 0,
        "last_error": coordinator.last_error,
    }
