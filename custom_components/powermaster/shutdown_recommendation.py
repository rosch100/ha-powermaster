"""Recommended shutdown time and battery reserve for PowerMaster+ (calculated, nothing is written)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from .const import CONF_ASSUMED_OS_SHUTDOWN, CONF_SAFETY_MARGIN, OS_SHUTDOWN_MEASURED
from .shutdown_calibration import choice_at_least, os_shutdown_seconds
from .values import number_from_text, reference_runtime_seconds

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
    return choice_at_least(seconds, OS_SHUTDOWN_CHOICES)


def battery_reserve_seconds(
    runtime_seconds: int,
    capacity_percent: float,
    low_threshold_percent: int,
    *,
    measured_capacity_percent: float | None = None,
) -> int:
    """Estimated runtime left at the low battery threshold, assuming runtime falls linearly.

    PowerMaster+ starts the OS shutdown at the first of three active events: battery
    capacity critically low, communication lost in a power event, or remaining runtime
    exhausted. The critically low battery is the latest of them. The estimate assumes
    a linear decline and can be too optimistic.

    `runtime_seconds` is the remaining runtime measured at `measured_capacity_percent`
    (self-test) or, when that is omitted, treated as remaining at the current
    `capacity_percent` (runtime calibration, unchanged behaviour).
    """
    if capacity_percent <= low_threshold_percent:
        return 0
    reference_capacity = (
        measured_capacity_percent
        if measured_capacity_percent is not None
        else capacity_percent
    )
    if reference_capacity <= 0:
        return 0
    return int(
        runtime_seconds
        * (capacity_percent - low_threshold_percent)
        / reference_capacity
    )


def _assumed_os_seconds(
    data: dict[str, Any], options: dict[str, Any]
) -> tuple[int, str]:
    """Resolve assumed OS shutdown seconds and source from options and measurement."""
    option = options[CONF_ASSUMED_OS_SHUTDOWN]
    if option == OS_SHUTDOWN_MEASURED:
        measured_raw = data.get("measured_os_shutdown_seconds")
        measured = int(measured_raw) if measured_raw is not None else None
        return os_shutdown_seconds(
            None,
            None,
            OS_SHUTDOWN_CHOICES,
            ASSUMED_OS_SHUTDOWN,
            measured=measured,
        )
    return os_shutdown_seconds(
        int(option),
        None,
        OS_SHUTDOWN_CHOICES,
        ASSUMED_OS_SHUTDOWN,
    )


def recommendation(data: dict[str, Any], options: dict[str, Any]) -> Recommendation:
    """Recommended shutdown time and battery reserve from the coordinator data and options."""
    os_seconds, source = _assumed_os_seconds(data, options)
    if (
        options[CONF_ASSUMED_OS_SHUTDOWN] == OS_SHUTDOWN_MEASURED
        and source == "default"
    ):
        return Recommendation(
            shutdown_time=None,
            battery_reserve=None,
            problem=(
                "No measured OS shutdown time is available yet; "
                "run Start OS shutdown measurement or choose a fixed duration"
            ),
        )

    required = os_seconds + options[CONF_SAFETY_MARGIN]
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

    reference = reference_runtime_seconds(data)
    capacity = number_from_text(data["status"]["battery"]["capacity"])
    if reference is None or capacity is None:
        return Recommendation(
            shutdown_time=shutdown_time,
            battery_reserve=None,
            problem=(
                "No battery calibration or self-test runtime is available yet; "
                "run a runtime estimation or a battery test first"
            ),
        )

    runtime, measured_capacity, _source = reference
    threshold = data["configuration"]["batteryConfiguration"]["lowBatteryThreshold"]
    reserve = battery_reserve_seconds(
        runtime,
        capacity,
        threshold,
        measured_capacity_percent=measured_capacity,
    )
    problem = None
    if reserve < shutdown_time:
        problem = (
            f"Estimated battery reserve {reserve} s is shorter than the required "
            f"shutdown time {shutdown_time} s"
        )
    return Recommendation(
        shutdown_time=shutdown_time, battery_reserve=reserve, problem=problem
    )
