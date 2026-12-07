"""Reading numbers and durations from the values of the PowerMaster+ REST API."""

from __future__ import annotations

import re
from typing import Any

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def number_from_text(value: Any) -> float | None:
    """Extract the first number from text such as '231.5 V' or '50.10 Hz'; None if none."""
    if value is None:
        return None
    match = _NUMBER_RE.search(str(value))
    return float(match.group()) if match else None


def calibrated_runtime_seconds(calibration: dict[str, Any]) -> int | None:
    """Runtime of the last calibration run in seconds; None until a run has finished."""
    if not calibration.get("date"):
        return None
    return (
        int(calibration["runtimeHour"]) * 3600 + int(calibration["runtimeMinute"]) * 60
    )


def reference_runtime_seconds(
    data: dict[str, Any],
) -> tuple[int, float | None, str] | None:
    """Runtime used for the battery-reserve estimate, with optional measurement capacity.

    Prefers a finished runtime calibration. When none exists, uses the remaining
    runtime captured after a successful battery self-test (and the capacity at that
    moment, so the linear scale stays consistent when the charge level changes).

    Returns (runtime_seconds, measured_capacity_or_None, source) or None.
    """
    calibrated = calibrated_runtime_seconds(data["calibration"])
    if calibrated is not None:
        return calibrated, None, "calibration"

    selftest = data.get("selftest")
    if not isinstance(selftest, dict):
        return None
    runtime = selftest.get("runtime_seconds")
    if runtime is None:
        return None
    capacity = selftest.get("capacity_percent")
    measured = float(capacity) if capacity is not None else None
    return int(runtime), measured, "selftest"
