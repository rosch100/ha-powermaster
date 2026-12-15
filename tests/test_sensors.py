"""Sensor value mapping against payloads shaped like the PowerMaster+ REST API."""

import copy
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from custom_components.powermaster.const import DOMAIN
from custom_components.powermaster.device import text_or_none
from custom_components.powermaster.sensor import (
    SENSORS,
    PMSensorDescription,
    PowerMasterSensor,
    _battery_replaced,
)
from custom_components.powermaster.values import (
    calibrated_runtime_seconds,
    number_from_text,
)
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfMass, UnitOfTime
from homeassistant.helpers.device_registry import DeviceInfo

SAMPLE_STATUS: dict[str, Any] = {
    "communicationAvaiable": True,
    "input": {
        "state": 0,
        "stateText": "Normal",
        "voltages": ["231.5 V"],
        "frequencies": ["50.10 Hz"],
    },
    "output": {
        "state": 0,
        "stateText": "Normal",
        "voltages": ["233.7 V"],
        "frequencies": ["50.10 Hz"],
        "loads": ["11 %"],
    },
    "battery": {
        "state": 2,
        "stateText": "Not Present",
        "voltage": "8.0 V",
        "capacity": "89 %",
        "remainingRunTimeInSecs": 2160,
    },
    "system": {"state": 0, "stateText": "Normal"},
}

SAMPLE_SPEC: dict[str, Any] = {
    "upsModel": "500R",
    "upsType": "Line Interactive",
    "ratingPower": "500 VA / 300 W",
    "ratingVolt": "230 V",
    "ratingFreq": "45~55 Hz",
    "maxCurrent": "2.1 Amp",
    "hardwareVersion": "1.0.2",
    "batteryReplacedYear": "2026",
    "batteryReplacedMonth": "11",
    "batteryReplacedDay": "30",
    "nextReplacementDate": "---",
}

SAMPLE_DATA: dict[str, Any] = {
    "status": SAMPLE_STATUS,
    "spec": SAMPLE_SPEC,
    "summary": {"summaryWarningMsg": ["Battery is not present."]},
    "configuration": {
        "suppliedPowerConfiguration": {"outputVolt": 230, "frequencyMode": "FOLLOWUP"},
        "powerFailureConditionConfiguration": {
            "utilityVoltUpperBound": 290,
            "utilityVoltLowerBound": 165,
        },
        "batteryConfiguration": {
            "lowBatteryThreshold": 10,
            "batteryTestPeriod": 2419200,
        },
    },
    "energy": {"totalEnergyUse": "0.04 kWh", "totalCo2Emission": "0.02 kgs"},
    # Shape from rest/v1/diagnostic/runtime_calibration. The testResult text of a
    # finished run is not verified yet, so this sample only exercises the mapping.
    "calibration": {
        "runtimeHour": 1,
        "runtimeMinute": 5,
        "date": "2026-11-30 16:00",
        "testResult": "NONE",
        "startDisabled": False,
        "stopDisabled": False,
        "processing": False,
    },
    "battery_test": {
        "date": None,
        "result": 0,
        "processing": False,
        "initiateDisabled": False,
        "diagnosticsTestResult": "NONE",
    },
    "alarm_test": {"date": None, "testDisabled": False},
    "diagnostic_state": {
        "communicationAvailable": True,
        "calibrationSupported": True,
        "buzzerSupported": True,
        "indicatorSupported": False,
    },
    "events": [{"description": "Battery is not present, the UPS cannot provide."}],
    "equipment": {
        "agent": {
            "id": 1,
            "name": "HyperV",
            "type": "AGENT",
            "outletId": 1,
            "address": "169.254.134.198",
            "protectedSystem": False,
            "childEquipmentDatas": [
                {
                    "id": 1,
                    "name": "HyperV",
                    "type": "AGENT",
                    "outletId": 1,
                    "bankType": "CL",
                    "address": "169.254.134.198",
                    "protectedSystem": True,
                    "childEquipmentDatas": [],
                },
                {
                    "id": -1,
                    "name": "",
                    "type": "EMPTY",
                    "outletId": 2,
                    "protectedSystem": False,
                    "childEquipmentDatas": [],
                },
            ],
        },
        "protectedDevices": [],
    },
    "schedules": [],
    "shutdown": {
        "necessaryShutdownTime": 600,
        "osShutdownType": 1,
        "shutdownUps": True,
        "saveFile": False,
        "esxiPassword": "",
    },
    # Calculated by shutdown_recommendation from the values above (no battery installed).
    "recommendation": {
        "shutdown_time": 600,
        "battery_reserve": None,
        "problem": "No battery is installed in the UPS",
    },
}

EXPECTED: dict[str, Any] = {
    "input_voltage": 231.5,
    "input_frequency": 50.10,
    "input_state": "Normal",
    "output_voltage": 233.7,
    "output_frequency": 50.10,
    "output_load": 11.0,
    "output_state": "Normal",
    "battery_capacity": 89.0,
    "battery_voltage": 8.0,
    "battery_runtime": 2160,
    "battery_state": "Not Present",
    "ups_state": "Normal",
    "battery_replaced": "2026-11-30",
    "next_battery_replacement": None,
    "output_voltage_setpoint": 230.0,
    "frequency_mode": "FOLLOWUP",
    "utility_voltage_upper": 290.0,
    "utility_voltage_lower": 165.0,
    "low_battery_threshold": 10.0,
    "battery_test_period": 2419200,
    "energy_total": 0.04,
    "co2_total": 0.02,
    "last_event": "Battery is not present, the UPS cannot provide.",
    "warning_count": 1,
    "battery_selftest_result": None,
    "battery_selftest_date": None,
    "battery_selftest_runtime": None,
    "runtime_estimate": 3900,
    "runtime_calibration_date": "2026-11-30 16:00",
    "runtime_calibration_result": "NONE",
    "runtime_calibration_running": "idle",
    "last_alarm_test": None,  # TIMESTAMP sensor; None until an alarm test runs
    "last_command_test": None,
    "last_command_test_result": None,
    "recommended_shutdown_time": 600,
    "device_shutdown_time": 600,
    "measured_os_shutdown_seconds": None,
    "battery_reserve": None,
    "connected_equipment_count": 1,
    "shutdown_protected_count": 1,
    "connected_equipment_summary": "HyperV",
    "shutdown_protected_summary": "HyperV",
    "scheduled_shutdown_count": 0,
    "active_scheduled_shutdown_count": 0,
    "next_scheduled_shutdown": None,
    "next_scheduled_restore": None,
    "scheduled_shutdown_summary": None,
}


def test_runtime_estimate_is_none_before_first_run() -> None:
    no_run = {"runtimeHour": 0, "runtimeMinute": 0, "date": None, "testResult": "NONE"}
    assert calibrated_runtime_seconds(no_run) is None


def test_sensor_keys_are_unique() -> None:
    keys = [sensor.key for sensor in SENSORS]
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize("sensor", SENSORS, ids=lambda s: s.key)
def test_sensor_value_from_data(sensor: PMSensorDescription) -> None:
    raw = sensor.value_fn(SAMPLE_DATA)
    expected = EXPECTED[sensor.key]
    if sensor.numeric:
        assert number_from_text(raw) == pytest.approx(expected)
    else:
        assert raw == expected


def test_expected_covers_every_sensor() -> None:
    assert set(EXPECTED) == {sensor.key for sensor in SENSORS}


def test_static_device_data_is_not_a_sensor() -> None:
    """Model, rating and hardware version belong to the device info, not sensors."""
    keys = {sensor.key for sensor in SENSORS}
    for removed in (
        "ups_model",
        "ups_type",
        "rating_power",
        "rating_voltage",
        "rating_frequency",
        "max_current",
        "hardware_version",
    ):
        assert removed not in keys


BATTERY_KEYS = {
    "battery_capacity",
    "battery_voltage",
    "battery_runtime",
    "battery_replaced",
    "low_battery_threshold",
    "battery_test_period",
    "battery_selftest_result",
    "battery_selftest_date",
    "battery_selftest_runtime",
    "runtime_estimate",
    "runtime_calibration_date",
    "runtime_calibration_result",
    "runtime_calibration_running",
    "battery_reserve",
}


def test_battery_values_are_unavailable_without_battery() -> None:
    """'Not Present' means the readings are not real, so the entities are unavailable."""
    for key in BATTERY_KEYS:
        assert _entity(key, SAMPLE_DATA).available is False, key
    assert _entity("battery_state", SAMPLE_DATA).available is True
    assert _entity("energy_total", SAMPLE_DATA).available is True


def test_entity_unavailable_when_last_update_failed() -> None:
    entity = _entity("input_voltage", SAMPLE_DATA)
    entity.coordinator.last_update_success = False
    assert entity.available is False


def test_battery_values_are_available_with_battery() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    data["status"]["battery"]["stateText"] = "Normal"
    for key in BATTERY_KEYS:
        assert _entity(key, data).available is True, key


TRANSLATIONS = (
    Path(__file__).parents[1] / "custom_components" / "powermaster" / "translations"
)


def _entity_names(language: str) -> dict[str, str]:
    data = json.loads((TRANSLATIONS / f"{language}.json").read_text(encoding="utf-8"))
    return {key: value["name"] for key, value in data["entity"]["sensor"].items()}


def test_every_sensor_has_a_translated_name() -> None:
    """Names come from strings.json, not from Python (entity-translations rule)."""
    for language in ("en", "de"):
        names = _entity_names(language)
        for sensor in SENSORS:
            assert sensor.translation_key == sensor.key, sensor.key
            assert names.get(sensor.key), f"{language}: {sensor.key}"
        assert set(names) == {sensor.key for sensor in SENSORS}, language


# Enabled by default: the status of the UPS, mains and battery, the energy counter, and the
# shutdown values. Everything else is disabled by default.
ENABLED_BY_DEFAULT = {
    "ups_state",
    "input_voltage",
    "input_state",
    "output_load",
    "output_state",
    "battery_capacity",
    "battery_runtime",
    "battery_state",
    "energy_total",
    "low_battery_threshold",
    "recommended_shutdown_time",
    "battery_reserve",
    "device_shutdown_time",
    "measured_os_shutdown_seconds",
    "battery_selftest_result",
    "battery_selftest_date",
    "battery_selftest_runtime",
    "runtime_estimate",
    "runtime_calibration_date",
    "runtime_calibration_result",
    "runtime_calibration_running",
    "last_alarm_test",
    "last_command_test",
    "last_command_test_result",
    "connected_equipment_count",
    "shutdown_protected_count",
    "shutdown_protected_summary",
    "scheduled_shutdown_count",
    "next_scheduled_shutdown",
}


def test_entities_are_enabled_only_when_listed() -> None:
    for sensor in SENSORS:
        entity = _entity(sensor.key, SAMPLE_DATA)
        expected = sensor.key in ENABLED_BY_DEFAULT
        assert entity.entity_registry_enabled_default is expected, sensor.key


def test_energy_is_not_a_lifetime_counter() -> None:
    """The energy counter restarts with the communication window; no TOTAL state."""
    energy = next(s for s in SENSORS if s.key == "energy_total")
    assert energy.state_class is None
    co2 = next(s for s in SENSORS if s.key == "co2_total")
    assert co2.state_class is None
    assert co2.native_unit_of_measurement is UnitOfMass.KILOGRAMS
    assert co2.suggested_display_precision == 2


def test_duration_sensors_suggest_readable_units() -> None:
    """API values stay in seconds; the UI suggests minutes (days for long intervals)."""
    by_key = {sensor.key: sensor for sensor in SENSORS}
    for key in (
        "battery_runtime",
        "device_shutdown_time",
        "battery_selftest_runtime",
        "runtime_estimate",
        "recommended_shutdown_time",
        "battery_reserve",
    ):
        sensor = by_key[key]
        assert sensor.device_class is SensorDeviceClass.DURATION
        assert sensor.native_unit_of_measurement is UnitOfTime.SECONDS
        assert sensor.suggested_unit_of_measurement is UnitOfTime.MINUTES
        assert sensor.suggested_display_precision == 0
    test_period = by_key["battery_test_period"]
    assert test_period.suggested_unit_of_measurement is UnitOfTime.DAYS


def test_count_sensors_are_whole_numbers() -> None:
    """Counts must stay integers in state and UI (no '1,0')."""
    by_key = {sensor.key: sensor for sensor in SENSORS}
    for key in (
        "warning_count",
        "connected_equipment_count",
        "shutdown_protected_count",
        "scheduled_shutdown_count",
        "active_scheduled_shutdown_count",
    ):
        sensor = by_key[key]
        assert sensor.suggested_display_precision == 0
        assert sensor.state_class is SensorStateClass.MEASUREMENT
        value = _entity(key, SAMPLE_DATA).native_value
        assert value == int(value)
        assert isinstance(value, int)


def test_equipment_sensors_expose_protected_details() -> None:
    """Counts and lists report which loads are protected (for dashboards / cross-match)."""
    protected = _entity("shutdown_protected_count", SAMPLE_DATA)
    assert protected.extra_state_attributes == {
        "equipment": [
            {
                "name": "HyperV",
                "type": "AGENT",
                "address": "169.254.134.198",
                "outlet": 1,
                "bank": "CL",
                "protected": True,
            }
        ]
    }
    summary = _entity("shutdown_protected_summary", SAMPLE_DATA)
    assert summary.native_value == "HyperV"
    assert summary.extra_state_attributes == protected.extra_state_attributes


def test_diagnostic_sensors_are_marked() -> None:
    spec_keys = {"battery_replaced", "warning_count"}
    by_key = {sensor.key: sensor for sensor in SENSORS}
    for key in spec_keys:
        assert by_key[key].entity_category is EntityCategory.DIAGNOSTIC
    assert by_key["frequency_mode"].entity_category is EntityCategory.DIAGNOSTIC
    # Soll and UPS value of the same setting sit together under Diagnose.
    assert (
        by_key["recommended_shutdown_time"].entity_category is EntityCategory.DIAGNOSTIC
    )
    assert by_key["device_shutdown_time"].entity_category is EntityCategory.DIAGNOSTIC
    assert by_key["battery_reserve"].entity_category is None
    assert by_key["input_voltage"].entity_category is None


def test_shutdown_name_pair_is_soll_versus_ups() -> None:
    """Assumed OS duration ≠ required shutdown time; Soll and UPS share one label stem."""
    assert _entity_names("de")["recommended_shutdown_time"] == (
        "Erforderliche Herunterfahrzeit (Soll)"
    )
    assert _entity_names("de")["device_shutdown_time"] == (
        "Erforderliche Herunterfahrzeit (USV)"
    )
    select = json.loads((TRANSLATIONS / "de.json").read_text(encoding="utf-8"))[
        "entity"
    ]["select"]["assumed_os_shutdown"]["name"]
    assert select == "Angenommene Herunterfahrdauer des Betriebssystems"
    assert "Erforderliche" not in select


@pytest.mark.parametrize(
    ("spec", "expected"),
    [
        (
            {
                "batteryReplacedYear": "2026",
                "batteryReplacedMonth": "3",
                "batteryReplacedDay": "7",
            },
            "2026-03-07",
        ),
        (
            {
                "batteryReplacedYear": None,
                "batteryReplacedMonth": None,
                "batteryReplacedDay": None,
            },
            None,
        ),
    ],
)
def test_battery_replaced(spec: dict[str, Any], expected: str | None) -> None:
    assert _battery_replaced(spec) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("---", None), ("", None), (None, None), ("  Line  ", "Line")],
)
def test_text_or_none(value: str | None, expected: str | None) -> None:
    assert text_or_none(value) == expected


def _entity(key: str, data: dict[str, Any] | None) -> PowerMasterSensor:
    coordinator = MagicMock()
    coordinator.data = data
    description = next(s for s in SENSORS if s.key == key)
    device_info = DeviceInfo(identifiers={(DOMAIN, "192.168.254.3")})
    return PowerMasterSensor(coordinator, description, "192.168.254.3", device_info)


def test_entity_reports_value_and_unique_id() -> None:
    entity = _entity("input_voltage", SAMPLE_DATA)
    assert entity.native_value == pytest.approx(231.5)
    assert entity.unique_id == "powermaster_192.168.254.3_input_voltage"
    assert entity.translation_key == "input_voltage"
    assert _entity_names("en")["input_voltage"] == "Input voltage"


def test_entity_text_state() -> None:
    assert _entity("battery_state", SAMPLE_DATA).native_value == "Not Present"


def test_entity_unknown_without_data() -> None:
    assert _entity("input_voltage", None).native_value is None
