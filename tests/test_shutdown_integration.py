"""Shutdown settings inside Home Assistant: services, command test, options and diagnostics."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from custom_components.powermaster.client import (
    PowerMasterClient,
    PowerMasterError,
    PowerMasterUnverifiedError,
)
from custom_components.powermaster.const import (
    CONF_ASSUMED_OS_SHUTDOWN,
    CONF_AUTO_APPLY_SHUTDOWN_SETTINGS,
    CONF_COMMAND_FILE,
    CONF_ENABLE_SCHEDULED_SELFTEST,
    CONF_SAFETY_MARGIN,
    CONF_SELFTEST_INTERVAL_DAYS,
    CONF_TURN_OFF_UPS,
    DEFAULT_ASSUMED_OS_SHUTDOWN,
    DEFAULT_SAFETY_MARGIN,
    DOMAIN,
    SERVICE_APPLY_RECOMMENDED,
    SERVICE_RUN_COMMAND_TEST,
)
from custom_components.powermaster.diagnostics import async_get_config_entry_diagnostics
from custom_components.powermaster.shutdown_settings import ShutdownValues
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, MockUser

ENTRY_DATA: dict[str, Any] = {
    CONF_HOST: "192.168.254.3",
    CONF_PORT: 3052,
    CONF_USERNAME: "admin",
    CONF_PASSWORD: "s3cret!",
}


@pytest.fixture
def command_tests(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record the command files that the command test service runs instead of running them."""
    ran: list[str] = []

    async def _run(self: PowerMasterClient, command_file: str) -> str:
        ran.append(command_file)
        return "done"

    monkeypatch.setattr(PowerMasterClient, "async_run_command_test", _run)
    return ran


async def _setup(
    hass: HomeAssistant, options: dict[str, Any] | None = None
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="192.168.254.3",
        data=ENTRY_DATA,
        options=options or {},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_apply_service_writes_the_recommended_values(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
) -> None:
    entry = await _setup(hass, {CONF_TURN_OFF_UPS: False})
    # The automatic write has already stored the values during setup.
    writes.clear()

    await hass.services.async_call(
        DOMAIN,
        SERVICE_APPLY_RECOMMENDED,
        {"entry_id": entry.entry_id},
        blocking=True,
    )

    assert writes == [ShutdownValues(shutdown_time_seconds=600, turn_off_ups=False)]


async def test_apply_service_refuses_without_battery(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
) -> None:
    device_data["status"]["battery"]["stateText"] = "Not Present"
    entry = await _setup(hass)

    with pytest.raises(ServiceValidationError, match="No battery"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": entry.entry_id},
            blocking=True,
        )
    assert writes == []


async def test_apply_service_rejects_unknown_entry(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    await _setup(hass)

    with pytest.raises(ServiceValidationError, match="No PowerMaster"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": "missing"},
            blocking=True,
        )


async def test_apply_service_reports_a_rejected_write(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _reject(self: PowerMasterClient, values: ShutdownValues) -> None:
        raise PowerMasterError("did not store")

    monkeypatch.setattr(PowerMasterClient, "async_apply_shutdown_settings", _reject)
    entry = await _setup(hass)

    with pytest.raises(HomeAssistantError, match="did not accept"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": entry.entry_id},
            blocking=True,
        )


async def test_command_test_service_runs_the_configured_file(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    command_tests: list[str],
) -> None:
    entry = await _setup(hass, {CONF_COMMAND_FILE: "host-shutdown.cmd"})

    await hass.services.async_call(
        DOMAIN,
        SERVICE_RUN_COMMAND_TEST,
        {"entry_id": entry.entry_id},
        blocking=True,
    )

    assert command_tests == ["host-shutdown.cmd"]


async def test_command_test_service_is_admin_only(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    command_tests: list[str],
    hass_read_only_user: MockUser,
) -> None:
    entry = await _setup(hass, {CONF_COMMAND_FILE: "host-shutdown.cmd"})

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_RUN_COMMAND_TEST,
            {"entry_id": entry.entry_id},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    assert command_tests == []


@pytest.mark.parametrize(
    "service", [SERVICE_APPLY_RECOMMENDED, SERVICE_RUN_COMMAND_TEST]
)
async def test_services_refuse_an_unknown_entry(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    service: str,
) -> None:
    await _setup(hass)

    with pytest.raises(ServiceValidationError, match="No PowerMaster\\+ entry"):
        await hass.services.async_call(
            DOMAIN, service, {"entry_id": "unknown"}, blocking=True
        )


async def test_command_test_service_without_a_file_reports_the_reason(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
) -> None:
    entry = await _setup(hass, {CONF_COMMAND_FILE: ""})

    with pytest.raises(ServiceValidationError, match="must not be empty"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_RUN_COMMAND_TEST,
            {"entry_id": entry.entry_id},
            blocking=True,
        )


async def test_options_change_the_recommendation(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
) -> None:
    entry = await _setup(hass)
    assert entry.runtime_data.data["recommendation"]["shutdown_time"] == 600

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input={
            CONF_AUTO_APPLY_SHUTDOWN_SETTINGS: False,
            CONF_SAFETY_MARGIN: 0,
            CONF_ASSUMED_OS_SHUTDOWN: "60",
            CONF_TURN_OFF_UPS: False,
            CONF_COMMAND_FILE: "host-shutdown.cmd",
            CONF_ENABLE_SCHEDULED_SELFTEST: False,
            CONF_SELFTEST_INTERVAL_DAYS: 30,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] == "create_entry"
    assert entry.options[CONF_ASSUMED_OS_SHUTDOWN] == 60
    assert entry.runtime_data.data["recommendation"]["shutdown_time"] == 60


async def test_diagnostics_redacts_the_esxi_password(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
) -> None:
    device_data["shutdown"] = {"esxiPassword": "esxi-secret", "esxiAccount": "root"}
    entry = await _setup(hass)

    dumped = await async_get_config_entry_diagnostics(hass, entry)

    assert "esxi-secret" not in str(dumped)
    assert dumped["data"]["shutdown"]["esxiAccount"] == "root"


async def test_apply_service_rejects_entry_of_another_integration(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    await _setup(hass)
    other = MockConfigEntry(domain="other_integration", data={})
    other.add_to_hass(hass)

    with pytest.raises(ServiceValidationError, match="No PowerMaster"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": other.entry_id},
            blocking=True,
        )


async def test_apply_service_rejects_entry_that_is_not_loaded(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    await _setup(hass)
    unloaded = MockConfigEntry(domain=DOMAIN, unique_id="10.0.0.9", data=ENTRY_DATA)
    unloaded.add_to_hass(hass)

    with pytest.raises(ServiceValidationError, match="not loaded"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": unloaded.entry_id},
            blocking=True,
        )


async def test_apply_service_stops_when_the_device_cannot_be_read(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = await _setup(hass)

    async def _offline(self: PowerMasterClient) -> dict[str, Any]:
        raise PowerMasterError("offline")

    monkeypatch.setattr(PowerMasterClient, "get_data", _offline)

    with pytest.raises(HomeAssistantError, match="nothing was changed"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": entry.entry_id},
            blocking=True,
        )
    assert writes == []


async def test_setup_removes_the_button_of_earlier_versions(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """The command test is a service now; a leftover button entity is removed."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    button_id = "powermaster_192.168.254.3_run_command_test"
    registry.async_get_or_create("button", DOMAIN, button_id, config_entry=entry)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert registry.async_get_entity_id("button", DOMAIN, button_id) is None


async def test_options_form_accepts_the_suggested_values_unchanged(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
) -> None:
    """Submitting the form without changes must store the options (dropdown values are text)."""
    entry = await _setup(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {
        key.schema: key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description and "suggested_value" in key.description
    }
    # Safety margin is edited in minutes on the form.
    assert suggested[CONF_SAFETY_MARGIN] == DEFAULT_SAFETY_MARGIN // 60
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input=suggested
    )

    assert result["type"] == "create_entry"
    assert entry.options[CONF_SAFETY_MARGIN] == DEFAULT_SAFETY_MARGIN
    assert entry.options[CONF_ASSUMED_OS_SHUTDOWN] == DEFAULT_ASSUMED_OS_SHUTDOWN


async def test_options_form_preserves_non_whole_minute_safety_margin(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
) -> None:
    """Accepting a truncated minute suggestion must not shorten leftover seconds."""
    entry = await _setup(hass, {CONF_SAFETY_MARGIN: 239})

    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {
        key.schema: key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description and "suggested_value" in key.description
    }
    assert suggested[CONF_SAFETY_MARGIN] == 3
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input=suggested
    )

    assert result["type"] == "create_entry"
    assert entry.options[CONF_SAFETY_MARGIN] == 239


async def test_options_form_stores_whole_minutes_when_margin_changed(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
) -> None:
    """Changing the minute field stores an exact whole-minute value in seconds."""
    entry = await _setup(hass, {CONF_SAFETY_MARGIN: 239})

    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {
        key.schema: key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description and "suggested_value" in key.description
    }
    suggested[CONF_SAFETY_MARGIN] = 5
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input=suggested
    )

    assert result["type"] == "create_entry"
    assert entry.options[CONF_SAFETY_MARGIN] == 300


async def test_apply_service_reports_an_unverified_write(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _unverified(self: PowerMasterClient, values: ShutdownValues) -> None:
        raise PowerMasterUnverifiedError("reading them back failed")

    monkeypatch.setattr(PowerMasterClient, "async_apply_shutdown_settings", _unverified)
    entry = await _setup(hass)

    with pytest.raises(HomeAssistantError, match="could not be verified"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": entry.entry_id},
            blocking=True,
        )


async def test_apply_service_is_admin_only(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
    hass_read_only_user: MockUser,
) -> None:
    entry = await _setup(hass)

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": entry.entry_id},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    assert writes == []


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda data: data.pop("calibration"), id="missing-calibration"),
        pytest.param(
            lambda data: data["calibration"].update(runtimeHour="n/a"),
            id="non-numeric-calibration",
        ),
    ],
)
async def test_incomplete_device_data_is_reported_not_fatal(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
    change: Callable[[dict[str, Any]], Any],
) -> None:
    """A changed data layout must not stop the integration; the service explains why."""
    change(device_data)
    entry = await _setup(hass)

    assert entry.state is ConfigEntryState.LOADED
    with pytest.raises(ServiceValidationError, match="data is incomplete"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_APPLY_RECOMMENDED,
            {"entry_id": entry.entry_id},
            blocking=True,
        )
    assert writes == []
