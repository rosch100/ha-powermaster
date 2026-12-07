"""Battery self-test snapshot: remaining runtime after a successful test.

PowerMaster+ does not return a runtime in the battery-test payload. After a
successful test the UPS remaining runtime (and capacity) are stored and used by
the shutdown recommendation when no full runtime calibration exists yet.
"""

from __future__ import annotations

from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .values import number_from_text

SELFTEST_STORAGE_VERSION: Final = 1

# Result codes from the PowerMaster+ diagnostics page (same as the web UI).
BATTERY_TEST_NONE: Final = 0
BATTERY_TEST_PROCESSING: Final = 1
BATTERY_TEST_PASSED: Final = 4
BATTERY_TEST_FAILED: Final = 5
BATTERY_TEST_FINISH: Final = 6

_SUCCESS_RESULTS: Final = frozenset({BATTERY_TEST_PASSED, BATTERY_TEST_FINISH})
_SUCCESS_LABELS: Final = frozenset({"PASSED", "FINISH", "OK", "SUCCESS"})


def selftest_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Persistent self-test record for one config entry."""
    return Store(hass, SELFTEST_STORAGE_VERSION, f"{DOMAIN}_selftest_{entry_id}")


def empty_selftest_state() -> dict[str, Any]:
    """Initial store content before the first successful self-test."""
    return {
        "source_date": None,
        "last_test": None,
        "runtime_seconds": None,
        "capacity_percent": None,
        "result": None,
    }


def battery_test_succeeded(battery_test: dict[str, Any]) -> bool:
    """True when PowerMaster+ reports a successful battery self-test."""
    if battery_test.get("result") in _SUCCESS_RESULTS:
        return True
    label = battery_test.get("diagnosticsTestResult")
    return isinstance(label, str) and label.upper() in _SUCCESS_LABELS


def snapshot_from_readings(data: dict[str, Any]) -> dict[str, Any] | None:
    """Build a store record from current readings after a successful battery test.

    Returns None when the test is not a success or remaining runtime is missing.
    """
    battery_test = data["battery_test"]
    if battery_test.get("processing"):
        return None
    if not battery_test_succeeded(battery_test):
        return None
    runtime = data["status"]["battery"].get("remainingRunTimeInSecs")
    if not isinstance(runtime, int):
        runtime_number = number_from_text(runtime)
        if runtime_number is None:
            return None
        runtime = int(runtime_number)
    capacity = number_from_text(data["status"]["battery"].get("capacity"))
    return {
        "source_date": battery_test.get("date"),
        "last_test": battery_test.get("date"),
        "runtime_seconds": runtime,
        "capacity_percent": capacity,
        "result": battery_test.get("result"),
    }


def selftest_for_recommendation(state: dict[str, Any]) -> dict[str, Any] | None:
    """Coordinator `selftest` payload used by the recommendation; None if incomplete."""
    runtime = state.get("runtime_seconds")
    if runtime is None:
        return None
    return {
        "runtime_seconds": int(runtime),
        "capacity_percent": state.get("capacity_percent"),
        "source_date": state.get("source_date"),
        "last_test": state.get("last_test"),
        "result": state.get("result"),
    }
