"""Shutdown settings: recommendation, payload, the checked write and the command test."""

from __future__ import annotations

import copy
from dataclasses import asdict
from typing import Any

import pytest
from custom_components.powermaster.client import (
    COMMAND_TEST_PATH,
    SHUTDOWN_SETTINGS_PATH,
    PowerMasterError,
    validate_command_file_name,
)
from custom_components.powermaster.const import DEFAULT_OPTIONS, OS_SHUTDOWN_MEASURED
from custom_components.powermaster.services import build_shutdown_values
from custom_components.powermaster.shutdown_recommendation import (
    OS_SHUTDOWN_CHOICES,
    battery_reserve_seconds,
    os_shutdown_choice,
    recommendation,
)
from custom_components.powermaster.shutdown_settings import (
    SETTING_SHUTDOWN_TIME,
    SETTING_SHUTDOWN_UPS,
    ShutdownValues,
    build_payload,
    check_stored,
)
from homeassistant.exceptions import ServiceValidationError

from test_client import FakePowerMaster, FakeResponse, _client
from test_sensors import SAMPLE_DATA

SETTINGS: dict[str, Any] = {
    "necessaryShutdownTime": 300,
    "osShutdownType": 1,
    "shutdownUps": True,
    "saveFile": False,
    "esxiPassword": "",
}


def _data(
    *, runtime_minutes: int = 65, date: str = "2026-11-30 16:00", battery: bool = True
) -> dict[str, Any]:
    """Coordinator data with an installed battery and one calibration run."""
    data = copy.deepcopy(SAMPLE_DATA)
    data["calibration"] = {
        "runtimeHour": runtime_minutes // 60,
        "runtimeMinute": runtime_minutes % 60,
        "date": date,
        "testResult": "NONE",
    }
    if battery:
        data["status"]["battery"]["stateText"] = "Normal"
        data["status"]["battery"]["capacity"] = "89 %"
    return data


def _with_recommendation(
    data: dict[str, Any], options: dict[str, Any]
) -> dict[str, Any]:
    """Add the recommendation the way the coordinator stores it."""
    data["recommendation"] = asdict(recommendation(data, options))
    return data


# Recommendation


def test_os_shutdown_choice_rounds_up_to_next_choice() -> None:
    assert os_shutdown_choice(61) == 120
    assert os_shutdown_choice(1800) == 1800
    assert os_shutdown_choice(1801) is None


def test_battery_reserve_falls_linearly_to_the_threshold() -> None:
    # 3900 s at 89 % with the low threshold at 10 %: 3900 * 79 / 89 = 3461.8 s, rounded down.
    assert battery_reserve_seconds(3900, 89.0, 10) == 3461
    assert battery_reserve_seconds(3900, 10.0, 10) == 0


def test_recommendation_is_writable_with_enough_reserve() -> None:
    result = recommendation(_data(), DEFAULT_OPTIONS)

    # 180 s assumed + 180 s margin = 360 s, rounded up to the 600 s choice.
    assert result.shutdown_time == 600
    assert result.battery_reserve == 3461
    assert result.problem is None


def test_recommendation_refuses_when_reserve_is_too_short() -> None:
    result = recommendation(_data(runtime_minutes=3), DEFAULT_OPTIONS)

    assert result.shutdown_time == 600
    assert result.battery_reserve < 600
    assert result.problem is not None
    assert "reserve" in result.problem


def test_recommendation_needs_a_calibration_run() -> None:
    result = recommendation(_data(date=""), DEFAULT_OPTIONS)

    assert result.shutdown_time == 600
    assert result.battery_reserve is None
    assert result.problem is not None
    assert "calibration" in result.problem
    assert "self-test" in result.problem


def test_recommendation_uses_selftest_runtime_without_calibration() -> None:
    data = _data(date="")
    data["selftest"] = {
        "runtime_seconds": 2160,
        "capacity_percent": 100.0,
        "source_date": "2026-12-07 14:00",
        "last_test": "2026-12-07 14:00",
        "result": 4,
    }
    # Current capacity 89 %, self-test at 100 % with 2160 s remaining →
    # reserve to 10 %: 2160 * (89 - 10) / 100 = 1706.
    result = recommendation(data, DEFAULT_OPTIONS)

    assert result.shutdown_time == 600
    assert result.battery_reserve == 1706
    assert result.problem is None


def test_recommendation_prefers_calibration_over_selftest() -> None:
    data = _data()
    data["selftest"] = {
        "runtime_seconds": 100,
        "capacity_percent": 100.0,
        "source_date": "2026-12-07 14:00",
        "last_test": "2026-12-07 14:00",
        "result": 4,
    }
    result = recommendation(data, DEFAULT_OPTIONS)

    assert result.battery_reserve == 3461
    assert result.problem is None


def test_recommendation_needs_a_battery() -> None:
    result = recommendation(_data(battery=False), DEFAULT_OPTIONS)

    assert result.battery_reserve is None
    assert result.problem == "No battery is installed in the UPS"


def test_recommendation_refuses_times_above_the_maximum() -> None:
    options = {**DEFAULT_OPTIONS, "assumed_os_shutdown_seconds": 1800}
    result = recommendation(_data(), options)

    assert result.shutdown_time is None
    assert result.problem is not None
    assert str(OS_SHUTDOWN_CHOICES[-1]) in result.problem


def test_recommendation_uses_measured_os_shutdown() -> None:
    data = _data()
    data["measured_os_shutdown_seconds"] = "61"
    options = {
        **DEFAULT_OPTIONS,
        "assumed_os_shutdown_seconds": OS_SHUTDOWN_MEASURED,
    }
    result = recommendation(data, options)

    # 120 s measured choice + 180 s margin -> 300 s
    assert result.shutdown_time == 300
    assert result.problem is None


def test_recommendation_refuses_missing_measurement() -> None:
    options = {
        **DEFAULT_OPTIONS,
        "assumed_os_shutdown_seconds": OS_SHUTDOWN_MEASURED,
    }
    result = recommendation(_data(), options)

    assert result.shutdown_time is None
    assert result.problem is not None
    assert "measured" in result.problem.lower()


def test_service_values_come_from_the_recommendation() -> None:
    data = _with_recommendation(_data(), DEFAULT_OPTIONS)
    values = build_shutdown_values(data, DEFAULT_OPTIONS)

    assert values == ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)


def test_service_refuses_when_recommendation_has_a_problem() -> None:
    data = _with_recommendation(_data(runtime_minutes=3), DEFAULT_OPTIONS)
    with pytest.raises(ServiceValidationError, match="reserve"):
        build_shutdown_values(data, DEFAULT_OPTIONS)


# Settings payload


def test_shutdown_values_only_accept_offered_times() -> None:
    with pytest.raises(ValueError, match="not offered"):
        ShutdownValues(shutdown_time_seconds=90, turn_off_ups=True)


def test_payload_keeps_every_setting_and_changes_two() -> None:
    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=False)
    payload = build_payload(SETTINGS, values)

    assert payload[SETTING_SHUTDOWN_TIME] == 600
    assert payload[SETTING_SHUTDOWN_UPS] is False
    assert payload["esxiPassword"] == ""
    assert payload["saveFile"] is False
    assert SETTINGS[SETTING_SHUTDOWN_TIME] == 300  # the input is not modified


def test_check_stored_lists_the_values_that_differ() -> None:
    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)
    assert (
        check_stored({SETTING_SHUTDOWN_TIME: 600, SETTING_SHUTDOWN_UPS: True}, values)
        == []
    )
    assert check_stored(
        {SETTING_SHUTDOWN_TIME: 300, SETTING_SHUTDOWN_UPS: True}, values
    ) == [SETTING_SHUTDOWN_TIME]


# Client writes against a fake device


class WritableServer(FakePowerMaster):
    """Keeps shutdown settings in memory and records every POST."""

    def __init__(self, *, ignore_writes: bool = False, reject_first: int = 0) -> None:
        super().__init__(status_codes=[])
        self.settings = copy.deepcopy(SETTINGS)
        self.ignore_writes = ignore_writes
        self.reject_first = reject_first
        self.posts: list[tuple[str, Any]] = []
        self.command_reply = '{"result": "Command script finished"}'

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        if url.endswith(SHUTDOWN_SETTINGS_PATH):
            return FakeResponse(200, json_body=copy.deepcopy(self.settings))
        return super().get(url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        if url.endswith(SHUTDOWN_SETTINGS_PATH):
            self.posts.append((SHUTDOWN_SETTINGS_PATH, kwargs["json"]))
            if self.reject_first:
                self.reject_first -= 1
                return FakeResponse(403)
            if not self.ignore_writes:
                self.settings = copy.deepcopy(kwargs["json"])
            return FakeResponse(200)
        if url.endswith(COMMAND_TEST_PATH):
            self.posts.append((COMMAND_TEST_PATH, kwargs["json"]))
            return FakeResponse(200, text=self.command_reply)
        return super().post(url, **kwargs)


async def test_apply_writes_the_full_settings_and_checks_them() -> None:
    server = WritableServer()
    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=False)

    await _client(server).async_apply_shutdown_settings(values)

    path, payload = server.posts[0]
    assert path == SHUTDOWN_SETTINGS_PATH
    assert payload[SETTING_SHUTDOWN_TIME] == 600
    assert payload[SETTING_SHUTDOWN_UPS] is False
    assert payload["esxiPassword"] == ""
    assert server.settings[SETTING_SHUTDOWN_TIME] == 600


async def test_apply_reports_values_the_device_did_not_store() -> None:
    server = WritableServer(ignore_writes=True)
    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    with pytest.raises(PowerMasterError, match=SETTING_SHUTDOWN_TIME):
        await _client(server).async_apply_shutdown_settings(values)


async def test_apply_logs_in_again_after_expired_token() -> None:
    server = WritableServer(reject_first=1)
    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)

    await _client(server).async_apply_shutdown_settings(values)

    assert len(server.login_payloads) == 2
    assert server.settings[SETTING_SHUTDOWN_TIME] == 600


async def test_command_test_returns_the_reported_result() -> None:
    server = WritableServer()

    result = await _client(server).async_run_command_test("host-shutdown.cmd")

    assert result == "Command script finished"
    path, payload = server.posts[0]
    assert path == COMMAND_TEST_PATH
    assert payload == {"commandFileName": "host-shutdown.cmd", "eventStage": 0}


async def test_command_test_without_a_file_name_sends_nothing() -> None:
    server = WritableServer()

    with pytest.raises(ServiceValidationError, match="must not be empty"):
        await _client(server).async_run_command_test("")
    assert server.posts == []


@pytest.mark.parametrize(
    "name",
    ["../evil.cmd", "dir/script.cmd", r"dir\script.cmd", "foo..bar"],
)
def test_validate_command_file_name_rejects_paths(name: str) -> None:
    with pytest.raises(ServiceValidationError, match="plain file name"):
        validate_command_file_name(name)


def test_validate_command_file_name_accepts_plain_name() -> None:
    assert validate_command_file_name(" host-shutdown.cmd ") == "host-shutdown.cmd"


async def test_command_test_without_result_raises_error() -> None:
    server = WritableServer()
    server.command_reply = "{}"

    with pytest.raises(PowerMasterError, match="no result"):
        await _client(server).async_run_command_test("host-shutdown.cmd")


async def test_write_error_status_raises_error() -> None:
    class RejectingWrites(WritableServer):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(SHUTDOWN_SETTINGS_PATH):
                return FakeResponse(500)
            return super().post(url, **kwargs)

    values = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)
    with pytest.raises(PowerMasterError, match="HTTP 500"):
        await _client(RejectingWrites()).async_apply_shutdown_settings(values)
