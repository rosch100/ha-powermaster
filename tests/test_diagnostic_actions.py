"""UPS diagnostic actions: client POSTs, buttons and admin services."""

from __future__ import annotations

import copy
from typing import Any
from unittest.mock import MagicMock

import pytest
from custom_components.powermaster.button import DIAGNOSTIC_BUTTONS, DiagnosticButton
from custom_components.powermaster.client import (
    ALARM_TEST_PATH,
    BATTERY_TEST_PATH,
    RUNTIME_CALIBRATION_PATH,
    STOP_RUNTIME_CALIBRATION_PATH,
    PowerMasterClient,
    PowerMasterError,
)
from custom_components.powermaster.const import (
    DOMAIN,
    SERVICE_START_ALARM_TEST,
    SERVICE_START_BATTERY_TEST,
    SERVICE_START_RUNTIME_ESTIMATION,
    SERVICE_STOP_RUNTIME_ESTIMATION,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from pytest_homeassistant.common import MockConfigEntry, MockUser

from test_client import FakePowerMaster, FakeResponse, _client
from test_sensors import SAMPLE_DATA
from test_shutdown_integration import ENTRY_DATA


class DiagnosticServer(FakePowerMaster):
    """Accepts diagnostic POSTs with JSON null and records the paths."""

    def __init__(self) -> None:
        super().__init__(status_codes=[200])
        self.posts: list[tuple[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        if url.endswith("rest/v1/assets/rnd") or url.endswith("rest/v1/login/verify"):
            return super().post(url, **kwargs)
        path = url.split("/local/", 1)[1]
        body = kwargs.get("json", kwargs.get("data"))
        self.posts.append((path, body))
        return FakeResponse(200, json_body={})


async def test_client_starts_diagnostics_with_json_null() -> None:
    server = DiagnosticServer()
    client = _client(server)

    await client.async_start_battery_test()
    await client.async_start_alarm_test()
    await client.async_start_runtime_calibration()
    await client.async_stop_runtime_calibration()

    assert server.posts == [
        (BATTERY_TEST_PATH, b"null"),
        (ALARM_TEST_PATH, b"null"),
        (RUNTIME_CALIBRATION_PATH, b"null"),
        (STOP_RUNTIME_CALIBRATION_PATH, b"null"),
    ]


async def test_client_reports_a_rejected_diagnostic_start() -> None:
    class Rejecting(DiagnosticServer):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            if url.endswith(BATTERY_TEST_PATH):
                return FakeResponse(500)
            return super().post(url, **kwargs)

    with pytest.raises(PowerMasterError, match="battery_test"):
        await _client(Rejecting()).async_start_battery_test()


def _button(key: str, data: dict[str, Any]) -> DiagnosticButton:
    description = next(b for b in DIAGNOSTIC_BUTTONS if b.key == key)
    coordinator = MagicMock()
    coordinator.data = data
    coordinator.last_update_success = True
    entry = MagicMock()
    entry.data = {"host": "192.168.254.3"}
    return DiagnosticButton(
        coordinator,
        entry,
        description,
        DeviceInfo(identifiers={(DOMAIN, "192.168.254.3")}),
    )


def test_diagnostic_buttons_are_in_the_diagnostic_category() -> None:
    for description in DIAGNOSTIC_BUTTONS:
        assert description.entity_category is EntityCategory.DIAGNOSTIC


def test_battery_and_runtime_buttons_need_a_battery() -> None:
    assert _button("start_battery_test", SAMPLE_DATA).available is False
    assert _button("start_runtime_estimation", SAMPLE_DATA).available is False
    assert _button("start_alarm_test", SAMPLE_DATA).available is True


def test_runtime_stop_is_only_available_while_processing() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    data["status"]["battery"]["stateText"] = "Normal"
    assert _button("stop_runtime_estimation", data).available is False

    data["calibration"]["processing"] = True
    assert _button("stop_runtime_estimation", data).available is True
    assert _button("start_runtime_estimation", data).available is False


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA, options={}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


@pytest.mark.parametrize(
    ("service", "method"),
    [
        (SERVICE_START_ALARM_TEST, "async_start_alarm_test"),
        (SERVICE_START_RUNTIME_ESTIMATION, "async_start_runtime_calibration"),
        (SERVICE_STOP_RUNTIME_ESTIMATION, "async_stop_runtime_calibration"),
    ],
)
async def test_diagnostic_services_call_the_client(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
    service: str,
    method: str,
) -> None:
    called: list[str] = []

    async def _ok(self: PowerMasterClient) -> None:
        called.append(method)

    monkeypatch.setattr(PowerMasterClient, method, _ok)
    entry = await _setup(hass)

    await hass.services.async_call(
        DOMAIN, service, {"entry_id": entry.entry_id}, blocking=True
    )

    assert called == [method]


async def test_battery_test_service_records_runtime_after_success(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[str] = []

    async def _start(self: PowerMasterClient) -> None:
        started.append("start")

    async def _status(self: PowerMasterClient) -> dict[str, Any]:
        return {
            "date": "2026-12-07 14:00",
            "result": 4,
            "processing": False,
            "diagnosticsTestResult": "PASSED",
        }

    async def _data(self: PowerMasterClient) -> dict[str, Any]:
        data = copy.deepcopy(SAMPLE_DATA)
        data["status"]["battery"]["stateText"] = "Normal, Fully Charged"
        data["status"]["battery"]["capacity"] = "100 %"
        data["status"]["battery"]["remainingRunTimeInSecs"] = 2160
        data["battery_test"] = await _status(self)
        data["calibration"] = {
            **data["calibration"],
            "date": None,
            "runtimeHour": 0,
            "runtimeMinute": 0,
        }
        return data

    monkeypatch.setattr(PowerMasterClient, "async_start_battery_test", _start)
    monkeypatch.setattr(PowerMasterClient, "async_get_battery_test", _status)
    monkeypatch.setattr(PowerMasterClient, "get_data", _data)
    entry = await _setup(hass)

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_BATTERY_TEST,
        {"entry_id": entry.entry_id},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert started == ["start"]
    assert entry.runtime_data.data["selftest"]["runtime_seconds"] == 2160
    assert entry.runtime_data.data["selftest"]["diagnostics_test_result"] == "PASSED"
    assert entry.runtime_data.data["recommendation"]["battery_reserve"] == 1944


async def test_battery_test_service_raises_when_the_device_reports_failure(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _start(self: PowerMasterClient) -> None:
        return None

    async def _status(self: PowerMasterClient) -> dict[str, Any]:
        return {
            "date": "2026-12-07 14:00",
            "result": 5,
            "processing": False,
            "diagnosticsTestResult": "FAILED",
        }

    async def _data(self: PowerMasterClient) -> dict[str, Any]:
        data = copy.deepcopy(SAMPLE_DATA)
        data["status"]["battery"]["stateText"] = "Normal"
        data["battery_test"] = await _status(self)
        return data

    monkeypatch.setattr(PowerMasterClient, "async_start_battery_test", _start)
    monkeypatch.setattr(PowerMasterClient, "async_get_battery_test", _status)
    monkeypatch.setattr(PowerMasterClient, "get_data", _data)
    entry = await _setup(hass)

    with pytest.raises(HomeAssistantError, match="FAILED"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_BATTERY_TEST,
            {"entry_id": entry.entry_id},
            blocking=True,
        )
    await hass.async_block_till_done()
    assert entry.runtime_data.data["selftest"]["result"] == 5


async def test_alarm_test_records_timestamp(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _ok(self: PowerMasterClient) -> None:
        return None

    monkeypatch.setattr(PowerMasterClient, "async_start_alarm_test", _ok)
    entry = await _setup(hass)

    await hass.services.async_call(
        DOMAIN,
        SERVICE_START_ALARM_TEST,
        {"entry_id": entry.entry_id},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.data["diagnostic_actions"]["last_alarm_test"] is not None


async def test_command_test_records_api_result(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from custom_components.powermaster.const import SERVICE_RUN_COMMAND_TEST

    async def _run(self: PowerMasterClient, command_file: str) -> str:
        assert command_file
        return "host-shutdown.cmd"

    monkeypatch.setattr(PowerMasterClient, "async_run_command_test", _run)
    entry = await _setup(hass)

    await hass.services.async_call(
        DOMAIN,
        SERVICE_RUN_COMMAND_TEST,
        {"entry_id": entry.entry_id},
        blocking=True,
    )
    await hass.async_block_till_done()
    actions = entry.runtime_data.data["diagnostic_actions"]
    assert actions["last_command_test_result"] == "host-shutdown.cmd"
    assert actions["last_command_test"] is not None


async def test_failed_selftest_clears_prior_runtime_in_store() -> None:
    """FAILED outcome must not keep a previous successful runtime for the UI."""
    from custom_components.powermaster.selftest import outcome_from_readings

    data = copy.deepcopy(SAMPLE_DATA)
    data["battery_test"] = {
        "date": "2026-12-07",
        "result": 5,
        "processing": False,
        "diagnosticsTestResult": "FAILED",
    }
    outcome = outcome_from_readings(data)
    assert outcome is not None
    merged = {
        "runtime_seconds": 1800,
        "capacity_percent": 100.0,
        "result": 4,
        **outcome,
    }
    assert merged["runtime_seconds"] is None
    assert merged["result"] == 5


async def test_diagnostic_service_is_admin_only(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
    hass_read_only_user: MockUser,
) -> None:
    async def _ok(self: PowerMasterClient) -> None:
        return None

    monkeypatch.setattr(PowerMasterClient, "async_start_alarm_test", _ok)
    entry = await _setup(hass)

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_ALARM_TEST,
            {"entry_id": entry.entry_id},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )


async def test_diagnostic_button_press_runs_the_action(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[str] = []

    async def _ok(self: PowerMasterClient) -> None:
        ran.append("alarm")

    monkeypatch.setattr(PowerMasterClient, "async_start_alarm_test", _ok)
    await _setup(hass)
    entity_id = er.async_get(hass).async_get_entity_id(
        "button", DOMAIN, "powermaster_192.168.254.3_start_alarm_test"
    )
    assert entity_id is not None

    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id}, blocking=True
    )

    assert ran == ["alarm"]


async def test_failed_diagnostic_button_reports_the_reason(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fail(self: PowerMasterClient) -> None:
        raise PowerMasterError("buzzer busy")

    monkeypatch.setattr(PowerMasterClient, "async_start_alarm_test", _fail)
    await _setup(hass)
    entity_id = er.async_get(hass).async_get_entity_id(
        "button", DOMAIN, "powermaster_192.168.254.3_start_alarm_test"
    )
    assert entity_id is not None

    with pytest.raises(HomeAssistantError, match="Alarm test failed"):
        await hass.services.async_call(
            "button", "press", {"entity_id": entity_id}, blocking=True
        )


async def test_battery_test_service_times_out_while_processing(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import custom_components.powermaster.coordinator as coordinator_mod

    monkeypatch.setattr(coordinator_mod, "BATTERY_TEST_POLL_ATTEMPTS", 2)
    monkeypatch.setattr(coordinator_mod, "BATTERY_TEST_POLL_SECONDS", 0)

    async def _start(self: PowerMasterClient) -> None:
        return None

    async def _status(self: PowerMasterClient) -> dict[str, Any]:
        return {"processing": True, "result": 1}

    monkeypatch.setattr(PowerMasterClient, "async_start_battery_test", _start)
    monkeypatch.setattr(PowerMasterClient, "async_get_battery_test", _status)
    entry = await _setup(hass)

    with pytest.raises(HomeAssistantError, match="still running"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_BATTERY_TEST,
            {"entry_id": entry.entry_id},
            blocking=True,
        )


async def test_battery_test_service_maps_client_errors(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fail(self: PowerMasterClient) -> None:
        raise PowerMasterError("rejected")

    monkeypatch.setattr(PowerMasterClient, "async_start_battery_test", _fail)
    entry = await _setup(hass)

    with pytest.raises(HomeAssistantError, match="Battery test failed"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_START_BATTERY_TEST,
            {"entry_id": entry.entry_id},
            blocking=True,
        )


def test_diagnostic_button_unavailable_without_coordinator_data() -> None:
    coordinator = MagicMock()
    coordinator.data = None
    coordinator.last_update_success = True
    entry = MagicMock()
    entry.data = {"host": "192.168.254.3"}
    entry.runtime_data = coordinator
    button = DiagnosticButton(
        coordinator,
        entry,
        DIAGNOSTIC_BUTTONS[0],
        DeviceInfo(identifiers={(DOMAIN, "host")}),
    )
    assert button.available is False
