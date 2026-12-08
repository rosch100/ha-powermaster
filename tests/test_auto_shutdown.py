"""Automatic shutdown settings: PowerMaster+ is kept at the recommended values when opted in."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import pytest
from custom_components.powermaster.client import PowerMasterClient, PowerMasterError
from custom_components.powermaster.const import (
    CONF_AUTO_APPLY_SHUTDOWN_SETTINGS,
    CONF_TURN_OFF_UPS,
    DOMAIN,
)
from custom_components.powermaster.shutdown_calibration import RETRY_FIRST_SECONDS
from custom_components.powermaster.shutdown_settings import ShutdownValues
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from test_shutdown_integration import ENTRY_DATA

RECOMMENDED = ShutdownValues(shutdown_time_seconds=600, turn_off_ups=True)
AUTO_APPLY = {CONF_AUTO_APPLY_SHUTDOWN_SETTINGS: True}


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


@pytest.fixture
def stored_differently(device_data: dict[str, Any]) -> dict[str, Any]:
    """The device stores another shutdown time than the recommendation."""
    device_data["shutdown"]["necessaryShutdownTime"] = 300
    return device_data


async def test_auto_apply_off_by_default_does_not_write(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    stored_differently: dict[str, Any],
    writes: list[ShutdownValues],
) -> None:
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert writes == []

    await entry.runtime_data.async_refresh()
    assert writes == []


async def test_setup_writes_the_recommended_values_once(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    stored_differently: dict[str, Any],
    writes: list[ShutdownValues],
) -> None:
    entry = await _setup(hass, AUTO_APPLY)
    assert entry.state is ConfigEntryState.LOADED
    assert writes == [RECOMMENDED]

    await entry.runtime_data.async_refresh()

    assert writes == [RECOMMENDED]


async def test_changed_option_is_written_at_once(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
) -> None:
    entry = await _setup(hass, AUTO_APPLY)
    assert writes == []

    hass.config_entries.async_update_entry(
        entry, options={**AUTO_APPLY, CONF_TURN_OFF_UPS: False}
    )
    await hass.async_block_till_done()

    assert writes == [ShutdownValues(shutdown_time_seconds=600, turn_off_ups=False)]


async def test_no_write_while_the_calculation_reports_a_problem(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
) -> None:
    device_data["shutdown"]["necessaryShutdownTime"] = 300
    device_data["status"]["battery"]["stateText"] = "Not Present"

    entry = await _setup(hass, AUTO_APPLY)

    assert entry.state is ConfigEntryState.LOADED
    assert writes == []


async def test_unexpected_format_of_the_stored_settings_is_not_written(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    device_data: dict[str, Any],
    writes: list[ShutdownValues],
) -> None:
    device_data["shutdown"] = ["unexpected"]

    entry = await _setup(hass, AUTO_APPLY)

    assert entry.state is ConfigEntryState.LOADED
    assert writes == []


async def test_failed_write_is_logged_and_retried_after_the_wait(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    stored_differently: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    attempts: list[ShutdownValues] = []

    async def _refuse_once(self: PowerMasterClient, values: ShutdownValues) -> None:
        attempts.append(values)
        if len(attempts) == 1:
            raise PowerMasterError("refused")
        stored_differently["shutdown"]["necessaryShutdownTime"] = (
            values.shutdown_time_seconds
        )
        stored_differently["shutdown"]["shutdownUps"] = values.turn_off_ups

    monkeypatch.setattr(
        PowerMasterClient, "async_apply_shutdown_settings", _refuse_once
    )

    with caplog.at_level(logging.INFO):
        entry = await _setup(hass, AUTO_APPLY)
        assert entry.state is ConfigEntryState.LOADED
        assert len(attempts) == 1
        assert "did not take the shutdown settings (refused)" in caplog.text

        # Still inside the wait: the next poll does not write again.
        freezer.tick(timedelta(seconds=RETRY_FIRST_SECONDS - 5))
        await entry.runtime_data.async_refresh()
        assert len(attempts) == 1

        freezer.tick(timedelta(seconds=10))
        await entry.runtime_data.async_refresh()

    assert len(attempts) == 2
    assert attempts[1] == RECOMMENDED
    assert "PowerMaster+ shutdown settings updated" in caplog.text
