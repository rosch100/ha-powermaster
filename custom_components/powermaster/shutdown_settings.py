"""Shutdown settings of PowerMaster+: the values that the automatic configuration writes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

SETTING_SHUTDOWN_TIME: str = "necessaryShutdownTime"
SETTING_SHUTDOWN_UPS: str = "shutdownUps"


@dataclass(frozen=True)
class ShutdownValues:
    """Values written to the shutdown settings page; all other settings stay unchanged."""

    shutdown_time_seconds: int
    turn_off_ups: bool

    def __post_init__(self) -> None:
        if self.shutdown_time_seconds not in OS_SHUTDOWN_CHOICES:
            raise ValueError(
                f"shutdown time not offered by PowerMaster+: {self.shutdown_time_seconds}"
            )


def build_payload(current: dict[str, Any], values: ShutdownValues) -> dict[str, Any]:
    """Return the settings as read from the device, with `values` applied.

    The web UI also submits the complete settings object, so the payload keeps every key.
    """
    return {
        **current,
        SETTING_SHUTDOWN_TIME: values.shutdown_time_seconds,
        SETTING_SHUTDOWN_UPS: values.turn_off_ups,
    }


def check_stored(stored: dict[str, Any], values: ShutdownValues) -> list[str]:
    """Return the names of the values that the device did not store as requested."""
    expected = {
        SETTING_SHUTDOWN_TIME: values.shutdown_time_seconds,
        SETTING_SHUTDOWN_UPS: values.turn_off_ups,
    }
    return [key for key, value in expected.items() if stored.get(key) != value]
