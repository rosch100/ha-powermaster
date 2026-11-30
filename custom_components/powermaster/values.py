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
