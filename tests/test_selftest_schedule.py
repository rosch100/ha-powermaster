"""Scheduled battery self-test: opt-in default, due calculation, mains check."""

from __future__ import annotations

import copy
import logging
from datetime import timedelta
from typing import Any

import pytest
from custom_components.powermaster.client import PowerMasterClient
from custom_components.powermaster.const import (
    CONF_ENABLE_SCHEDULED_SELFTEST,
    CONF_SELFTEST_INTERVAL_DAYS,
    DEFAULT_ENABLE_SCHEDULED_SELFTEST,
    DOMAIN,
    options_with_defaults,
)
from custom_components.powermaster.selftest import (
    on_mains,
    selftest_due,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from test_sensors import SAMPLE_DATA
from test_shutdown_integration import ENTRY_DATA

START = "2026-12-01T10:00:00+00:00"
DAY = 24 * 3600
SCHEDULED_ON = {CONF_ENABLE_SCHEDULED_SELFTEST: True}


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


def test_scheduled_selftest_defaults_to_off() -> None:
    assert DEFAULT_ENABLE_SCHEDULED_SELFTEST is False
    assert options_with_defaults({})[CONF_ENABLE_SCHEDULED_SELFTEST] is False
    assert options_with_defaults({})[CONF_SELFTEST_INTERVAL_DAYS] == 30


def test_selftest_due_uses_last_test_or_due_from(
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to(START)
    interval = timedelta(days=30)

    assert (
        selftest_due({"last_test": None, "due_from": START}, interval) is False
    )
    freezer.tick(30 * DAY + 60)
    assert selftest_due({"last_test": None, "due_from": START}, interval) is True

    freezer.move_to(START)
    assert (
        selftest_due(
            {"last_test": "2026-11-01 10:00", "due_from": START},
            interval,
        )
        is True
    )
    assert (
        selftest_due(
            {"last_test": "2026-12-01 09:00", "due_from": START},
            timedelta(days=1),
        )
        is False
    )


def test_selftest_due_rejects_invalid_time() -> None:
    with pytest.raises(ValueError, match="not a valid date"):
        selftest_due({"last_test": "not a time", "due_from": None}, timedelta(days=1))


def test_on_mains_requires_positive_input_voltage() -> None:
    data = copy.deepcopy(SAMPLE_DATA)
    assert on_mains(data) is True

    data["status"]["input"]["voltages"] = ["0 V"]
    assert on_mains(data) is False

    data["status"]["input"]["voltages"] = []
    assert on_mains(data) is False


async def test_default_setup_does_not_run_scheduled_selftest(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to(START)
    started: list[str] = []

    async def _start(self: PowerMasterClient) -> None:
        started.append("start")

    monkeypatch.setattr(PowerMasterClient, "async_start_battery_test", _start)
    entry = await _setup(hass)

    freezer.tick(30 * DAY + 60)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert started == []


async def test_scheduled_selftest_runs_when_enabled_and_due(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to(START)
    started: list[str] = []

    async def _start(self: PowerMasterClient) -> None:
        started.append("start")

    async def _status(self: PowerMasterClient) -> dict[str, Any]:
        return {
            "date": "2026-12-31 10:00",
            "result": 4,
            "processing": False,
            "diagnosticsTestResult": "PASSED",
        }

    async def _data(self: PowerMasterClient) -> dict[str, Any]:
        data = copy.deepcopy(SAMPLE_DATA)
        data["status"]["battery"]["stateText"] = "Normal"
        # Keep an idle battery_test on polls so recording does not invent last_test
        # before the scheduled run. After start, status comes from _status.
        if started:
            data["battery_test"] = await _status(self)
        return data

    monkeypatch.setattr(PowerMasterClient, "async_start_battery_test", _start)
    monkeypatch.setattr(PowerMasterClient, "async_get_battery_test", _status)
    monkeypatch.setattr(PowerMasterClient, "get_data", _data)
    entry = await _setup(hass, SCHEDULED_ON)

    freezer.tick(30 * DAY + 60)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert started == ["start"]
    assert entry.runtime_data.data["selftest"]["diagnostics_test_result"] == "PASSED"


async def test_scheduled_selftest_skips_without_mains(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    freezer.move_to(START)
    started: list[str] = []

    async def _start(self: PowerMasterClient) -> None:
        started.append("start")

    async def _data(self: PowerMasterClient) -> dict[str, Any]:
        data = copy.deepcopy(SAMPLE_DATA)
        data["status"]["input"]["voltages"] = ["0 V"]
        return data

    monkeypatch.setattr(PowerMasterClient, "async_start_battery_test", _start)
    monkeypatch.setattr(PowerMasterClient, "get_data", _data)
    entry = await _setup(hass, SCHEDULED_ON)

    freezer.tick(31 * DAY)
    with caplog.at_level(logging.DEBUG):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    assert started == []
    assert "postponed: no mains power" in caplog.text
