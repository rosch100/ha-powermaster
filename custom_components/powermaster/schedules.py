"""Scheduled Shutdown helpers (UPS SETTING → Scheduled Shutdown).

An active schedule shuts down Local (and Remotes) and then turns off the UPS
output or a specific NCL bank at offTime; optional restore uses onTime.
offTime/onTime are JavaScript Date.valueOf() milliseconds.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Final

SCHEDULE_TYPE_ONCE: Final = 0
SCHEDULE_TYPE_DAILY: Final = 1
SCHEDULE_TYPE_WEEKLY: Final = 2

SCHEDULE_TYPE_NAMES: Final[dict[int, str]] = {
    SCHEDULE_TYPE_ONCE: "Once",
    SCHEDULE_TYPE_DAILY: "Daily",
    SCHEDULE_TYPE_WEEKLY: "Weekly",
}


def schedule_list(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the scheduled shutdown list from coordinator data."""
    schedules = data.get("schedules")
    if not isinstance(schedules, list):
        return []
    return [item for item in schedules if isinstance(item, dict)]


def active_schedules(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Schedules with active == True."""
    return [item for item in schedule_list(data) if item.get("active") is True]


def _ms_to_datetime(value: Any) -> datetime | None:
    if not isinstance(value, (int, float)) or value <= 0:
        return None
    return datetime.fromtimestamp(value / 1000.0, tz=timezone.utc)


def next_shutdown_datetime(data: dict[str, Any]) -> datetime | None:
    """Earliest future offTime among active schedules."""
    now = datetime.now(tz=timezone.utc)
    candidates: list[datetime] = []
    for item in active_schedules(data):
        moment = _ms_to_datetime(item.get("offTime"))
        if moment is not None and moment >= now:
            candidates.append(moment)
    return min(candidates) if candidates else None


def next_restore_datetime(data: dict[str, Any]) -> datetime | None:
    """Earliest future onTime among active schedules that restore power."""
    now = datetime.now(tz=timezone.utc)
    candidates: list[datetime] = []
    for item in active_schedules(data):
        if item.get("onActive") is not True:
            continue
        moment = _ms_to_datetime(item.get("onTime"))
        if moment is not None and moment >= now:
            candidates.append(moment)
    return min(candidates) if candidates else None


def schedule_type_name(schedule: dict[str, Any]) -> str | None:
    """Human-readable frequency for one schedule."""
    raw = schedule.get("type")
    if not isinstance(raw, int):
        return None
    return SCHEDULE_TYPE_NAMES.get(raw)


def schedules_summary(data: dict[str, Any]) -> str | None:
    """Short diagnostic text: 'Daily @ … (active); Once @ …'."""
    parts: list[str] = []
    for item in schedule_list(data):
        label = schedule_type_name(item) or "Schedule"
        off = _ms_to_datetime(item.get("offTime"))
        when = off.isoformat(timespec="minutes") if off else "?"
        state = "active" if item.get("active") else "inactive"
        bank = item.get("bankPresentName") or ""
        bank_bit = f", {bank}" if bank else ""
        parts.append(f"{label} @ {when} ({state}{bank_bit})")
    if not parts:
        return None
    return "; ".join(parts)
