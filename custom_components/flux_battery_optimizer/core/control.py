"""Pure helpers for generic Home Assistant control mappings."""
from __future__ import annotations

import math


def parse_service(value: str) -> tuple[str, str]:
    """Parse and validate a ``domain.service`` mapping."""
    parts = value.strip().split(".")
    if len(parts) != 2 or not all(part.replace("_", "").isalnum() for part in parts):
        raise ValueError("service mapping must be domain.service")
    return parts[0], parts[1]


def state_matches(actual: str, expected: str | float, tolerance: float = 0.2) -> bool:
    """Compare returned HA state to an expected string or numeric command."""
    if isinstance(expected, (int, float)):
        try:
            numeric = float(actual)
        except (TypeError, ValueError):
            return False
        return math.isfinite(numeric) and abs(numeric - float(expected)) <= max(0.0, tolerance)
    return actual.strip().casefold() == str(expected).strip().casefold()
