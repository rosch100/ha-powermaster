"""Battery self-test snapshot: result, date, and remaining runtime after a test.

PowerMaster+ does not return a runtime in the battery-test payload. After a
successful test the UPS remaining runtime (and capacity) are stored and used by
the shutdown recommendation when no full runtime calibration exists yet.
Failed tests still update the result/date so the UI can show the outcome.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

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
_FINISHED_RESULTS: Final = frozenset(
    {BATTERY_TEST_PASSED, BATTERY_TEST_FAILED, BATTERY_TEST_FINISH}
)
_RESULT_LABELS: Final = {
    BATTERY_TEST_NONE: "NONE",
    BATTERY_TEST_PROCESSING: "PROCESSING",
    BATTERY_TEST_PASSED: "PASSED",
    BATTERY_TEST_FAILED: "FAILED",
    BATTERY_TEST_FINISH: "FINISH",
}


def selftest_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Persistent self-test record for one config entry."""
    return Store(hass, SELFTEST_STORAGE_VERSION, f"{DOMAIN}_selftest_{entry_id}")


def empty_selftest_state() -> dict[str, Any]:
    """Initial store content before the first finished self-test."""
    return {
        "due_from": None,
        "source_date": None,
        "last_test": None,
        "runtime_seconds": None,
        "capacity_percent": None,
        "result": None,
        "diagnostics_test_result": None,
    }


def parse_selftest_timestamp(value: Any) -> datetime | None:
    """Parse a stored self-test time (ISO or PowerMaster+ ``YYYY-MM-DD HH:MM``)."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if "T" not in text and " " in text:
        text = text.replace(" ", "T", 1)
    parsed = dt_util.parse_datetime(text)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt_util.UTC)
    return dt_util.as_utc(parsed)


def on_mains(data: dict[str, Any]) -> bool:
    """True when the UPS reports an input voltage; without mains the self test is skipped."""
    try:
        voltages = data["status"]["input"]["voltages"]
    except (KeyError, TypeError):
        return False
    if not isinstance(voltages, list) or not voltages:
        return False
    voltage = number_from_text(voltages[0])
    return voltage is not None and voltage > 0


def selftest_due(state: dict[str, Any], interval: timedelta) -> bool:
    """True when the interval has elapsed since last_test or due_from."""
    base = parse_selftest_timestamp(state.get("last_test") or state.get("due_from"))
    if base is None:
        raise ValueError("stored self test time is not a valid date")
    return dt_util.utcnow() - base >= interval


def battery_test_succeeded(battery_test: dict[str, Any]) -> bool:
    """True when PowerMaster+ reports a successful battery self-test."""
    if battery_test.get("result") in _SUCCESS_RESULTS:
        return True
    label = battery_test.get("diagnosticsTestResult")
    return isinstance(label, str) and label.upper() in _SUCCESS_LABELS


def battery_test_failed(battery_test: dict[str, Any]) -> bool:
    """True when PowerMaster+ reports a finished failed battery self-test."""
    if battery_test.get("processing"):
        return False
    if battery_test.get("result") == BATTERY_TEST_FAILED:
        return True
    label = battery_test.get("diagnosticsTestResult")
    return isinstance(label, str) and label.upper() == "FAILED"


def battery_test_result_label(state: dict[str, Any]) -> str | None:
    """Human-readable last self-test result for sensors."""
    label = state.get("diagnostics_test_result")
    if isinstance(label, str) and label.strip() and label.upper() != "NONE":
        return label
    result = state.get("result")
    if result in _RESULT_LABELS:
        mapped = _RESULT_LABELS[result]
        return mapped if mapped != "NONE" else None
    return None


def outcome_from_readings(data: dict[str, Any]) -> dict[str, Any] | None:
    """Build a store update from a finished battery test (success or failure).

    Returns None while the test is still running or when no finished result exists.
    Runtime/capacity are included only for successful tests.
    """
    battery_test = data["battery_test"]
    if battery_test.get("processing"):
        return None
    result = battery_test.get("result")
    label = battery_test.get("diagnosticsTestResult")
    finished = result in _FINISHED_RESULTS or (
        isinstance(label, str) and label.upper() in _SUCCESS_LABELS.union({"FAILED"})
    )
    if not finished:
        return None

    outcome: dict[str, Any] = {
        "source_date": battery_test.get("date"),
        "last_test": battery_test.get("date"),
        "result": result,
        "diagnostics_test_result": label,
    }
    if not battery_test_succeeded(battery_test):
        # Clear prior success runtime so sensors/recommendation never mix FAILED + old runtime.
        outcome["runtime_seconds"] = None
        outcome["capacity_percent"] = None
        return outcome

    runtime = data["status"]["battery"].get("remainingRunTimeInSecs")
    if not isinstance(runtime, int):
        runtime_number = number_from_text(runtime)
        if runtime_number is None:
            # Success without a readable runtime: still record the result/date.
            return outcome
        runtime = int(runtime_number)
    capacity = number_from_text(data["status"]["battery"].get("capacity"))
    outcome["runtime_seconds"] = runtime
    outcome["capacity_percent"] = capacity
    return outcome


def snapshot_from_readings(data: dict[str, Any]) -> dict[str, Any] | None:
    """Build a store record after a successful battery test with runtime.

    Kept for callers that need the recommendation snapshot only.
    """
    outcome = outcome_from_readings(data)
    if outcome is None or "runtime_seconds" not in outcome:
        return None
    if not battery_test_succeeded(data["battery_test"]):
        return None
    return outcome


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
        "diagnostics_test_result": state.get("diagnostics_test_result"),
    }
