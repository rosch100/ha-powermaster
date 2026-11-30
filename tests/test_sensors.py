"""Sensor value mapping against a payload shaped like rest/v1/ups/status."""

from typing import Any
from unittest.mock import MagicMock

import pytest
from custom_components.powermaster.sensor import (
    SENSORS,
    PMSensorDescription,
    PowerMasterSensor,
    _number,
)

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

EXPECTED: dict[str, Any] = {
    "input_voltage": 231.5,
    "input_frequency": 50.10,
    "output_voltage": 233.7,
    "output_frequency": 50.10,
    "output_load": 11.0,
    "battery_capacity": 89.0,
    "battery_voltage": 8.0,
    "battery_runtime": 2160,
    "battery_state": "Not Present",
    "ups_state": "Normal",
}


def test_sensor_keys_are_unique() -> None:
    keys = [sensor.key for sensor in SENSORS]
    assert len(keys) == len(set(keys))


@pytest.mark.parametrize("sensor", SENSORS, ids=lambda s: s.key)
def test_sensor_value_from_status(sensor: PMSensorDescription) -> None:
    raw = sensor.value_fn(SAMPLE_STATUS)
    expected = EXPECTED[sensor.key]
    if sensor.numeric:
        assert _number(raw) == pytest.approx(expected)
    else:
        assert raw == expected


def _entity(key: str, data: dict[str, Any] | None) -> PowerMasterSensor:
    coordinator = MagicMock()
    coordinator.data = data
    description = next(s for s in SENSORS if s.key == key)
    return PowerMasterSensor(coordinator, description, "192.168.254.3")


def test_entity_reports_value_and_unique_id() -> None:
    entity = _entity("input_voltage", SAMPLE_STATUS)
    assert entity.native_value == pytest.approx(231.5)
    assert entity.unique_id == "powermaster_192.168.254.3_input_voltage"
    assert entity.name == "PowerMaster Input voltage"


def test_entity_text_state() -> None:
    assert _entity("battery_state", SAMPLE_STATUS).native_value == "Not Present"


def test_entity_unknown_without_data() -> None:
    assert _entity("input_voltage", None).native_value is None
