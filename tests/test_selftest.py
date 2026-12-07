"""Battery self-test snapshot helpers used by the recommendation."""

from __future__ import annotations

import copy

from custom_components.powermaster.selftest import (
    battery_test_failed,
    battery_test_result_label,
    battery_test_succeeded,
    empty_selftest_state,
    outcome_from_readings,
    selftest_for_recommendation,
    snapshot_from_readings,
)
from custom_components.powermaster.values import reference_runtime_seconds

from test_sensors import SAMPLE_DATA


def test_battery_test_success_codes() -> None:
    assert battery_test_succeeded({"result": 4}) is True
    assert battery_test_succeeded({"result": 6}) is True
    assert battery_test_succeeded({"result": 0, "diagnosticsTestResult": "PASSED"})
    assert battery_test_succeeded({"result": 5}) is False
    assert (
        battery_test_succeeded({"result": 0, "diagnosticsTestResult": "NONE"}) is False
    )
    assert battery_test_failed({"result": 5, "processing": False}) is True
    assert battery_test_failed({"result": 4, "processing": False}) is False
    assert battery_test_result_label({"result": 5, "diagnostics_test_result": None}) == (
        "FAILED"
    )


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


def test_outcome_records_failed_tests_without_runtime() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    data["battery_test"] = {
        "date": "2026-12-07",
        "result": 5,
        "processing": False,
        "diagnosticsTestResult": "FAILED",
    }
    outcome = outcome_from_readings(data)
    assert outcome is not None
    assert outcome["result"] == 5
    assert outcome["diagnostics_test_result"] == "FAILED"
    assert outcome["runtime_seconds"] is None
    assert outcome["capacity_percent"] is None
    assert snapshot_from_readings(data) is None


def test_idle_battery_test_payload_is_not_a_finished_outcome() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    data["battery_test"] = {
        "date": None,
        "result": 0,
        "processing": False,
        "diagnosticsTestResult": "NONE",
    }
    assert outcome_from_readings(data) is None


def test_snapshot_parses_textual_runtime_and_rejects_missing() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    data["battery_test"] = {
        "date": "2026-12-07",
        "result": 4,
        "processing": False,
        "diagnosticsTestResult": "PASSED",
    }
    data["status"]["battery"]["remainingRunTimeInSecs"] = "900 s"
    data["status"]["battery"]["capacity"] = "80 %"
    snapshot = snapshot_from_readings(data)
    assert snapshot is not None
    assert snapshot["runtime_seconds"] == 900

    data["status"]["battery"]["remainingRunTimeInSecs"] = "n/a"
    assert snapshot_from_readings(data) is None
    assert selftest_for_recommendation(empty_selftest_state()) is None
    assert selftest_for_recommendation({"runtime_seconds": 12})["runtime_seconds"] == 12

    data = copy.deepcopy(SAMPLE_DATA)
    data["calibration"]["date"] = None
    data["selftest"] = {"runtime_seconds": None}
    assert reference_runtime_seconds(data) is None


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
