"""Recommended shutdown time and battery reserve for PowerMaster+ (calculated, nothing is written)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from .values import calibrated_runtime_seconds, number_from_text

# Choices of "Required shutdown time" on the PowerMaster+ shutdown page (seconds).
OS_SHUTDOWN_CHOICES: Final[tuple[int, ...]] = (
    60,
    120,
    180,
    300,
    600,
    900,
    1200,
    1500,
    1800,
)

# Safety margin on top of the shutdown time (seconds); default of the options.
SAFETY_MARGIN: Final = 180

# Shutdown time of the operating system until a measured value exists (seconds).
ASSUMED_OS_SHUTDOWN: Final = 180


@dataclass(frozen=True)
class Recommendation:
    """Result of the calculation. None means the value cannot be determined."""

    # Value for the "required shutdown time" setting, in seconds.
    shutdown_time: int | None
    # Estimated seconds left when the battery reaches its low threshold.
    battery_reserve: int | None
    # Why the settings must not be written; None if they can be written.
    problem: str | None


def os_shutdown_choice(seconds: int) -> int | None:
    """Return the smallest choice of the PowerMaster+ page that covers `seconds`."""
    for choice in OS_SHUTDOWN_CHOICES:
        if choice >= seconds:
            return choice
    return None


def battery_reserve_seconds(
    runtime_seconds: int, capacity_percent: float, low_threshold_percent: int
) -> int:
    """Estimated runtime left at the low battery threshold, assuming runtime falls linearly.

    PowerMaster+ starts the OS shutdown at the first of three active events: battery
    capacity critically low, communication lost in a power event, or remaining runtime
    exhausted. The critically low battery is the latest of them. The estimate assumes
    a linear decline and can be too optimistic; it comes from one calibration run at
    that run's load.
    """
    if capacity_percent <= low_threshold_percent:
        return 0
    return int(
        runtime_seconds * (capacity_percent - low_threshold_percent) / capacity_percent
    )


def recommendation(data: dict[str, Any], options: dict[str, Any]) -> Recommendation:
    """Recommended shutdown time and battery reserve from the coordinator data and options."""
    required = options["assumed_os_shutdown_seconds"] + options["safety_margin_seconds"]
    shutdown_time = os_shutdown_choice(required)
    if shutdown_time is None:
        return Recommendation(
            shutdown_time=None,
            battery_reserve=None,
            problem=(
                f"Required shutdown time {required} s exceeds the largest "
                f"PowerMaster+ choice ({OS_SHUTDOWN_CHOICES[-1]} s)"
            ),
        )

    if data["status"]["battery"]["stateText"] == "Not Present":
        return Recommendation(
            shutdown_time=shutdown_time,
            battery_reserve=None,
            problem="No battery is installed in the UPS",
        )

    runtime = calibrated_runtime_seconds(data["calibration"])
    capacity = number_from_text(data["status"]["battery"]["capacity"])
    if runtime is None or capacity is None:
        return Recommendation(
            shutdown_time=shutdown_time,
            battery_reserve=None,
            problem="No battery calibration is available yet; run a runtime calibration first",
        )

    threshold = data["configuration"]["batteryConfiguration"]["lowBatteryThreshold"]
    reserve = battery_reserve_seconds(runtime, capacity, threshold)
    problem = None
    if reserve < shutdown_time:
        problem = (
            f"Estimated battery reserve {reserve} s is shorter than the required "
            f"shutdown time {shutdown_time} s"
        )
    return Recommendation(
        shutdown_time=shutdown_time, battery_reserve=reserve, problem=problem
    )
