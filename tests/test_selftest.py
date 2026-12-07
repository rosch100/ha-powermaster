"""Battery self-test snapshot helpers used by the recommendation."""

from __future__ import annotations

import copy

from custom_components.powermaster.selftest import (
    battery_test_succeeded,
    snapshot_from_readings,
)
from custom_components.powermaster.values import reference_runtime_seconds

from test_sensors import SAMPLE_DATA


def test_battery_test_success_codes() -> None:
    assert battery_test_succeeded({"result": 4}) is True
    assert battery_test_succeeded({"result": 6}) is True
    assert battery_test_succeeded({"result": 0, "diagnosticsTestResult": "PASSED"})
    assert battery_test_succeeded({"result": 5}) is False
    assert battery_test_succeeded({"result": 0, "diagnosticsTestResult": "NONE"}) is False


def test_snapshot_needs_a_successful_finished_test() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    data["status"]["battery"]["remainingRunTimeInSecs"] = 1800
    data["status"]["battery"]["capacity"] = "100 %"
    data["battery_test"] = {
        "date": "2026-12-07",
        "result": 4,
        "processing": False,
        "diagnosticsTestResult": "PASSED",
    }
    snapshot = snapshot_from_readings(data)
    assert snapshot is not None
    assert snapshot["runtime_seconds"] == 1800
    assert snapshot["capacity_percent"] == 100.0

    data["battery_test"]["processing"] = True
    assert snapshot_from_readings(data) is None


def test_reference_runtime_prefers_calibration() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    data["selftest"] = {"runtime_seconds": 100, "capacity_percent": 100.0}
    reference = reference_runtime_seconds(data)
    assert reference is not None
    runtime, measured, source = reference
    assert source == "calibration"
    assert runtime == 3900
    assert measured is None

    data["calibration"]["date"] = None
    reference = reference_runtime_seconds(data)
    assert reference is not None
    runtime, measured, source = reference
    assert source == "selftest"
    assert runtime == 100
    assert measured == 100.0
