"""Writable entities: options written from Home Assistant, and the button for the command test."""

from __future__ import annotations

from typing import Any

import pytest
from custom_components.powermaster.client import PowerMasterClient, PowerMasterError
from custom_components.powermaster.const import (
    CONF_ASSUMED_OS_SHUTDOWN,
    CONF_AUTO_APPLY_SHUTDOWN_SETTINGS,
    CONF_COMMAND_FILE,
    CONF_ENABLE_SCHEDULED_SELFTEST,
    CONF_SAFETY_MARGIN,
    CONF_SELFTEST_INTERVAL_DAYS,
    CONF_TURN_OFF_UPS,
    DOMAIN,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_get_persistent_notifications,
)

from test_shutdown_integration import ENTRY_DATA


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
    assert entry.state is ConfigEntryState.LOADED
    return entry


def _entity_id(hass: HomeAssistant, domain: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        domain, DOMAIN, f"powermaster_{ENTRY_DATA['host']}_{key}"
    )
    assert entity_id is not None, key
    return entity_id


@pytest.mark.parametrize(
    ("domain", "key"),
    [
        ("number", "option_safety_margin_seconds"),
        ("number", "option_selftest_interval_days"),
        ("select", "option_assumed_os_shutdown_seconds"),
        ("switch", "option_auto_apply_shutdown_settings"),
        ("switch", "option_enable_scheduled_selftest"),
        ("switch", "option_turn_off_ups_after_os_shutdown"),
        ("button", "button_run_command_test"),
    ],
)
async def test_writable_entities_are_in_the_configuration_category(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    domain: str,
    key: str,
) -> None:
    await _setup(hass)

    entity = er.async_get(hass).async_get(_entity_id(hass, domain, key))

    assert entity is not None
    assert entity.entity_category is EntityCategory.CONFIG
    assert entity.disabled_by is None


async def test_safety_margin_is_written_to_the_options(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)
    entity_id = _entity_id(hass, "number", "option_safety_margin_seconds")

    # Entity shows minutes; options stay in seconds.
    assert hass.states.get(entity_id).state == "3.0"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 2},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entry.options[CONF_SAFETY_MARGIN] == 120


async def test_safety_margin_round_trips_fractional_minutes(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """Setting the displayed minute value must not floor leftover seconds away."""
    entry = await _setup(hass, {CONF_SAFETY_MARGIN: 239})
    entity_id = _entity_id(hass, "number", "option_safety_margin_seconds")
    state = hass.states.get(entity_id)
    assert state is not None
    minutes = float(state.state)

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": minutes},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entry.options[CONF_SAFETY_MARGIN] == 239


async def test_safety_margin_outside_the_range_is_refused(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)

    with pytest.raises(ServiceValidationError, match="range"):
        await hass.services.async_call(
            "number",
            "set_value",
            {
                "entity_id": _entity_id(hass, "number", "option_safety_margin_seconds"),
                "value": 10_000,
            },
            blocking=True,
        )

    assert CONF_SAFETY_MARGIN not in entry.options


async def test_os_shutdown_select_shows_and_writes_the_choice(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)
    entity_id = _entity_id(hass, "select", "option_assumed_os_shutdown_seconds")

    assert hass.states.get(entity_id).state == "180"

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity_id, "option": "300"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entry.options[CONF_ASSUMED_OS_SHUTDOWN] == 300


async def test_switch_writes_the_ups_option(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)
    entity_id = _entity_id(hass, "switch", "option_turn_off_ups_after_os_shutdown")

    assert hass.states.get(entity_id).state == "on"

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_TURN_OFF_UPS] is False

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_TURN_OFF_UPS] is True


async def test_switch_writes_auto_apply_option(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)
    entity_id = _entity_id(hass, "switch", "option_auto_apply_shutdown_settings")

    assert hass.states.get(entity_id).state == "off"

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_AUTO_APPLY_SHUTDOWN_SETTINGS] is True

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_AUTO_APPLY_SHUTDOWN_SETTINGS] is False


async def test_switch_writes_scheduled_selftest_option(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)
    entity_id = _entity_id(hass, "switch", "option_enable_scheduled_selftest")

    assert hass.states.get(entity_id).state == "off"

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_ENABLE_SCHEDULED_SELFTEST] is True


async def test_number_writes_selftest_interval(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)
    entity_id = _entity_id(hass, "number", "option_selftest_interval_days")

    assert hass.states.get(entity_id).state == "30.0"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 7},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_SELFTEST_INTERVAL_DAYS] == 7


async def test_path_like_command_file_is_rejected(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
) -> None:
    entry = await _setup(hass, {CONF_COMMAND_FILE: "../evil.cmd"})

    with pytest.raises(ServiceValidationError, match="plain file name"):
        await hass.services.async_call(
            DOMAIN,
            "run_command_test",
            {"entry_id": entry.entry_id},
            blocking=True,
        )


async def test_command_test_button_runs_the_configured_script(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran: list[str] = []

    async def _run(self: PowerMasterClient, command_file: str) -> str:
        ran.append(command_file)
        return "done"

    monkeypatch.setattr(PowerMasterClient, "async_run_command_test", _run)
    await _setup(hass)

    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _entity_id(hass, "button", "button_run_command_test")},
        blocking=True,
    )

    assert ran == ["default"]


async def test_failed_command_test_button_reports_the_reason(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fail(self: PowerMasterClient, command_file: str) -> str:
        raise PowerMasterError("script not found")

    monkeypatch.setattr(PowerMasterClient, "async_run_command_test", _fail)
    await _setup(hass)

    with pytest.raises(HomeAssistantError, match="script not found"):
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": _entity_id(hass, "button", "button_run_command_test")},
            blocking=True,
        )


async def test_report_tested_device_button_creates_notification(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = await _setup(hass)
    entity = er.async_get(hass).async_get(
        _entity_id(hass, "button", "button_report_tested_device")
    )
    assert entity is not None
    assert entity.entity_category is EntityCategory.DIAGNOSTIC

    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _entity_id(hass, "button", "button_report_tested_device")},
        blocking=True,
    )
    await hass.async_block_till_done()

    notifications = async_get_persistent_notifications(hass)
    notification_id = f"powermaster_tested_device_report_{entry.entry_id}"
    assert notification_id in notifications
    message = notifications[notification_id]["message"]
    assert "tested_device.yml" in message
    assert "500R" in message
